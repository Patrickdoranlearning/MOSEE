import json
from datetime import date

import numpy as np
import pandas as pd
import pytest

from MOSEE.splits import SplitPending, check_share_count, take_events

DAY = date(2026, 12, 23)


def held(splits, accounts, *counts, today=DAY):
    try:
        check_share_count(splits, accounts, counts, today)
        return False
    except SplitPending as e:
        assert str(e).startswith('Share split on ')
        return True


def test_bosch_is_held_until_both_counts_move():
    split, old, new = {DAY: 5.0}, 29_493_640, 589_922_000
    assert held(split, old, old, old)
    assert held(split, old, new, old) and held(split, old, old, new)
    assert not held(split, old, new, new)              # listed as 5, really 20


@pytest.mark.parametrize('factor', [1.25, 1.5, 2, 5, 20, 0.8, 0.5, 0.1])
def test_a_count_that_has_not_moved_is_always_held(factor):
    assert held({DAY: factor}, 100, 100, 100)
    assert held({DAY: factor}, 100, 104, 104) and held({DAY: factor}, 100, 97, 97)
    assert not held({DAY: factor}, 100, 100 * factor, 100 * factor)


def test_old_small_or_no_splits_are_ignored():
    assert not held({date(2024, 6, 10): 10.0}, 100, 100)     # NVDA: accounts restated since
    assert not held({DAY: 1.05}, 100, 100)
    assert not held({}, 100, 100) and not held(None, 100, 100)
    assert held({DAY: 5.0}, 100, 100, today=date(2027, 1, 22))
    assert not held({DAY: 5.0}, 100, 100, today=date(2027, 1, 23))


@pytest.mark.parametrize('unknown', [None, 0, float('nan'), -1])
def test_an_unknown_count_after_a_split_is_held(unknown):
    assert held({DAY: 2.0}, unknown, 200) and held({DAY: 2.0}, 100, 200, unknown)


END = date(2026, 12, 24)


def frame(split_day=None, blank=None, multi=True):
    """A yfinance download with events, as actions=True returns it."""
    days = pd.to_datetime(['2026-12-21', '2026-12-22', '2026-12-23', '2026-12-24'])
    data = pd.DataFrame({'Close': [10., 11., 12., 13.], 'Open': [9., 10., 11., 12.], 'High': [10., 11., 12., 13.],
                         'Low': [9., 10., 11., 12.], 'Volume': [5., 6., 7., 8.],
                         'Dividends': 0., 'Stock Splits': 0.}, index=days)
    if split_day:
        data.loc[pd.Timestamp(split_day), 'Stock Splits'] = 5.
    if blank:
        # What yfinance adds for an event without a price: blank prices, volume 0
        data.loc[pd.Timestamp(blank)] = [np.nan] * 4 + [0., 0.4, 0.]
    if multi:
        data.columns = pd.MultiIndex.from_product([data.columns, ['BOSCHLTD.NS']], names=['Price', 'Ticker'])
    return data


def plain(end=END, multi=True):
    """The same download without events: `end` itself is not included."""
    data = frame(multi=multi)
    data = data.loc[:, ~data.columns.get_level_values(0).isin(['Dividends', 'Stock Splits'])]
    return data[data.index < pd.Timestamp(end)]


@pytest.mark.parametrize('multi', [True, False])
def test_events_become_a_note_and_the_prices_are_untouched(multi):
    out = take_events(frame('2026-12-23', multi=multi), END)
    pd.testing.assert_frame_equal(out, plain(multi=multi))
    assert out.attrs['splits'] == {date(2026, 12, 23): 5.0}


def test_a_split_on_the_day_of_the_run_is_seen_but_its_price_is_not():
    out = take_events(frame('2026-12-24'), END)
    pd.testing.assert_frame_equal(out, plain())
    assert held(out.attrs['splits'], 100, 100, 100, today=END)


def test_the_blank_row_of_an_event_without_a_price_is_dropped():
    out = take_events(frame(blank='2026-12-23'), END)
    assert out['Close'].iloc[-1].item() == 11.0


def test_a_row_of_zero_prices_is_dropped_only_when_it_carries_an_event():
    data = frame('2026-12-23')
    data.loc[pd.Timestamp('2026-12-23'), ['Close', 'Open', 'High', 'Low', 'Volume']] = 0.
    out = take_events(data, END)
    assert out['Close'].iloc[-1].item() == 11.0 and out.attrs['splits']


def test_a_split_that_is_already_tomorrow_in_asia_is_held():
    assert held({date(2026, 12, 24): 5.0}, 100, 100, 100, today=DAY)
    assert not held({date(2026, 12, 25): 5.0}, 100, 100, 100, today=DAY)


def test_empty_and_missing_frames_pass_through():
    empty = pd.DataFrame()
    assert take_events(empty, END) is empty and take_events(None, END) is None


# ---- Through the callers ----

@pytest.fixture
def downloaded(monkeypatch):
    from MOSEE.data_retrieval import rate_limiter
    asked = {}
    monkeypatch.setattr(rate_limiter.yf, 'download', lambda *a, **k: asked.update(k) or frame('2026-12-24'))
    out = rate_limiter.download_stock_data.__wrapped__('BOSCHLTD.NS', '2020-01-01', '2026-12-24')
    return asked, out


