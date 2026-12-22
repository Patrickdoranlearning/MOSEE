"""The currency tag on Yahoo's figures decides the units, not the company label."""
from types import SimpleNamespace

import pandas as pd
import pytest

from MOSEE.data_retrieval import fundamental_data as fd
from MOSEE.data_retrieval import yahoo_timeseries as ts


def _download(monkeypatch, tags, label, values=None, stored=None, extra=None):
    """Run the real timeseries parser over a payload tagged {date: currency}."""
    values = values or {end: 100. for end in tags}
    entries = [{'asOfDate': end, 'currencyCode': code, 'reportedValue': {'raw': values[end]}}
               for end, code in tags.items()]
    body = {'timeseries': {'result': [{'meta': {'type': ['annualNetIncome']}, 'annualNetIncome': entries}]}}
    session = SimpleNamespace(get=lambda *a, **k: SimpleNamespace(status_code=200, json=lambda: body))
    monkeypatch.setattr('yfinance.Ticker', lambda _: SimpleNamespace(
        history=lambda **k: None, _data=SimpleNamespace(_session=session)))
    monkeypatch.setattr(ts, '_cache', {})
    monkeypatch.setattr(ts, '_MIN_INTERVAL', 0)
    yahoo = pd.DataFrame([list(values.values())], index=['Net Income'], columns=pd.to_datetime(list(values)))
    monkeypatch.setattr(fd, 'get_financial_statements', lambda _: {'financials': yahoo})
    monkeypatch.setattr(fd, 'edgar_get_extended_financials', lambda _: extra)
    monkeypatch.setattr(fd, 'fmp_get_extended_financials',
                        lambda _: extra and dict(extra, reported_currency='USD'))
    monkeypatch.setattr('MOSEE.data_retrieval.rate_limiter.get_ticker_info',
                        lambda _: {'financialCurrency': label})
    asked = []
    db = SimpleNamespace(get_financial_history=lambda t, s, currency: asked.append(currency) or stored)
    return fd.fundamental_downloads('X', db_client=db), asked


@pytest.mark.parametrize('label,tag', [
    ('USD', 'INR'),   # HCLTECH.NS: label says dollars, figures are rupees
    ('BRL', 'USD'),   # PBR, VALE: label says reais, figures are dollars
    ('AUD', 'USD'),   # CSL.AX: label matches the share price, figures do not
])
def test_figure_tag_beats_company_label(monkeypatch, label, tag):
    result, asked = _download(monkeypatch, {'2025-03-31': tag, '2026-03-31': tag}, label)
    assert result['reporting_currency'] == result['original_reporting_currency'] == tag
    assert result['currency_verified'] is True
    assert set(asked) == {tag}
    assert result['income_sheet_statements'].shape[1] == 2


def test_years_up_to_a_currency_switch_are_dropped_from_every_source(monkeypatch):
    result, _ = _download(monkeypatch, {'2022-12-31': 'CAD', '2023-12-31': 'USD', '2024-12-31': 'USD'}, 'USD',
                          {'2022-12-31': 900., '2023-12-31': 1., '2024-12-31': 2.},
                          stored={'years': ['2021', '2022'], 'line_items': {'Net Income': {'2021': 3, '2022': 900}}},
                          extra={'financials': pd.DataFrame([[800., 901.]], index=['Net Income'],
                                                            columns=pd.to_datetime(['2021-12-31', '2022-12-31']))})
    assert result['income_sheet_statements'].loc['Net Income'].tolist() == [1, 2]


def test_sec_dollars_never_fill_a_statement_in_another_currency(monkeypatch):
    result, _ = _download(monkeypatch, {'2025-12-31': 'INR'}, 'INR',
                          extra={'financials': pd.DataFrame([[5.]], index=['Total Revenue'],
                                                            columns=pd.to_datetime(['2025-12-31']))})
    assert result['income_sheet_statements'].index.tolist() == ['Net Income']


@pytest.mark.parametrize('newest,conflict', [({'USD', 'EUR'}, True), (set(), False)])
def test_newest_period_without_one_clear_tag_is_unverified(monkeypatch, newest, conflict):
    monkeypatch.setattr(ts, '_period_currencies', lambda _: {
        pd.Timestamp('2024-12-31'): {'EUR'}, pd.Timestamp('2025-12-31'): newest})
    result, _ = _download(monkeypatch, {'2024-12-31': None, '2025-12-31': None}, 'EUR')
    assert not result.get('currency_verified')
    assert result['currency_conflict'] is conflict


def test_untagged_figures_fall_back_to_the_label_unverified(monkeypatch):
    result, _ = _download(monkeypatch, {'2025-12-31': None, '2026-12-31': None}, 'EUR')
    assert result['reporting_currency'] == 'EUR'
    assert not result.get('currency_verified')
    assert result['income_sheet_statements'].shape[1] == 2


@pytest.mark.parametrize('label,conflict', [(None, False), ('INR', False), ('USD', True)])
def test_unverified_currency_is_skipped_before_anything_is_stored(monkeypatch, capsys, label, conflict):
    """No label (the suffix guess says USD) or a label that would convert: store nothing."""
    from unittest.mock import Mock

    from MOSEE import analysis_runner
    from MOSEE.data_retrieval import market_data

    dates = pd.to_datetime(['2025-12-31'])
    prices = pd.DataFrame({'Close': [10.], 'Volume': [1.]}, index=dates)
    statement = pd.DataFrame([[1.]], index=['Net Income'], columns=dates)
    monkeypatch.setattr(market_data, 'get_stock_data', lambda *_: (prices, 1000., 'USD'))
    monkeypatch.setattr(fd, 'fundamental_downloads', lambda *_, **__: dict(
        cash_flow_statements=statement, balance_sheet_statements=statement, income_sheet_statements=statement,
        reporting_currency=label or 'USD', original_reporting_currency=label,
        currency_conflict=conflict))
    db = Mock()
    assert analysis_runner.run_single_analysis('X', '2020-01-01', '2026-01-01', {}, db_client=db) is None
    assert 'Statement currency unverified' in capsys.readouterr().out
    db.save_financial_history.assert_not_called()
