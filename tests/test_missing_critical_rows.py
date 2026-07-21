"""
Phase 1.1 / 1.2 — missing critical financial rows read as unknown, not zero.

1.1: the balance-sheet/income dict builders record absent critical rows and
     propagate None (balance-sheet metric scalars) or a zero-Series (income
     legs / book-value safety) — never a fabricated good/bad value.
1.2: calculate_data_quality_score deducts per missing critical row.
"""
import pandas as pd

from MOSEE.data_retrieval.fundamental_data import (
    balance_sheet_data_dic,
    income_statement_data_dic,
)
from MOSEE.confidence import calculate_data_quality_score

_COLS = [2020, 2021, 2022, 2023, 2024]


def _df(rows):
    return pd.DataFrame(1.0, index=rows, columns=_COLS)


# ---- 1.1 balance sheet ----

def test_balance_sheet_missing_equity_is_none_and_recorded():
    bs = _df(['Total Assets', 'Total Liabilities', 'Current Assets',
              'Current Liabilities', 'Total Debt'])  # no equity row
    d = balance_sheet_data_dic(bs)
    assert d['stockholders_equity'] is None
    assert 'stockholders_equity' in d['missing_critical_rows']


def test_balance_sheet_missing_total_assets_is_zero_series_for_book_safety():
    bs = _df(['Total Liabilities', 'Current Assets', 'Current Liabilities'])
    d = balance_sheet_data_dic(bs)
    assert 'total_assets' in d['missing_critical_rows']
    # book_value does an unconditional Series subtraction — must stay a Series.
    assert isinstance(d['total_assets'], pd.Series)


def test_balance_sheet_complete_has_no_missing_rows():
    bs = _df(['Total Assets', 'Total Liabilities', 'Current Assets',
              'Current Liabilities', 'Total Debt', 'Stockholders Equity'])
    d = balance_sheet_data_dic(bs)
    assert d['missing_critical_rows'] == []
    assert d['stockholders_equity'] is not None


# ---- 1.1 income statement ----

def test_income_missing_revenue_is_zero_series_and_recorded():
    inc = _df(['EBIT', 'Net Income'])  # no revenue row
    d = income_statement_data_dic(inc)
    assert 'revenue' in d['missing_critical_rows']
    assert isinstance(d['revenue'], pd.Series)  # coalesced for the wide machinery


def test_income_complete_has_no_missing_rows():
    inc = _df(['Total Revenue', 'EBIT', 'Net Income'])
    d = income_statement_data_dic(inc)
    assert d['missing_critical_rows'] == []


# ---- 1.2 confidence deduction ----

def test_missing_rows_lower_data_quality_score():
    bs = _df(['Total Assets', 'Total Liabilities', 'Cash And Cash Equivalents',
              'Current Assets', 'Current Liabilities'])
    cf = _df(['Net Income'])

    base, base_details = calculate_data_quality_score(
        cf, bs, market_cap=1e9, current_price=100.0
    )
    degraded, degraded_details = calculate_data_quality_score(
        cf, bs, market_cap=1e9, current_price=100.0,
        missing_critical_rows=['stockholders_equity', 'total_debt', 'revenue'],
    )

    assert degraded < base
    assert degraded_details['missing_critical_row_penalty'] == 24  # 3 * 8
    assert 'total_debt' in degraded_details['missing_critical_rows']
    # De-duplication: repeated rows count once.
    _, dup_details = calculate_data_quality_score(
        cf, bs, market_cap=1e9, current_price=100.0,
        missing_critical_rows=['revenue', 'revenue', 'revenue'],
    )
    assert dup_details['missing_critical_row_penalty'] == 8
