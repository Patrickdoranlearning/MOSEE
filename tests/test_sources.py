"""A rating is only returned when every data source answered."""
import threading
from types import SimpleNamespace
from unittest.mock import Mock
from urllib.error import HTTPError, URLError

import pandas as pd
import pytest

from MOSEE import analysis_runner, sources
from MOSEE.data_retrieval import fundamental_data as fd, market_data, sec_edgar, yahoo_timeseries
from MOSEE.sources import SourceUnavailable, attempt, require_all_sources


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    monkeypatch.setattr(sources, '_unanswered', {})
    monkeypatch.setattr(sources.time, 'sleep', lambda _: None)
    sources.forget()
    yield
    sources.forget()
    sources._unanswered.clear()


def http(code):
    return HTTPError('https://x', code, 'error', {}, None)


def failing(*errors, then='data'):
    """A request that raises each error in turn, then answers."""
    queue = list(errors)
    calls = []

    def call():
        calls.append(1)
        if queue:
            raise queue.pop(0)
        return then
    call.calls = calls
    return call


def test_a_dropped_connection_that_recovers_leaves_nothing_behind():
    assert attempt('Yahoo', 'a', failing(OSError('dns'), OSError('dns'))) == 'data'
    require_all_sources()


@pytest.mark.parametrize('error,calls', [
    (OSError('dns'), 3), (http(503), 3), (http(403), 3), (http(408), 3), (http(429), 3), (TimeoutError('slow'), 1),
    (URLError(TimeoutError('slow')), 1)], ids=['dropped', 'http 503', 'http 403', 'http 408', 'http 429', 'timeout', 'wrapped timeout'])
def test_a_request_that_never_got_through_blocks_the_rating(error, calls):
    call = failing(*[error] * 5)
    with pytest.raises(OSError):
        attempt('SEC EDGAR', 'a', call)
    assert len(call.calls) == calls
    with pytest.raises(SourceUnavailable, match='Could not reach SEC EDGAR'):
        require_all_sources()


def test_a_later_success_of_the_same_request_clears_it():
    with pytest.raises(OSError):
        attempt('Yahoo', 'a', failing(*[OSError('dns')] * 3))
    attempt('Yahoo', 'b', lambda: 1)
    with pytest.raises(SourceUnavailable):
        require_all_sources()
    attempt('Yahoo', 'a', lambda: 1)
    require_all_sources()


@pytest.mark.parametrize('error', [http(404), http(402), ValueError('bad json')],
                         ids=['http 404', 'http 402', 'bad json'])
def test_an_answer_is_not_a_lost_connection(error):
    with pytest.raises(type(error)):
        attempt('FMP', 'a', failing(error))
    require_all_sources()


def test_yfinance_cannot_hide_a_dropped_connection(monkeypatch):
    import yfinance as yf
    from yfinance.data import YfData

    monkeypatch.setattr(YfData, '_make_request', Mock(side_effect=ConnectionError('dns')))
    assert yf.Ticker('HIDDEN').balance_sheet.empty  # what the engine used to accept
    with pytest.raises(SourceUnavailable, match='Yahoo'):
        require_all_sources()


@pytest.mark.parametrize('code', [401, 403, 500, 503])
def test_yahoo_busy_page_is_not_kept_as_an_answer(monkeypatch, code):
    from yfinance.data import YfData

    request = Mock(return_value=SimpleNamespace(status_code=code, url='x'))
    monkeypatch.setattr(YfData, '_make_request', request)
    with pytest.raises(ConnectionError):
        YfData().get('https://x/busy')
    assert request.call_count == 3


def test_an_unreachable_sec_list_is_not_remembered_as_not_american(monkeypatch):
    monkeypatch.setattr(sec_edgar, '_ticker_map', None)
    monkeypatch.setattr(sec_edgar, '_cik_cache', {})
    opened = Mock(side_effect=OSError('dns'))
    monkeypatch.setattr(sec_edgar.urllib.request, 'urlopen', opened)
    assert sec_edgar.resolve_cik('KO') is None
    with pytest.raises(SourceUnavailable):
        require_all_sources()
    monkeypatch.setattr(sec_edgar, '_rate_limited_get', lambda _: b'{"0": {"ticker": "KO", "cik_str": 21344}}')
    assert sec_edgar.resolve_cik('KO') == 21344


def test_timeseries_and_database_failures_are_noticed(monkeypatch):
    from MOSEE.db_client import MOSEEDatabaseClient

    session = SimpleNamespace(get=Mock(side_effect=OSError('dns')))
    monkeypatch.setattr('yfinance.Ticker', lambda _: SimpleNamespace(
        history=lambda **k: None, _data=SimpleNamespace(_session=session)))
    assert yahoo_timeseries.get_extended_financials('LOST') is None
    with pytest.raises(SourceUnavailable, match='Yahoo'):
        require_all_sources()

    sources.forget()
    db = MOSEEDatabaseClient()
    monkeypatch.setattr(db, '_get_conn', Mock(side_effect=OSError('dns')))
    assert db.get_financial_history('X', 'balance_sheet', 'USD') is None
    with pytest.raises(SourceUnavailable, match='the database'):
        require_all_sources()


