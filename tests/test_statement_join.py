"""Same-period backfill across the live source chain and the warehouse."""
from types import SimpleNamespace

import pandas as pd
import pytest

from MOSEE.analysis_runner import _current_eps
from MOSEE.data_retrieval import fundamental_data as fd
from MOSEE.data_retrieval.sec_edgar import merge_with_yfinance


def test_overlap_preserves_yahoo_cells_and_fills_missing_rows():
    dates = pd.to_datetime(['2025-09-30', '2026-09-30'])
    yahoo = pd.DataFrame([[0, float('nan')]], index=['Net Income'], columns=dates)
    sec = pd.DataFrame([[17, 18], [100, 120], [7, 8.98]],
                       index=['Net Income', 'Total Revenue', 'Diluted EPS'],
                       columns=pd.to_datetime(['2025-09-27', '2026-09-26']))
    merged = merge_with_yfinance({'financials': yahoo}, {'financials': sec})['financials']
    assert merged.columns.equals(dates)
    assert merged.loc['Net Income'].tolist() == [0, 18]
    income = fd.income_statement_data_dic(merged)
    assert income['revenue_latest'] == 120
    assert _current_eps(income, 10) == 1.8


def test_new_year_week_is_not_an_extra_fiscal_year():
    yahoo = pd.DataFrame([[1]], index=['A'], columns=pd.to_datetime(['2025-12-31']))
    sec = pd.DataFrame([[2, 3]], index=['B'], columns=pd.to_datetime(['2024-12-28', '2026-01-03']))
    merged = merge_with_yfinance({'cashflow': yahoo}, {'cashflow': sec})['cashflow']
    assert merged.columns.year.tolist() == [2024, 2025]
    assert merged.loc['B'].tolist() == [2, 3]


def test_eps_and_revenue_fallback_only_for_blank_cells():
    frame = pd.DataFrame([[0, None], [100, 120], [3, None], [10, 20]],
                         index=['Total Revenue', 'Operating Revenue', 'Basic EPS', 'Net Income'])
    income = fd.income_statement_data_dic(frame)
    assert income['revenue'].tolist() == [0, 120]
    assert _current_eps(income, 5) == 4
    assert _current_eps({'eps_latest': 0, 'net_income_latest': 20}, 5) == 4


@pytest.mark.parametrize('currency,expected', [('EUR', 4), ('USD', 5), (None, 5)])
def test_same_depth_chain_and_currency_guard(monkeypatch, currency, expected):
    def source(row, value):
        return {'financials': pd.DataFrame([[value]], index=[row],
                                          columns=pd.to_datetime(['2025-09-30']))}
    monkeypatch.setattr(fd, 'get_financial_statements', lambda _: source('Yahoo', 1))
    monkeypatch.setattr(fd, 'yahoo_ts_get_extended_financials', lambda _: source('Timeseries', 2))
    monkeypatch.setattr(fd, 'edgar_get_extended_financials', lambda _: source('SEC', 3))
    monkeypatch.setattr(fd, 'fmp_get_extended_financials',
                        lambda _: dict(source('FMP', 4), reported_currency=currency))
    monkeypatch.setattr('MOSEE.data_retrieval.rate_limiter.get_ticker_info',
                        lambda _: {'financialCurrency': 'EUR'})
    db = SimpleNamespace(get_financial_history=lambda *_: {
        'years': ['2025'], 'period_ends': {'2025': '2025-09-30'}, 'line_items': {'Stored': {'2025': 5}}})
    frame = fd.fundamental_downloads('TEST', db_client=db)['income_sheet_statements']
    assert frame.shape == (5 if currency == 'EUR' else 4, 1)
    assert frame.loc[['Yahoo', 'Timeseries', 'SEC', 'Stored']].iloc[:, 0].tolist() == [1, 2, 3, 5]
    assert frame.get(frame.columns[0]).get('FMP', 5) == expected


def test_edgar_after_tax_gain_and_quarter_in_annual_filing(monkeypatch):
    from MOSEE.data_retrieval import sec_edgar as sec

    def facts(amount, start='2025-01-01'):
        return {'units': {'USD': [dict(form='10-K', start=start, end='2025-12-31',
                                      filed='2026-02-01', val=amount)]}}

    gaap = {'NetIncomeLoss': facts(175), 'IncomeTaxExpenseBenefit': facts(25),
            'ExtraordinaryItemNetOfTax': facts(100),
            'GainLossOnDispositionOfIntangibleAssets': facts(20),
            'GainLossOnSaleOfBusiness': facts(30, start='2025-10-01')}
    monkeypatch.setattr(sec, 'get_company_facts', lambda _: {'facts': {'us-gaap': gaap}})
    statement = sec.get_extended_financials('X')['financials']
    assert 'Gain On Sale Of Business' not in statement.index
    assert fd._one_off_gains(statement).tolist() == [100.]

    del gaap['ExtraordinaryItemNetOfTax']
    statement = sec.get_extended_financials('X')['financials']
    assert fd._one_off_gains(statement).tolist() == [0.]