def test_the_download_reaches_past_the_day_of_the_run(downloaded):
    asked, out = downloaded
    assert asked['actions'] is True and asked['auto_adjust'] is False and asked['end'] == '2026-12-26'
    assert out.attrs['splits'] == {END: 5.0} and out.index[-1] == pd.Timestamp('2026-12-23')


@pytest.mark.parametrize('multi', [True, False])
def test_split_dates_survive_and_pence_are_converted_once(monkeypatch, multi):
    from MOSEE.data_retrieval import market_data
    cached = take_events(frame('2026-12-23', multi=multi), END)
    monkeypatch.setattr(market_data, 'rl_download_stock_data', lambda *a, **k: cached)
    monkeypatch.setattr(market_data, 'rl_get_fast_info', lambda t: {'shares': 100, 'currency': 'GBp', 'market_cap': None})
    for _ in range(2):
        data, cap, currency = market_data.get_stock_data('X.L', '2020-01-01', '2026-12-24')
        assert (data['Close'].iloc[-1], cap, currency) == (0.12, 12.0, 'GBP')
        assert data.attrs['splits'] and data.attrs['shares'] == 100


def test_a_frozen_capture_keeps_the_split(tmp_path):
    from scripts import replay_analysis
    replay_analysis._write(tmp_path / 'f.json', {'frame': take_events(frame('2026-12-23'), END)})
    back = replay_analysis._read(tmp_path / 'f.json')['frame']
    assert back.attrs['splits'] == {date(2026, 12, 23): 5.0}


def test_re_analyse_gives_the_reason_on_a_line_of_its_own(monkeypatch, capsys):
    from scripts import run_on_demand

    def engine(*args, **kwargs):
        print('✗ held', end=' ')
        check_share_count({DAY: 5.0}, 100, [100], DAY)
    monkeypatch.setattr('MOSEE.analysis_runner.run_single_analysis', engine)
    monkeypatch.setattr('MOSEE.data_retrieval.market_data.get_ticker_info', lambda t: {})
    monkeypatch.setattr(run_on_demand, 'run_on_demand', lambda t: run_on_demand._analyse_and_save(t, None, None))
    monkeypatch.setattr('sys.argv', ['run_on_demand.py', 'BOSCHLTD.NS'])
    with pytest.raises(SystemExit):
        run_on_demand.main()
    out = json.loads(capsys.readouterr().out.strip().split('\n')[-1])
    assert out['status'] == 'error' and 'Share split on 23 Dec 2026' in out['error']


def test_an_ampersand_never_asks_for_another_company(monkeypatch):
    from MOSEE.data_retrieval import fmp_client
    urls = []
    monkeypatch.setattr(fmp_client, '_get_api_key', lambda: 'key')
    monkeypatch.setattr(fmp_client, '_rate_limited_get', lambda url: urls.append(url))
    monkeypatch.setattr(fmp_client, '_CACHE', {})
    fmp_client.get_extended_financials('M&M.NS')
    assert len(urls) == 3 and all('symbol=M%26M.NS&' in url for url in urls)


@pytest.mark.parametrize('multi', [True, False])
def test_dividends_are_kept_in_the_unit_of_the_price(monkeypatch, tmp_path, multi):
    """Yahoo quotes London in pence, dividends too. The cached download keeps its own figures."""
    from MOSEE.data_retrieval import market_data
    from scripts import replay_analysis
    data = frame(multi=multi)
    data.loc[pd.Timestamp('2026-12-22'), [c for c in data.columns if 'Dividends' in c]] = 250.
    cached = take_events(data, END)
    assert cached.attrs['dividends'] == {date(2026, 12, 22): 250.}
    monkeypatch.setattr(market_data, 'rl_download_stock_data', lambda *a, **k: cached)
    monkeypatch.setattr(market_data, 'rl_get_fast_info', lambda t: dict(shares=100, currency='GBp', market_cap=None))
    for _ in range(2):
        assert market_data.get_stock_data('X.L', None, None)[0].attrs['dividends'] == {date(2026, 12, 22): 2.5}
    assert cached.attrs['dividends'] == {date(2026, 12, 22): 250.}
    replay_analysis._write(tmp_path / 'f.json', {'frame': cached})
    back = json.loads((tmp_path / 'f.json').read_text(), object_hook=replay_analysis._decode)['frame']
    assert back.attrs['dividends'] == cached.attrs['dividends']
    assert take_events(plain(), END).attrs['dividends'] is None      # no column: nobody knows


def test_a_dividend_that_cannot_be_read_makes_the_record_unknown():
    data = frame(multi=False).astype({'Dividends': object})
    data.loc[pd.Timestamp('2026-12-21'), 'Dividends'] = 0.4
    assert take_events(data, END).attrs['dividends'] == {date(2026, 12, 21): 0.4}
    data.loc[pd.Timestamp('2026-12-22'), 'Dividends'] = '0.5 USD'
    out = take_events(data, END)
    assert out.attrs['dividends'] is None and len(out) == 3