def engine(monkeypatch, download):
    prices = pd.DataFrame({'Close': [10.], 'Volume': [1.]}, index=pd.to_datetime(['2025-12-31']))
    monkeypatch.setattr(market_data, 'get_stock_data', lambda *_: (prices, 1000., 'USD'))
    monkeypatch.setattr(fd, 'fundamental_downloads', download)
    db = Mock()
    return db, lambda: analysis_runner.run_single_analysis('X', '2020-01-01', '2026-01-01', {}, db_client=db)


def test_the_engine_stops_before_partial_statements_are_stored(monkeypatch):
    statement = pd.DataFrame([[1.]], index=['Net Income'], columns=pd.to_datetime(['2025-12-31']))

    def download(*_, **__):
        sources.note_failure('SEC EDGAR', 'facts', 'dns')
        return dict(cash_flow_statements=statement, balance_sheet_statements=statement,
                    income_sheet_statements=statement, reporting_currency='USD',
                    original_reporting_currency='USD', currency_verified=True)

    db, run = engine(monkeypatch, download)
    with pytest.raises(SourceUnavailable):
        run()
    db.save_financial_history.assert_not_called()


def test_no_data_because_of_a_dropped_connection_is_not_called_no_data(monkeypatch):
    empty = pd.DataFrame()

    def download(lost):
        def go(*_, **__):
            if lost:
                sources.note_failure('Yahoo', 'statements', 'dns')
            return dict(cash_flow_statements=empty, balance_sheet_statements=empty, income_sheet_statements=empty)
        return go

    with pytest.raises(SourceUnavailable):
        engine(monkeypatch, download(True))[1]()
    assert engine(monkeypatch, download(False))[1]() is None


def test_two_stocks_at_once_cannot_clear_each_others_failures():
    """The live service can rate two stocks in one process."""
    sources.note_failure('SEC EDGAR', 'company list', 'dns')

    def other_stock():
        sources.forget()
        attempt('SEC EDGAR', 'company list', lambda: 'now it works')
        require_all_sources()
    thread = threading.Thread(target=other_stock)
    thread.start()
    thread.join()
    with pytest.raises(SourceUnavailable):
        require_all_sources()


def test_fmp_notices_a_drop_after_the_quota_wait_and_keeps_no_partial_answer(monkeypatch):
    from MOSEE.data_retrieval import fmp_client

    monkeypatch.setattr(fmp_client, '_get_api_key', lambda: 'secret')
    monkeypatch.setattr(fmp_client, '_CACHE', {})
    row = b'[{"date": "2025-12-31", "revenue": 1, "reportedCurrency": "EUR"}]'
    page = Mock()
    page.__enter__ = lambda self: Mock(read=lambda: row)
    page.__exit__ = lambda *a: False
    monkeypatch.setattr(fmp_client.urllib.request, 'urlopen',
                        Mock(side_effect=[page, http(429), OSError('dns'), OSError('dns'), OSError('dns'), page]))
    with pytest.raises(SourceUnavailable) as stopped:
        fmp_client.get_extended_financials('X.PA')
    assert fmp_client._CACHE == {} and fmp_client.urllib.request.urlopen.call_count == 5  # not the third
    assert 'FMP' in str(stopped.value) and 'secret' not in repr(sources._unanswered)


def test_statements_stop_at_the_first_one_not_reached(monkeypatch):
    """Three 30-second waits in a row would outlast the live service."""
    from yfinance.data import YfData
    from MOSEE.data_retrieval import rate_limiter

    monkeypatch.setattr(rate_limiter, '_wait_for_rate_limit', lambda: None)
    monkeypatch.setattr(rate_limiter.time, 'sleep', lambda _: None)
    request = Mock(side_effect=TimeoutError('slow'))
    monkeypatch.setattr(YfData, '_make_request', request)
    monkeypatch.setattr(yahoo_timeseries, '_fetch_timeseries', lambda *a: pytest.fail('asked another source'))
    with pytest.raises(SourceUnavailable):
        fd.fundamental_downloads('SLOW')
    assert request.call_count == 1


def in_pieces(monkeypatch, whole):
    """Yahoo answers short statement requests. `whole` is its answer to the long one."""
    import json
    from yfinance.data import YfData
    from yfinance.scrapers.fundamentals import Financials
    if not hasattr(Financials, '_fetch_fundamentals_chunked'):
        pytest.skip('this yfinance never asks in pieces')
    row = {'meta': {'type': ['annualTotalAssets']}, 'timestamp': [1735603200],
           'annualTotalAssets': [{'asOfDate': '2024-12-31', 'reportedValue': {'raw': 5.0}}]}
    asked = []

    def answer(self, url, *args, **kwargs):
        asked.append(url)
        kinds = url.split('&type=')[1].split('&')[0].split(',')
        if len(kinds) > Financials._CHUNK_KEYS:
            return whole()
        rows = [row] if 'annualTotalAssets' in kinds else [{'meta': {'type': [kinds[0]]}}]  # listed, but blank
        return SimpleNamespace(status_code=200, url=url, text=json.dumps({'timeseries': {'result': rows}}))
    monkeypatch.setattr(YfData, '_make_request', answer)
    data = YfData()
    monkeypatch.setattr(data, 'fundamentals_use_chunked', False)
    return data, Financials(data, 'PIECES'), asked


def test_a_statement_address_too_long_for_yahoo_is_still_asked_in_pieces(monkeypatch):
    _, statements, asked = in_pieces(monkeypatch, lambda: SimpleNamespace(status_code=414, url='https://x', text='too long'))
    assert statements.get_balance_sheet_time_series('yearly').loc['TotalAssets'].iloc[0] == 5.0
    assert len(asked) > 2
    require_all_sources()


def test_pieces_switched_on_by_another_stock_still_fetch_this_one(monkeypatch):
    data, statements, _ = in_pieces(monkeypatch, lambda: pytest.fail('asked for the whole'))
    data.fundamentals_use_chunked = True
    try:
        raise TimeoutError('another request')
    except TimeoutError as error:
        error.unanswered_url = 'https://another'
        sheet = statements.get_balance_sheet_time_series('yearly')
    assert sheet.loc['TotalAssets'].iloc[0] == 5.0


def test_a_new_run_does_not_reuse_answers_from_a_failed_one():
    from MOSEE.data_retrieval import rate_limiter

    rate_limiter._set_cache('financial_statements|AAPL', {'balance_sheet': pd.DataFrame()})
    sources.note_failure('Yahoo', 'AAPL balance sheet', 'timeout')
    sources.forget()
    assert rate_limiter._get_from_cache('financial_statements|AAPL') is None
    require_all_sources()


def test_a_throttled_statement_waits_and_recovers(monkeypatch):
    from yfinance.data import YfData
    from yfinance.exceptions import YFRateLimitError
    from MOSEE.data_retrieval import rate_limiter

    waits = []
    monkeypatch.setattr(rate_limiter, '_wait_for_rate_limit', lambda: None)
    monkeypatch.setattr(rate_limiter.time, 'sleep', waits.append)
    monkeypatch.setattr(rate_limiter, '_calculate_backoff_delay', lambda attempt: 99)
    period = {'asOfDate': '2025-12-31', 'reportedValue': {'raw': 5.0}}
    asked = []

    def request(self, url, *args, **kwargs):
        kind = next(k for k in ('annualTotalAssets', 'annualFreeCashFlow', 'annualTotalRevenue') if k in url)
        asked.append(kind)
        if asked == ['annualTotalAssets', 'annualFreeCashFlow']:
            raise YFRateLimitError()
        body = {'timeseries': {'result': [{'meta': {'type': [kind]}, 'timestamp': [1767139200], kind: [period]}]}}
        text = __import__('json').dumps(body)
        return SimpleNamespace(status_code=200, url=url, text=text, json=lambda: body)
    monkeypatch.setattr(YfData, '_make_request', request)
    result = rate_limiter.get_financial_statements('THROTTLED')
    assert waits.count(99) == 1
    assert not any(result[k].empty for k in ('balance_sheet', 'cashflow', 'financials'))
    require_all_sources()


def test_clearing_the_cache_clears_yfinances_own():
    """Otherwise the nightly probe finds an old answer and reports a dead Yahoo as alive."""
    from yfinance.data import YfData
    from MOSEE.data_retrieval import rate_limiter

    with_answer = Mock(return_value=SimpleNamespace(status_code=200, url='x'))
    original, YfData._make_request = YfData._make_request, with_answer
    try:
        YfData().cache_get('https://x/a')
        YfData().cache_get('https://x/a')
        rate_limiter.clear_cache()
        YfData().cache_get('https://x/a')
    finally:
        YfData._make_request = original
    assert with_answer.call_count == 2


def test_the_nightly_probe_sees_a_failure_yfinance_hid(monkeypatch):
    from scripts import run_weekly_analysis as weekly

    full = pd.DataFrame({'Close': [1.]})

    def quote(_):
        if lost:
            sources.note_failure('Yahoo', 'share count', 'timeout')
        return {'currency': 'USD'}
    monkeypatch.setattr(weekly.rate_limiter, 'download_stock_data', lambda *a, **k: full)
    monkeypatch.setattr(weekly.rate_limiter, 'get_financial_statements', lambda _: {'financials': full})
    monkeypatch.setattr(weekly.rate_limiter, 'get_fast_info', quote)
    sources.note_failure('SEC EDGAR', 'last stock', 'dns')  # not the probe's concern
    lost = False
    assert weekly.yahoo_is_reachable()
    lost = True
    assert not weekly.yahoo_is_reachable()
