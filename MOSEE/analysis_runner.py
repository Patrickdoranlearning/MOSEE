#!/usr/bin/env python3
"""
MOSEE Shared Per-Ticker Analysis Engine

Single source of truth for the per-ticker MOSEE analysis. All three entry
points call `run_single_analysis` here so their results can never diverge:

    scripts/run_weekly_analysis.py  — batch loop, incremental DB saves
    scripts/run_on_demand.py        — web "Re-Analyse" (single ticker → DB)
    scripts/run_local_report.py     — standalone report/CLI tool

This module was extracted from run_weekly_analysis.py (the correct, fixed
implementation) to retire the stale fork that previously lived in
run_local_report.py. Do NOT re-fork this logic — edit it here.
"""

from datetime import datetime
from typing import Dict, Any, Optional

import math
import pandas as pd

from MOSEE.financial_history import HISTORY_SOURCE
from MOSEE.fundamental_analysis.normalized_earnings import (
    MIN_YEARS_FOR_NORMALISATION, calculate_normalized_earnings,
)
from MOSEE.newest_results import business_summary, newest_results
from MOSEE.scoring.deterioration import check_deterioration
from MOSEE.scoring.dividends import check_dividends
from MOSEE.scoring.quality_capitulation import survival_checks
from MOSEE.insurers import INPUT_ROWS, is_covered
from MOSEE.sectors import _is_unmodeled_financial
from MOSEE.sources import SourceUnavailable, complete_or_nothing, require_all_sources
from MOSEE.splits import SplitPending, check_share_count


def _derive_cap_size(market_cap_usd: float) -> str:
    """Derive a cap-size bucket from USD market cap (fallback when metadata omits it)."""
    try:
        if market_cap_usd is None or pd.isna(market_cap_usd):
            return 'unknown'
    except (TypeError, ValueError):
        return 'unknown'
    # Buckets use the canonical CSV taxonomy (data/ticker_data_enhanced.csv):
    # mega / extra_large / large / medium / small / extra_small. The old
    # 'mid'/'micro' outputs matched neither the CSV nor the web display maps
    # (rows landed in phantom screener buckets) — never reintroduce them.
    if market_cap_usd >= 200e9:
        return 'mega'
    if market_cap_usd >= 50e9:
        return 'extra_large'
    if market_cap_usd >= 10e9:
        return 'large'
    if market_cap_usd >= 2e9:
        return 'medium'
    if market_cap_usd >= 300e6:
        return 'small'
    return 'extra_small'


def _book_retention_reason(balance, bs, income, capital, profit_from_eps=False):
    """First failed test, or None if only the independent method count remains."""
    from MOSEE.data_retrieval.fundamental_data import _get_row_safe

    rows = {
        'net PPE': _get_row_safe(balance, ['Net PPE', 'Net Property Plant And Equipment',
                                          'Property Plant Equipment Net'], default=None),
        'inventory': _get_row_safe(balance, ['Inventory', 'Total Inventory'], default=None),
        'total assets': _get_row_safe(balance, ['Total Assets'], default=None),
        'equity': bs['stockholders_equity'], 'total debt': bs['total_debt'],
        'invested capital': capital['invested_capital'], 'EBIT': income['ebit'],
        'net income': income['net_income'],
    }
    # Statement closes can differ by days. Never line up years by position.
    history = {key: {d.year: v for d, v in row.items()} if row is not None else {}
               for key, row in rows.items()}
    years = sorted(set().union(*history.values()), reverse=True)
    # A just-reported year can have profit before it has a balance sheet. Judge the
    # assets on the last closed balance sheet, but the new profit must still qualify.
    closed = [y for y in years if pd.notna(history['total assets'].get(y))]
    if profit_from_eps and closed and years[0] == closed[0] + 1:
        year, profit, equity = years[0], history['net income'].get(years[0]), history['equity'].get(closed[0])
        if pd.isna(profit):
            return f'{year} missing net income'
        if pd.isna(equity) or equity <= 0 or profit / equity < 0.15:
            return f'{year} ROE below 15%'
        ebit, invested = history['EBIT'].get(year), history['invested capital'].get(closed[0])
        if pd.notna(ebit) and (pd.isna(invested) or invested <= 0 or ebit * 0.75 / invested < 0.12):
            return f'{year} ROIC below 12% or undefined'
        years = years[1:]
    if len(years) < 3:
        return 'fewer than three years'
    for year in years[:3]:
        values = {k: row.get(year) for k, row in history.items()}
        for name, value in values.items():
            if pd.isna(value) or not math.isfinite(value):
                return f'{year} missing {name}'
        if values['total assets'] <= 0:
            return f'{year} nonpositive assets'
        if (values['net PPE'] + values['inventory']) / values['total assets'] >= 0.20:
            return f'{year} physical assets >= 20%'
        if values['equity'] <= 0:
            return f'{year} nonpositive equity'
        if values['invested capital'] <= 0 or values['EBIT'] * 0.75 / values['invested capital'] < 0.12:
            return f'{year} ROIC below 12% or undefined'
        if values['net income'] / values['equity'] < 0.15:
            return f'{year} ROE below 15%'
    return None


NORMAL_WINDOW_YEARS = 10
FALLBACK_WINDOW_YEARS = 5


def _fiscal_window(series, latest_year, years):
    return series[(series.index.year > latest_year - years) & (series.index.year <= latest_year)]


def _observed_income_years(series):
    if series.empty:
        return 0
    series = _fiscal_window(series, series.index.max().year, NORMAL_WINDOW_YEARS)
    return len({d.year for d, v in series.items() if pd.notna(v) and math.isfinite(v)})


def _current_eps(income, shares):
    """Reported common earnings on today's share basis."""
    latest = income.get('common_income_latest', income.get('net_income_latest'))
    return latest / shares if pd.notna(latest) and shares > 0 else None


def _to_common(amount, net, common):
    if pd.isna(net) or pd.isna(common):
        return None
    if net > 0 and common > 0:
        return amount * (common / net)
    # A sign-changing ratio could turn a loss into a profit.
    return amount - max(0, net - common)


def _earnings_basis(income, total_debt=None, audit=None, depreciation=None):
    if audit is None:
        audit = {}
    net = income['net_income_latest']
    common = income['common_income_latest']
    if net is None or common is None:
        return None, 'unknown', 0
    history = income['net_income'] - income.get('one_off_gains', 0.)
    year = history.index.max().year
    latest = common if history.iloc[-1] == net else min(common, _to_common(history.iloc[-1], net, common))
    audit['latest_after_gains'] = latest
    years = _observed_income_years(history)
    if years >= MIN_YEARS_FOR_NORMALISATION:
        window = {key: _fiscal_window(series, year, NORMAL_WINDOW_YEARS)
                  for key, series in dict(income, net_income=history).items()
                  if isinstance(series, pd.Series)}
        statements = {'income_statement': window}
        if depreciation is not None:
            statements['cash_flow'] = {'depreciation': _fiscal_window(depreciation, year, NORMAL_WINDOW_YEARS)}
        result = calculate_normalized_earnings(statements)
        if result.normalized_net_income is not None:
            audit['fiscal_years'] = window['ebit'].dropna().index.year.tolist()
            amount = _to_common(result.normalized_net_income, net, common)
            audit.update(through_cycle_common=amount, module_confidence=result.confidence,
                         normal_ebitda=result.normalized_ebitda)
            if amount > latest:
                interest = income.get('interest_expense_latest')
                if pd.isna(interest) and total_debt == 0:
                    interest = 0.
                if latest <= 0 or pd.isna(interest):
                    amount = latest
                    audit['guard'] = 'nonpositive latest' if latest <= 0 else 'unknown interest'
                else:
                    rate = income['tax_rate']
                    tax = rate.iloc[-1] if isinstance(rate, pd.Series) else rate
                    # A trough-year tax credit must not lift the ceiling.
                    tax = max(tax, 0.25)
                    ceiling = _to_common((result.normalized_ebit - interest) * (1 - tax), net, common)
                    audit.update(guard='interest ceiling', interest_ceiling=ceiling,
                                 normal_ebit=result.normalized_ebit, interest=interest, tax_rate=tax)
                    amount = min(amount, ceiling)
            return amount, 'through cycle', result.years_used
        method = 'normalisation refused'
        audit['refusal'] = result.notes[-1]
        audit['refusal_code'] = result.refusal_code
    else:
        method = 'short history'
    recent = _fiscal_window(history, year, FALLBACK_WINDOW_YEARS)
    audit['fiscal_years'] = recent.dropna().index.year.tolist()
    fallback = _to_common(recent.mean(), net, common)
    return min(latest, fallback), method, int(recent.count())


@complete_or_nothing
def run_single_analysis(
    ticker: str,
    start_date: str,
    end_date: str,
    ticker_info: Dict[str, Any],
    db_client=None,
    include_scuttlebutt: bool = True,
) -> Optional[Dict[str, Any]]:
    """
    Run MOSEE analysis on a single ticker with full intelligence.

    Args:
        ticker: Stock ticker symbol.
        start_date: Price-history start (YYYY-MM-DD).
        end_date: Price-history end (YYYY-MM-DD).
        ticker_info: Metadata dict (name/industry/country/cap). May be an empty dict when unknown.
        db_client: Optional DB client for warehouse-first fundamentals and
            financial-history persistence (weekly/on-demand paths).
        include_scuttlebutt: compute the Fisher scuttlebutt / competitive-advantage
            block (one extra info fetch, tolerant of failure). Default True so all
            three paths produce the same all_metrics richness.

    Returns analysis data dictionary or None if analysis failed. Raises SourceUnavailable
    when a source could not be reached: a rating from partial data must never be saved.
    """
    ticker_info = ticker_info or {}

    from MOSEE.data_retrieval.sec_edgar import _fiscal_end
    from MOSEE.data_retrieval.fundamental_data import (
        fundamental_downloads, net_income_expected,
        balance_sheet_data_dic, dividends_expected_dic, stock_buybacks_expected,
        income_statement_data_dic, cash_flow_data_dic, interest_cover_inputs,
        get_owners_earnings, get_invested_capital, get_shares_outstanding, latest_value,
        dataframe_to_json, fill_reported_eps_profit, presume_one_off_rise
    )
    from MOSEE.data_retrieval.market_data import (
        get_stock_data, get_reporting_currency, get_exchange_rate_to_usd,
        convert_dataframe_to_usd, convert_value_to_usd
    )
    from MOSEE.fundamental_analysis.indicators import (
        get_earnings_equity, calculate_graham_number,
        calculate_roe, calculate_roic, calculate_interest_coverage,
        calculate_debt_to_equity, get_lynch_metrics,
        calculate_graham_defensive_criteria
    )
    from MOSEE.fundamental_analysis.valuation import (
        dcf_valuation, pad_valuation, pad_valuation_dividend,
        book_value, calculate_average_price
    )
    from MOSEE.fundamental_analysis.magic_formula import calculate_magic_formula_metrics
    from MOSEE.fundamental_analysis.growth_metrics import get_fisher_metrics
    from MOSEE.MOS import mos_dollar
    from MOSEE.confidence import calculate_confidence
    from MOSEE.mosee_intelligence import generate_mosee_intelligence, compute_implied_annual_return, return_dividend_yield

    try:
        # Get stock data
        stock_data, stock_cap, stock_currency = get_stock_data(ticker, start_date, end_date)
        require_all_sources()

        if stock_data is None or stock_data.empty:
            print(f"✗ No price data", end=" ")
            return None

        # yfinance may append a trailing placeholder row with a NaN close
        # (pre-open / holiday padding on non-US exchanges) — use the last VALID
        # close, never blindly iloc[-1], or the ticker silently skips.
        valid_close = stock_data['Close'].dropna()
        if valid_close.empty:
            print(f"✗ No valid close prices", end=" ")
            return None
        current_price = valid_close.iloc[-1]
        # Ensure current_price is a scalar (yfinance may return Series with ticker index)
        if hasattr(current_price, 'item'):
            current_price = current_price.item()
        elif hasattr(current_price, 'iloc'):
            current_price = current_price.iloc[0]
        if pd.isnull(current_price):
            print(f"✗ No valid close prices", end=" ")
            return None

        # Already downloaded for this analysis, so storing it costs no request.
        # Saved before the fundamentals gates: a ticker with prices but no usable
        # statements still has its prices kept.
        if db_client is not None:
            db_client.save_price_history(ticker, stock_data, stock_currency)

        # Get fundamental data (warehouse-first, then external APIs)
        fundamentals = fundamental_downloads(ticker, db_client=db_client)
        require_all_sources()  # before anything below is stored as history
        cash_flow = fundamentals['cash_flow_statements']
        balance_sheet = fundamentals['balance_sheet_statements']
        income_statement = fundamentals['income_sheet_statements']

        if cash_flow is None or cash_flow.empty:
            print(f"✗ Empty cash flow statement", end=" ")
            return None
        if balance_sheet is None or balance_sheet.empty:
            print(f"✗ Empty balance sheet", end=" ")
            return None
        # An empty income statement otherwise produces a full row with zeroed
        # earnings (EPS, revenue, margins all 0) — abort like the other statements.
        if income_statement is None or income_statement.empty:
            print(f"✗ Empty income statement", end=" ")
            return None

        # ========== HISTORY METADATA ==========
        income_years = len(income_statement.columns) if income_statement is not None and not income_statement.empty else 0
        balance_years = len(balance_sheet.columns) if balance_sheet is not None and not balance_sheet.empty else 0
        cashflow_years = len(cash_flow.columns) if cash_flow is not None and not cash_flow.empty else 0
        max_years = max(income_years, balance_years, cashflow_years)
        # Detect which extended source was used based on year count.
        # yfinance alone caps at ~4 years; any more means an external source helped.
        # The actual source is determined by the priority chain in fundamental_downloads():
        #   1. Yahoo Timeseries (all stocks)  2. SEC EDGAR (US)  3. FMP (global, key needed)
        if max_years > 5:
            used_sec = 'SEC EDGAR' in fundamentals.get('sources', ())
            data_source = "yfinance + SEC EDGAR" if used_sec else "yfinance + Yahoo Extended"
        else:
            data_source = "yfinance"
        print(f"    Data coverage: {max_years} years ({data_source})")

        # ========== CAPTURE RAW DATA (before currency conversion) ==========
        raw_balance_sheet = dataframe_to_json(balance_sheet)
        raw_income_statement = dataframe_to_json(income_statement)
        raw_cash_flow = dataframe_to_json(cash_flow)

        # ========== SAVE TO FINANCIAL HISTORY WAREHOUSE ==========
        # Stored in original reporting currency (before USD conversion).
        # Replace legacy rows once, then preserve corrected history.
        reporting_currency = fundamentals.get('reporting_currency') or get_reporting_currency(ticker, fundamentals)
        # Without Yahoo's per-figure tags only the company label is left, and that
        # label is sometimes wrong. Where it would change the units, or there is no
        # label and the code is a guess from the ticker suffix, skip and retry later
        # rather than store a valuation that may be out by the FX rate.
        if fundamentals.get('currency_conflict') or not fundamentals.get('currency_verified') and (
                not fundamentals.get('original_reporting_currency') or reporting_currency != stock_currency):
            print(f"✗ Statement currency unverified ({reporting_currency} vs {stock_currency})", end=" ")
            return None
        if db_client is not None:
            wh_saved = 0
            wh_saved += db_client.save_financial_history(
                ticker, 'income_statement', raw_income_statement,
                currency=reporting_currency, source=HISTORY_SOURCE)
            wh_saved += db_client.save_financial_history(
                ticker, 'balance_sheet', raw_balance_sheet,
                currency=reporting_currency, source=HISTORY_SOURCE)
            wh_saved += db_client.save_financial_history(
                ticker, 'cash_flow', raw_cash_flow,
                currency=reporting_currency, source=HISTORY_SOURCE)
            if wh_saved > 0:
                print(f"    [Warehouse] Saved {wh_saved} new year-records")

        accounts_end = max(income_statement.columns).date()

        # The snapshot retains actual period ends for future joins. All
        # metric histories use the same fiscal years as the warehouse keys.
        cash_flow = cash_flow.rename(columns=_fiscal_end)
        balance_sheet = balance_sheet.rename(columns=_fiscal_end)
        income_statement = income_statement.rename(columns=_fiscal_end)

        # After the warehouse save: a worked-out profit is never stored as reported.
        income_statement, profit_from_eps = fill_reported_eps_profit(income_statement)
        if profit_from_eps:
            print(f"    {income_statement.columns[-1].year} profit worked out from EPS x shares")

        # ========== CURRENCY CONVERSION ==========
        # Get reporting currency and convert all financial data to USD
        # (reporting_currency already fetched above for warehouse)

        # Get exchange rates (fetch once and reuse for efficiency).
        # USD never needs a lookup. A None rate for a non-USD currency means the
        # FX fetch failed — skip the ticker rather than convert with a fabricated
        # 1.0 rate, which would corrupt every value in the row.
        reporting_to_usd_rate = 1.0 if reporting_currency == 'USD' else get_exchange_rate_to_usd(reporting_currency)
        trading_to_usd_rate = 1.0 if stock_currency == 'USD' else get_exchange_rate_to_usd(stock_currency)

        if reporting_currency != 'USD' and reporting_to_usd_rate is None:
            print(f"✗ No FX rate for reporting currency {reporting_currency}", end=" ")
            return None
        if stock_currency != 'USD' and trading_to_usd_rate is None:
            print(f"✗ No FX rate for trading currency {stock_currency}", end=" ")
            return None

        # Get shares outstanding
        shares_outstanding = get_shares_outstanding(ticker)
        # Before the currency step and the fallback below, both of which trip over or hide a
        # missing count. The market value was built from the fast_info count, so that one has
        # to have caught up too.
        splits = stock_data.attrs.get('splits')
        if splits:
            accounts = (balance_sheet.loc['Ordinary Shares Number']
                        if 'Ordinary Shares Number' in balance_sheet.index else None)
            check_share_count(
                splits, latest_value(accounts), [shares_outstanding, stock_data.attrs.get('shares')],
                datetime.strptime(end_date, '%Y-%m-%d').date())

        # Convert financial statements from reporting currency to USD
        if reporting_currency != 'USD':
            print(f"    Converting financials from {reporting_currency} to USD (rate: {reporting_to_usd_rate:.6f})")
            cash_flow = convert_dataframe_to_usd(cash_flow, reporting_currency, reporting_to_usd_rate)
            balance_sheet = convert_dataframe_to_usd(balance_sheet, reporting_currency, reporting_to_usd_rate)
            if income_statement is not None and not income_statement.empty:
                income_statement = convert_dataframe_to_usd(income_statement, reporting_currency, reporting_to_usd_rate)

        # Convert market cap and price from trading currency to USD
        if stock_currency != 'USD':
            print(f"    Converting market data from {stock_currency} to USD (rate: {trading_to_usd_rate:.6f})")
            current_price = convert_value_to_usd(current_price, stock_currency, trading_to_usd_rate)
            stock_cap = convert_value_to_usd(stock_cap, stock_currency, trading_to_usd_rate)

        if shares_outstanding == 0:
            shares_outstanding = stock_cap / current_price if current_price > 0 else 1

        # ========== BUILD RAW DATA SNAPSHOT ==========
        raw_data = {
            'balance_sheet': raw_balance_sheet,
            'income_statement': raw_income_statement,
            'cash_flow': raw_cash_flow,
            'market_data': {
                'current_price': float(current_price) if not pd.isna(current_price) else None,
                'market_cap': float(stock_cap) if not pd.isna(stock_cap) else None,
                'shares_outstanding': float(shares_outstanding) if not pd.isna(shares_outstanding) else None,
                'stock_currency': stock_currency,
                'reporting_currency': reporting_currency,
                'trading_to_usd_rate': float(trading_to_usd_rate) if not pd.isna(trading_to_usd_rate) else 1.0,
                'reporting_to_usd_rate': float(reporting_to_usd_rate) if not pd.isna(reporting_to_usd_rate) else 1.0,
            },
            'currency_info': {
                'stock_currency': stock_currency,
                'reporting_currency': reporting_currency,
                'trading_to_usd_rate': float(trading_to_usd_rate) if not pd.isna(trading_to_usd_rate) else 1.0,
                'reporting_to_usd_rate': float(reporting_to_usd_rate) if not pd.isna(reporting_to_usd_rate) else 1.0,
                'converted_to_usd': reporting_currency != 'USD' or stock_currency != 'USD',
            },
        }

        # Calculate base metrics
        balance_sheet_dic = balance_sheet_data_dic(balance_sheet)
        dividends_dic = dividends_expected_dic(cash_flow)
        stock_buybacks_dic = stock_buybacks_expected(cash_flow)

        # Income statement metrics
        income_dic = income_statement_data_dic(income_statement)
        disclosed_gains = income_dic['one_off_gains']
        if profit_from_eps:
            income_dic['one_off_gains'] = presume_one_off_rise(income_dic['net_income'], disclosed_gains)
        total_debt_latest = latest_value(balance_sheet_dic['total_debt'])
        cf_dic = cash_flow_data_dic(cash_flow)
        earnings_audit = {}
        # A stale balance sheet cannot verify zero debt in the income year.
        same_year = balance_sheet.columns[-1].year == income_statement.columns[-1].year
        normal, normal_method, normal_years = _earnings_basis(
            income_dic, total_debt_latest if same_year else None, earnings_audit, cf_dic['depreciation'])
        if profit_from_eps and normal is not None:
            # A worked-out year may lower normal earnings but never raise them.
            last_full = income_statement_data_dic(income_statement.iloc[:, :-1])
            debt = balance_sheet_dic['total_debt']
            last_debt = latest_value(debt[debt.index.year == income_statement.columns[-2].year]) if debt is not None else None
            before = _earnings_basis(last_full, last_debt, depreciation=cf_dic['depreciation'])[0]
            normal = min(normal, last_full['common_income_latest'] if before is None else before)
        net_income_dic = net_income_expected(cash_flow, 10, income_statement=income_statement,
                                             normal_earnings=normal, one_off_gains=income_dic['one_off_gains'])
        valuation_income = dict(net_income_dic, net_income_average=normal)

        # Owner earnings (Buffett)
        owners_earnings_dic = get_owners_earnings(income_statement, cash_flow, cf_dic)

        # Invested capital
        invested_capital_dic = get_invested_capital(balance_sheet)

        missing_critical_rows = (
            balance_sheet_dic['missing_critical_rows'] + income_dic['missing_critical_rows']
            + cf_dic['missing_critical_rows']
        )
        if latest_value(owners_earnings_dic['net_income']) is None:
            missing_critical_rows.append('cash_flow_net_income')

        # The legacy DCF and PAD totals use income. The composite DCF uses FCF.
        income_known = normal is not None
        unmodeled = _is_unmodeled_financial(ticker_info.get('industry'))
        if income_known and not unmodeled:
            dcf_value, dcf_breakdown = dcf_valuation(net_income_dic, detailed=True)
            pad_value, pad_breakdown = pad_valuation(valuation_income, detailed=True)
        else:
            dcf_value = pad_value = None
            dcf_breakdown = pad_breakdown = {'unavailable': 'missing current net income'}
        market_average_value = calculate_average_price(stock_data)
        # Market MoS compares current_price (converted to USD above) against the
        # historical average close. stock_data['Close'] is NEVER FX-converted by
        # get_stock_data (only minor-unit division), so the average is in the
        # trading currency — convert it with the SAME trading_to_usd_rate so both
        # sides of the MoS ratio are in USD. trading_to_usd_rate is guaranteed
        # non-None here (skipped above otherwise); no fabricated rate is used.
        if stock_currency != 'USD':
            market_average_value = convert_value_to_usd(market_average_value, stock_currency, trading_to_usd_rate)
        if unmodeled:
            pad_dividend_valuation = pad_div_breakdown = None
        else:
            pad_dividend_valuation, pad_div_breakdown = pad_valuation_dividend(dividends_dic, detailed=True)
        book_valuation, book_breakdown = book_value(balance_sheet_dic, detailed=True)

        # Calculate per-share values
        def per_share(value):
            return value / shares_outstanding if value is not None and shares_outstanding > 0 else None

        book_value_per_share = per_share(book_valuation)
        eps = per_share(normal)
        earnings_equity = get_earnings_equity(valuation_income, stock_cap) if income_known else None

        # ========== BOOK INTELLIGENCE METRICS ==========

        # Graham Metrics
        graham_number = calculate_graham_number(eps, book_value_per_share)
        graham_mos = None if unmodeled else mos_dollar(current_price, graham_number)

        revenue = income_dic['revenue_latest']
        current_assets_latest = latest_value(balance_sheet_dic['current_assets'])
        current_liabilities_latest = latest_value(balance_sheet_dic['current_liabilities'])
        long_term_debt_latest = latest_value(balance_sheet_dic['long_term_debt'])

        net_income_series = pd.Series()
        if 'net_income_df' in net_income_dic and isinstance(net_income_dic['net_income_df'], pd.Series):
            net_income_series = net_income_dic['net_income_df']

        dividends_series = pd.Series()
        if 'dividends_df' in dividends_dic and isinstance(dividends_dic['dividends_df'], pd.Series):
            dividends_series = dividends_dic['dividends_df']

        # Graham stability and growth use one share basis throughout.
        # Neither the 10-K EPS series nor historic share counts are comparable
        # across splits. Preserve gaps instead of splicing different numerators.
        common = income_dic['common_income']
        net_income_per_share_series = common / shares_outstanding if shares_outstanding > 0 else pd.Series(dtype=float)
        eps_10yr_ago = (float(net_income_per_share_series.iloc[0])
                        if len(net_income_per_share_series) >= 3 else 0)

        graham_criteria = calculate_graham_defensive_criteria(
            revenue=revenue,
            # None (missing critical row) → 0 so the criterion fails honestly.
            current_assets=current_assets_latest if current_assets_latest is not None else 0,
            current_liabilities=current_liabilities_latest if current_liabilities_latest is not None else 0,
            long_term_debt=long_term_debt_latest,
            net_income_history=net_income_per_share_series,
            dividends_history=dividends_series,
            eps_current=eps,
            eps_10yr_ago=eps_10yr_ago,
            current_price=current_price,
            book_value_per_share=book_value_per_share
        )
        graham_score = graham_criteria.score

        pe_ratio = mos_dollar(current_price, eps)
        pb_ratio = mos_dollar(current_price, book_value_per_share)

        # Buffett/Munger Metrics
        # None when the equity row was absent (Phase 1.1) — calculate_roe /
        # calculate_debt_to_equity return None for None-or-<=0 equity (Phase 1.3),
        # so a missing/negative-equity company reads "unknown", not ROE 0.0 / D-E inf.
        stockholders_equity = latest_value(balance_sheet_dic['stockholders_equity'])
        net_income_latest = income_dic['net_income_latest']
        equity = balance_sheet_dic['stockholders_equity']
        mean_equity = None
        if same_year and stockholders_equity is not None and stockholders_equity > 0:
            matched = equity[equity.index.year.isin(earnings_audit.get('fiscal_years', []))].dropna()
            if not matched.empty:
                mean_equity = float(matched.mean())
        normal_roe = calculate_roe(normal, mean_equity)
        latest_after_gains_roe = calculate_roe(earnings_audit.get('latest_after_gains'), stockholders_equity)
        roe = (min(normal_roe, latest_after_gains_roe)
               if normal_roe is not None and latest_after_gains_roe is not None else None)
        invested_capital = invested_capital_dic['invested_capital_latest']
        ebit = income_dic['ebit_latest']
        roic = (calculate_roic(ebit * 0.75, invested_capital)
                if ebit is not None and invested_capital is not None else None)
        # None (not 0) when absent: a missing interest expense is unknown, not
        # "no debt" — defaulting to 0 falsely awarded max interest-coverage points.
        interest_expense = income_dic.get('interest_expense_latest', None)

        debt_to_equity = calculate_debt_to_equity(total_debt_latest, stockholders_equity)
        interest_coverage = calculate_interest_coverage(ebit, interest_expense)

        # Phase 1.4: negative-equity-from-buybacks detection. A buyback-heavy
        # compounder (AZO archetype) can carry NEGATIVE book equity while earning
        # strongly; ROE/D-E are None (Phase 1.3), so the Buffett read falls back
        # to ROIC + owner-earnings with re-normalized weights. Only fire when the
        # cause is unambiguous — equity KNOWN-negative (not merely missing),
        # company profitable on average, and a real net-buyback history. An
        # ambiguous negative equity (accumulated losses, not buybacks) gets NO
        # alternative read — quality stays low, honestly.
        _ni_avg = net_income_dic.get('net_income_average', 0)
        _buyback_avg = stock_buybacks_dic.get('buyback_average', 0)
        negative_equity_from_buybacks = bool(
            income_known and stockholders_equity is not None and stockholders_equity < 0
            and _ni_avg is not None and _ni_avg > 0
            and _buyback_avg is not None and _buyback_avg > 0
        )
        equity_note = 'negative equity from buybacks' if negative_equity_from_buybacks else None

        reported_owner = owners_earnings_dic['owners_earnings_latest']
        owner_earnings_latest = latest_common_owner = None
        if income_known and reported_owner is not None:
            adjustment = latest_value(owners_earnings_dic['depreciation']) - owners_earnings_dic['avg_capex']
            owner_earnings_latest = normal + adjustment
            latest_common_owner = income_dic['common_income_latest'] + adjustment
        owner_earnings_per_share = per_share(owner_earnings_latest)
        owner_earnings_yield = (owner_earnings_latest / stock_cap
                                if owner_earnings_latest is not None and stock_cap > 0 else None)

        # Store missing inputs separately from genuine zero or negative valuations.
        dropped_methods = {}
        for method, fields in {
            'Quality-Adjusted Book Value': ('total_assets', 'total_liabilities'),
            'DCF': ('operating_cash_flow', 'capex'),
            # Debt also affects ROIC persistence. Losing a weak year can
            # otherwise raise the value of the remaining methods.
            'Magic Formula earnings yield': ('total_debt', 'ebit'),
            'Owner Earnings (Buffett)': ('cash_flow_net_income', 'depreciation', 'capex', 'net_income', 'common_income'),
        }.items():
            missing = [field for field in fields if field in missing_critical_rows]
            if missing:
                dropped_methods[method] = missing
        if not income_known:
            dropped_methods['Income DCF and PAD'] = [
                'common_income' if 'common_income' in missing_critical_rows else 'net_income']
        if eps is None:
            dropped_methods['Quality-Adjusted P/E'] = dropped_methods.get('Income DCF and PAD', ['shares'])

        # Keep earnings_growth as-is (0 stays 0). Imputing a phantom 5% growth
        # for data-poor stocks doubles fair value in the owner-earnings perpetuity.
        # Use the SIGNED growth rate (not abs()) so a declining-earnings company
        # reaches the declining-earnings path instead of reading as "growing".
        earnings_growth = net_income_dic.get('net_income_average_growth', 0) if income_known else 0

        liquid_assets = latest_value(balance_sheet_dic['cash_and_investments'])
        # A bank's or insurer's deferred lines are part of its business, not prepaid orders.
        prepaid, prepaid_ceiling = (None, None) if unmodeled else balance_sheet_dic['customers_money']
        own_cash = max(0., liquid_assets - prepaid) if prepaid and liquid_assets is not None else liquid_assets

        lynch_metrics = get_lynch_metrics(
            current_price=current_price,
            eps=eps,
            earnings_growth_rate=earnings_growth,
            cash=own_cash,
            total_debt=total_debt_latest,
            shares_outstanding=shares_outstanding,
            inventory=latest_value(balance_sheet_dic['inventory']),
            revenue=revenue,
            dividend_yield=0
        )
        peg_ratio = lynch_metrics.get('peg_ratio')
        lynch_category = lynch_metrics.get('lynch_category', 'Unknown')
        net_cash_per_share = lynch_metrics.get('net_cash_per_share', 0)

        # Greenblatt Magic Formula
        net_ppe = latest_value(balance_sheet_dic['net_ppe'])

        magic_formula = calculate_magic_formula_metrics(
            ticker=ticker,
            ebit=ebit,
            market_cap=stock_cap,
            total_debt=total_debt_latest,
            cash=liquid_assets,
            current_assets=current_assets_latest,
            current_liabilities=current_liabilities_latest,
            net_ppe=net_ppe
        )
        earnings_yield = magic_formula.earnings_yield
        return_on_capital = magic_formula.return_on_capital

        # Fisher Growth Metrics
        revenue_series = income_dic.get('revenue', pd.Series())
        operating_margin_series = income_dic.get('operating_margin', pd.Series())
        net_margin_series = income_dic.get('net_margin', pd.Series())

        fisher_metrics = get_fisher_metrics(
            revenue_series=revenue_series,
            operating_margin_series=operating_margin_series,
            net_margin_series=net_margin_series,
            net_income_series=net_income_series,
            dividends_series=dividends_series,
            roe=roe
        )
        sales_cagr = fisher_metrics.sales_cagr if revenue is not None else None
        margin_trend = fisher_metrics.margin_trend
        margin_trend_score = fisher_metrics.margin_trend_score
        growth_quality_score = fisher_metrics.growth_quality_score

        # MoS Calculations
        # mos_dollar returns None when the value marker is NaN/Inf/<=0 — that
        # method's MoS/MOSEE is then stored as None (unknown), not a poison NaN.
        market_mos = None if unmodeled else mos_dollar(current_price, market_average_value)
        pad_mos = mos_dollar(stock_cap, pad_value)
        dcf_mos = mos_dollar(stock_cap, dcf_value)
        pad_dividend_mos = mos_dollar(stock_cap, pad_dividend_valuation)
        book_mos = None if unmodeled else mos_dollar(stock_cap, book_valuation)

        # MOSEE calculations — per-method, not blanket zeroing
        # MOSEE = earnings_equity × (1/MoS). Only valid when both MoS > 0 and earnings_equity > 0.
        # When MoS is None/negative (intrinsic value unknown or negative), or earnings
        # are negative, that method's MOSEE is None — but other methods may still be valid.
        def _calc_mosee(mos_val, ee):
            if mos_val is None or ee is None or mos_val <= 0 or ee <= 0:
                return None
            return ee * (1 / mos_val)

        market_MOSEE = _calc_mosee(market_mos, earnings_equity)
        pad_MOSEE = _calc_mosee(pad_mos, earnings_equity)
        dcf_MOSEE = _calc_mosee(dcf_mos, earnings_equity)
        pad_dividend_MOSEE = _calc_mosee(pad_dividend_mos, earnings_equity)
        book_MOSEE = _calc_mosee(book_mos, earnings_equity)

        # Confidence score
        confidence = calculate_confidence(
            cash_flow_df=cash_flow,
            balance_sheet_df=balance_sheet,
            market_cap=stock_cap,
            current_price=current_price,
            dcf_value=dcf_value,
            pad_value=pad_value,
            book_value=book_valuation,
            income_statement_df=income_statement,
            missing_critical_rows=missing_critical_rows, dropped_methods=dropped_methods
        )

        # ========== FISHER SCUTTLEBUTT (competitive advantage) ==========
        # Additive, all_metrics-only. Never feeds a verdict/score; a failed fetch
        # never blocks the analysis. Computed for ALL paths so the on-demand and
        # weekly rows carry the same scuttlebutt data the UI (CompetitorAnalysis)
        # consumes.
        scuttlebutt = None
        scuttlebutt_info = {}
        rd_intensity_latest = None
        sga_ratio_latest = None
        if include_scuttlebutt:
            from MOSEE.scoring.scuttlebutt import calculate_scuttlebutt_score
            from MOSEE.data_retrieval.market_data import get_scuttlebutt_info
            try:
                scuttlebutt_info = get_scuttlebutt_info(ticker) or {}
            except Exception as e:
                print(f"    Could not fetch scuttlebutt info: {e}")
                scuttlebutt_info = {}

            rd_intensity_series = income_dic.get('rd_intensity', pd.Series())
            sga_ratio_series = income_dic.get('sga_ratio', pd.Series())
            gross_margin_series = income_dic.get('gross_margin', pd.Series())

            rd_intensity_latest = float(rd_intensity_series.iloc[-1]) if isinstance(rd_intensity_series, pd.Series) and len(rd_intensity_series) > 0 and not pd.isna(rd_intensity_series.iloc[-1]) else None
            sga_ratio_latest = float(sga_ratio_series.iloc[-1]) if isinstance(sga_ratio_series, pd.Series) and len(sga_ratio_series) > 0 and not pd.isna(sga_ratio_series.iloc[-1]) else None
            sga_ratio_earliest = float(sga_ratio_series.iloc[0]) if isinstance(sga_ratio_series, pd.Series) and len(sga_ratio_series) > 1 and not pd.isna(sga_ratio_series.iloc[0]) else None
            gross_margin_latest = float(gross_margin_series.iloc[-1]) if isinstance(gross_margin_series, pd.Series) and len(gross_margin_series) > 0 and not pd.isna(gross_margin_series.iloc[-1]) else 0

            growth_consistency = 0
            if hasattr(fisher_metrics, 'details') and 'sales' in fisher_metrics.details:
                growth_consistency = fisher_metrics.details['sales'].get('growth_consistency', 0)

            earnings_cls_info = net_income_dic.get('earnings_classification', {})

            scuttlebutt_metrics = {
                'sales_cagr': sales_cagr,
                'growth_consistency': growth_consistency,
                'gross_margin_latest': gross_margin_latest,
                'margin_trend_score': margin_trend_score,
                'rd_intensity_latest': rd_intensity_latest,
                'sga_ratio_latest': sga_ratio_latest,
                'sga_ratio_earliest': sga_ratio_earliest,
                'free_cash_flow': cf_dic.get('fcf_latest', 0),
                'net_income_latest': income_dic.get('net_income_latest', net_income_dic['net_income_average']),
                'debt_to_equity': debt_to_equity,
                'interest_coverage': interest_coverage,
                'earnings_classification': earnings_cls_info.get('classification', 'Unknown'),
                'earnings_cv': earnings_cls_info.get('cv'),
                'revenue_latest': income_dic.get('revenue_latest', 0),
                'employee_count': scuttlebutt_info.get('employee_count'),
                'insider_held': scuttlebutt_info.get('insider_held'),
                'institutional_held': scuttlebutt_info.get('institutional_held'),
            }
            scuttlebutt = calculate_scuttlebutt_score(scuttlebutt_metrics)

        # Compile all metrics for intelligence engine
        all_metrics = {
            'graham_score': graham_score,
            'graham_criteria_score': graham_score,
            'graham_mos': graham_mos,
            'pe_ratio': pe_ratio,
            'pb_ratio': pb_ratio,
            # None when either current-assets/liabilities row was absent (Phase 1.1)
            # — an unknown ratio, not a fabricated 0. Unused by scoring; display-only.
            'current_ratio': (current_assets_latest / current_liabilities_latest) if (current_assets_latest is not None and current_liabilities_latest is not None and current_liabilities_latest > 0) else None,
            'roe': roe,
            'roic': roic,
            'debt_to_equity': debt_to_equity,
            'interest_coverage': interest_coverage,
            # Phase 1.4 — negative-equity-from-buybacks alternative Buffett read.
            'stockholders_equity': stockholders_equity,
            'negative_equity_from_buybacks': negative_equity_from_buybacks,
            'equity_note': equity_note,
            'owner_earnings_yield': owner_earnings_yield,
            'owner_earnings_per_share': owner_earnings_per_share,
            'peg_ratio': peg_ratio,
            'earnings_growth': earnings_growth,
            'lynch_category': lynch_category,
            'net_cash_per_share': net_cash_per_share,
            'current_price': current_price,
            'earnings_yield': earnings_yield,
            'return_on_capital': return_on_capital,
            'sales_cagr': sales_cagr,
            'margin_trend': margin_trend,
            'margin_trend_score': margin_trend_score,
            'growth_quality_score': growth_quality_score,
            'eps': eps,
            'book_value_per_share': book_value_per_share,
            'free_cash_flow': cf_dic.get('fcf_latest'),
            'average_free_cash_flow': cf_dic['fcf_avg'],
            'net_income_latest': net_income_latest,
            'book_retention_reason': ('sector not modelled' if unmodeled else
                                      _book_retention_reason(balance_sheet, balance_sheet_dic,
                                                             income_dic, invested_capital_dic, profit_from_eps)),
            'shares_outstanding': shares_outstanding,
            'industry_pe': 15,
            # Phase 1.6 — financial-sector gate. When the industry is an unmodeled
            # financial (bank/insurer/etc.), the verdict is capped at WATCHLIST.
            'industry': ticker_info.get('industry'),
            'is_unmodeled_financial': unmodeled,
            # Critical metrics for earnings power check in verdict determination
            'earnings_equity': earnings_equity,
            'market_cap': stock_cap,
            'net_income': normal,
            # History metadata — how much data backs the analysis
            'years_of_history': max_years,
            'data_source': data_source,
            # Missing critical financial rows (Phase 1.1) — honest audit trail.
            'missing_critical_rows': missing_critical_rows,
            'dropped_methods': dropped_methods,
            'income_years': income_years,
            'observed_income_years': _observed_income_years(income_dic['net_income']),
            'latest_eps': _current_eps(income_dic, shares_outstanding),
            'latest_common_income': income_dic['common_income_latest'],
            'latest_roe': calculate_roe(income_dic['common_income_latest'], stockholders_equity),
            'latest_earnings_yield': (income_dic['common_income_latest'] / stock_cap
                                      if income_dic['common_income_latest'] is not None and stock_cap > 0 else None),
            'magic_formula_earnings_yield': earnings_yield,
            'normal_earnings_yield': earnings_equity,
            'normal_roe': normal_roe,
            'mean_equity': mean_equity,
            'litigation_skips': income_dic['litigation_skips'],
            'earnings_audit': earnings_audit,
            'latest_owner_earnings_per_share': per_share(latest_common_owner),
            'normal_earnings': normal,
            'profit_from_eps': profit_from_eps,
            'normal_earnings_method': normal_method,
            'normal_years': normal_years,
            'one_off_gains': {str(date.year): float(gain) for date, gain in disclosed_gains.items()
                              if gain > 0 and pd.notna(income_dic['net_income'][date])},
            'balance_sheet_years': balance_years,
            'cashflow_years': cashflow_years,
            # Shareholder return metrics
            'dividend_yield': dividends_dic.get('dividends_average', 0) / stock_cap if stock_cap > 0 else None,
            'buyback_yield': stock_buybacks_dic.get('buyback_average', 0) / stock_cap if stock_cap > 0 else None,
        }

        # Add earnings data for visualization
        # Historical net income (serialize pandas Series to dict)
        historical_earnings = []
        if 'net_income_df' in net_income_dic and isinstance(net_income_dic['net_income_df'], pd.Series):
            ni_series = net_income_dic['net_income_df'].dropna()
            for date_idx, value in ni_series.items():
                year = date_idx.year if hasattr(date_idx, 'year') else str(date_idx)[:4]
                historical_earnings.append({
                    'year': int(year),
                    'net_income': float(value) if not pd.isna(value) else 0
                })

        # PAD projections use the same common earnings as the engine total.
        net_income_avg = net_income_dic.get('net_income_average', 0)
        growth_rate = net_income_dic.get('net_income_average_growth', 0)
        projection_method = net_income_dic.get('projection_method', 'flat')
        current_year = datetime.now().year
        pad_projections = []

        # Use the same logic as the projection engine:
        # For cyclical/turnaround/poor-fit, use normalized earnings with modest growth
        projection_base = normal if income_known else 0
        if projection_method == 'normalized':
            modest_growth = max(0, min(growth_rate, 0.05))
            cons_growth_n = modest_growth * 0.5
            opt_growth_n = min(modest_growth * 1.5, 0.08)
            for i in range(10):
                projected_year = current_year + i + 1
                projected_income = projection_base * ((1 + modest_growth) ** (i + 1))
                cons_income = (projection_base * 0.85) * ((1 + cons_growth_n) ** (i + 1))
                opt_income = (projection_base * 1.15) * ((1 + opt_growth_n) ** (i + 1))
                pad_projections.append({
                    'year': projected_year,
                    'net_income': max(0, float(projected_income)) if not pd.isna(projected_income) else 0,
                    'conservative': max(0, float(cons_income)),
                    'optimistic': max(0, float(opt_income)),
                })
        else:
            # Scenario growth rates (flip direction for negative growth)
            if growth_rate >= 0:
                cons_growth = growth_rate * 0.7
                opt_growth = min(growth_rate * 1.2, 0.20)
            else:
                cons_growth = growth_rate * 1.3   # steeper decline
                opt_growth = growth_rate * 0.5    # slower decline
            for i in range(10):
                projected_year = current_year + i + 1
                projected_income = projection_base * ((1 + growth_rate) ** (i + 1))
                cons_income = (projection_base * 0.9) * ((1 + cons_growth) ** (i + 1))
                opt_income = (projection_base * 1.1) * ((1 + opt_growth) ** (i + 1))
                pad_projections.append({
                    'year': projected_year,
                    'net_income': max(0, float(projected_income)) if not pd.isna(projected_income) else 0,
                    'conservative': max(0, float(cons_income)),
                    'optimistic': max(0, float(opt_income)),
                })

        # DCF projected earnings (from linear regression / normalized — already floored at 0)
        # Widening uncertainty band: 10% at year 1, +2% per year → 28% at year 10
        dcf_projections = []
        expected_net_income = net_income_dic.get('expected_net_income', [])
        for i, income in enumerate(expected_net_income):
            projected_year = current_year + i + 1
            base_income = max(0, float(income)) if not pd.isna(income) else 0
            uncertainty_pct = 0.10 + 0.02 * i
            dcf_projections.append({
                'year': projected_year,
                'net_income': base_income,
                'conservative': max(0, base_income * (1 - uncertainty_pct)),
                'optimistic': base_income * (1 + uncertainty_pct),
            })

        all_metrics['historical_earnings'] = historical_earnings
        all_metrics['pad_projections'] = pad_projections if income_known and not unmodeled else []
        all_metrics['dcf_projections'] = dcf_projections if income_known and not unmodeled else []

        # ===== SHAREHOLDER RETURNS: Dividends & Share Capital =====
        # Historical dividends paid (positive = cash returned to shareholders)
        if 'dividends_df' in dividends_dic and isinstance(dividends_dic['dividends_df'], pd.Series):
            div_series = dividends_dic['dividends_df'].dropna()
            all_metrics['historical_dividends'] = []
            for date_idx, val in div_series.items():
                year = date_idx.year if hasattr(date_idx, 'year') else int(str(date_idx)[:4])
                all_metrics['historical_dividends'].append({
                    'year': int(year),
                    'value': float(val) if not pd.isna(val) else 0
                })
        else:
            all_metrics['historical_dividends'] = []

        all_metrics['dividend_growth_rate'] = float(dividends_dic.get('dividend_average_growth', 0))

        # Historical share repurchases and issuances (separate series for clarity)
        # Repurchases: positive = money spent buying back shares
        # Issuances: positive = money received from issuing shares
        # Net buybacks: positive = net buyer (reducing shares), negative = net issuer (diluting)
        repurchases_series = stock_buybacks_dic.get('stock_buybacks_df', pd.Series())
        issuances_series = stock_buybacks_dic.get('stock_issued', pd.Series())

        historical_repurchases = []
        if isinstance(repurchases_series, pd.Series):
            for date_idx, val in repurchases_series.dropna().items():
                year = date_idx.year if hasattr(date_idx, 'year') else int(str(date_idx)[:4])
                historical_repurchases.append({
                    'year': int(year),
                    'value': float(val) if not pd.isna(val) else 0
                })
        all_metrics['historical_net_buybacks'] = historical_repurchases

        historical_issuances = []
        if isinstance(issuances_series, pd.Series):
            for date_idx, val in issuances_series.dropna().items():
                year = date_idx.year if hasattr(date_idx, 'year') else int(str(date_idx)[:4])
                historical_issuances.append({
                    'year': int(year),
                    'value': float(val) if not pd.isna(val) else 0
                })
        all_metrics['historical_issuances'] = historical_issuances

        all_metrics['buyback_growth_rate'] = float(stock_buybacks_dic.get('buyback_average_growth', 0))

        # Historical shares outstanding from balance sheet
        historical_shares = []
        if balance_sheet is not None and not balance_sheet.empty:
            for name in ['Share Issued', 'Ordinary Shares Number', 'Common Stock Shares Outstanding']:
                if name in balance_sheet.index:
                    shares_series = balance_sheet.loc[name].dropna()
                    for date_idx, val in shares_series.items():
                        year = date_idx.year if hasattr(date_idx, 'year') else int(str(date_idx)[:4])
                        historical_shares.append({
                            'year': int(year),
                            'value': float(val) if not pd.isna(val) else 0
                        })
                    break
        all_metrics['historical_shares_outstanding'] = historical_shares
        all_metrics['net_income_average'] = float(net_income_avg) if not pd.isna(net_income_avg) else 0
        all_metrics['net_income_growth_rate'] = float(growth_rate) if income_known and pd.notna(growth_rate) else None

        # Earnings classification and projection quality
        earnings_cls = net_income_dic.get('earnings_classification', {})
        all_metrics['earnings_classification'] = earnings_cls.get('classification', 'Unknown')
        all_metrics['earnings_cv'] = earnings_cls.get('cv')
        all_metrics['earnings_has_negative_years'] = earnings_cls.get('has_negative_years', False)
        all_metrics['earnings_negative_year_count'] = earnings_cls.get('negative_year_count', 0)
        all_metrics['projection_r_squared'] = net_income_dic.get('r_squared')
        all_metrics['projection_method'] = net_income_dic.get('projection_method', 'flat') if income_known else None

        # ===== SCUTTLEBUTT / COMPETITIVE ADVANTAGE (when computed) =====
        if scuttlebutt is not None:
            all_metrics['scuttlebutt'] = scuttlebutt.to_dict()
            all_metrics['scuttlebutt_score'] = scuttlebutt.total_score
            all_metrics['scuttlebutt_grade'] = scuttlebutt.grade
            all_metrics['rd_intensity'] = rd_intensity_latest
            all_metrics['sga_ratio'] = sga_ratio_latest
            all_metrics['employee_count'] = scuttlebutt_info.get('employee_count')
            all_metrics['insider_held'] = scuttlebutt_info.get('insider_held')
            all_metrics['institutional_held'] = scuttlebutt_info.get('institutional_held')
            all_metrics['revenue_per_employee'] = (
                revenue / scuttlebutt_info['employee_count']
                if revenue is not None and scuttlebutt_info.get('employee_count') and scuttlebutt_info['employee_count'] > 0
                else None
            )

        # ===== VALUATION BASIS DATA =====
        all_metrics['valuation_basis'] = None if unmodeled else {
            'pad': pad_breakdown,
            'dcf': dcf_breakdown,
            'pad_dividend': pad_div_breakdown,
            'book_value': book_breakdown,
        }

        # ===== FINANCIAL STATEMENT SUMMARIES =====
        def series_to_yearly(series):
            """Convert pandas Series with datetime index to list of {year, value} dicts."""
            if not isinstance(series, pd.Series):
                return []
            result = []
            for date_idx, val in series.dropna().items():
                year = date_idx.year if hasattr(date_idx, 'year') else str(date_idx)[:4]
                result.append({'year': int(year), 'value': float(val) if not pd.isna(val) else 0})
            return result

        all_metrics['financial_statements'] = {
            'balance_sheet': {
                'total_assets': series_to_yearly(balance_sheet_dic.get('total_assets', pd.Series())),
                'total_liabilities': series_to_yearly(balance_sheet_dic.get('total_liabilities', pd.Series())),
                'stockholders_equity': series_to_yearly(balance_sheet_dic.get('stockholders_equity', pd.Series())),
                'total_debt': series_to_yearly(balance_sheet_dic.get('total_debt', pd.Series())),
                'latest_year': int(str(balance_sheet.columns[-1])[:4]),
                'cash_on_hand': balance_sheet_dic['cash_onhand'],
                'cash_and_investments': series_to_yearly(balance_sheet_dic['cash_and_investments']),
                # Paid in advance: Yahoo's figure, or else the most it could be. For the debt sign.
                'customers_money': [] if unmodeled else series_to_yearly(balance_sheet_dic['customers_money_by_year']),
                # QC 1.7: per-year cash. The historic enterprise-value band needs cash
                # as a SERIES — EV is a sum, and reusing today's cash for every past
                # year is silently wrong precisely when cash is moving (the capitulation
                # case). The scalar above is retained unchanged for existing consumers.
                'cash_and_equivalents': series_to_yearly(balance_sheet_dic.get('cash_df', pd.Series())),
                # Dilution/refinancing precursors. A maturity SCHEDULE is not
                # available anywhere in MOSEE, so the short-term share of debt is
                # the nearest honest proxy for refinancing pressure — a company can
                # be solvent on the balance sheet and insolvent on the calendar.
                'short_term_debt': series_to_yearly(balance_sheet_dic.get('short_term_debt', pd.Series())),
                'current_ratio': float(current_assets_latest / current_liabilities_latest) if (current_assets_latest is not None and current_liabilities_latest is not None and current_liabilities_latest > 0) else None,
            },
            'income_statement': {
                'latest_year': int(str(income_statement.columns[-1])[:4]),
                'revenue': series_to_yearly(income_dic.get('revenue', pd.Series())),
                'gross_profit': series_to_yearly(income_dic.get('gross_profit', pd.Series())),
                'ebit': series_to_yearly(income_dic.get('ebit', pd.Series())),
                'net_income': series_to_yearly(income_dic.get('net_income', pd.Series())),
                'gross_margin': series_to_yearly(income_dic.get('gross_margin', pd.Series())),
                'operating_margin': series_to_yearly(income_dic.get('operating_margin', pd.Series())),
                'net_margin': series_to_yearly(income_dic.get('net_margin', pd.Series())),
                # REPORTED EBITDA where a source supplied one (Yahoo Timeseries
                # carries annualEBITDA). Empty when absent — the consumer then
                # falls back to the EBIT + D&A proxy and says so.
                'ebitda': series_to_yearly(income_dic.get('ebitda', pd.Series())),
            },
            'cash_flow': {
                'latest_year': int(str(cash_flow.columns[-1])[:4]),
                'operating_cash_flow': series_to_yearly(cf_dic.get('operating_cash_flow', pd.Series())),
                'capex': series_to_yearly(cf_dic.get('capex', pd.Series())),
                'free_cash_flow': series_to_yearly(cf_dic.get('free_cash_flow', pd.Series())),
                'depreciation': series_to_yearly(cf_dic.get('depreciation', pd.Series())),
            },
            'owner_earnings': {
                'net_income': series_to_yearly(owners_earnings_dic.get('net_income', pd.Series())),
                'depreciation': series_to_yearly(owners_earnings_dic.get('depreciation', pd.Series())),
                'capex': series_to_yearly(owners_earnings_dic.get('capex', pd.Series())),
                'avg_capex': owners_earnings_dic['avg_capex'],
                'owners_earnings': series_to_yearly(owners_earnings_dic.get('owners_earnings', pd.Series())),
                'formula': 'Net Income + Depreciation - Average CapEx',
            },
        }

        # ===== INSURER INPUTS =====
        # Raw yearly rows, already in USD. A missing row or year stays missing: the
        # method treats an unknown payout differently from none paid.
        if is_covered(ticker_info.get('industry')):
            frames = {'balance_sheet': balance_sheet, 'income_statement': income_statement, 'cash_flow': cash_flow}
            all_metrics['insurer_inputs'] = {
                name: series_to_yearly(next(
                    (frames[sheet].loc[row] for row in names if row in frames[sheet].index), None))
                for name, (sheet, names) in INPUT_ROWS.items()
            }
            all_metrics['insurer_as_of_year'] = int(str(end_date)[:4])

        # ===== CURRENCY CONTRACT (QC 1.7) =====
        # The engine holds two currency spaces: statements/market cap are converted
        # to USD, while price_history_monthly stays in TRADING currency (minor units
        # already normalised, never FX-converted). Any metric that mixes them without
        # care is the Market-MoS currency bug again. Expose the three facts a consumer
        # needs to stay honest — these exist today only inside the raw_data snapshot,
        # which never reaches scoring. Exposed, never recomputed or re-fetched.
        all_metrics['stock_currency'] = stock_currency
        all_metrics['reporting_currency'] = reporting_currency
        all_metrics['reporting_to_usd_rate'] = float(reporting_to_usd_rate) if not pd.isna(reporting_to_usd_rate) else 1.0

        # ===== PRICE HISTORY FOR SNAPSHOT =====
        # 52-week high/low in USD, the unit of the current price they are shown
        # beside. Taken from our own prices: Yahoo's fields are in the quoted unit
        # (pence, fils), and batch runs never fetched them at all.
        last_year = stock_data.loc[stock_data.index[-1] - pd.DateOffset(years=1):]
        year_high, year_low = last_year['High'].max(), last_year['Low'].min()
        all_metrics['fifty_two_week_high'] = (
            float(year_high * trading_to_usd_rate) if pd.notna(year_high) else None)
        all_metrics['fifty_two_week_low'] = (
            float(year_low * trading_to_usd_rate) if pd.notna(year_low) else None)

        # Monthly closing prices over the FULL fetched window (PRICE_LOOKBACK_YEARS,
        # MOSEE/constants.py — ~15y, not the 5y this comment used to claim). Two
        # consumers with different needs: the capitulation screen wants the whole
        # window so it can see a pre-2020 high, while the stock-page sparkline slices
        # the recent tail at the display site. One series, sliced where it is shown.
        # NOTE: these closes are in TRADING currency (minor units normalised, never
        # FX-converted) — see the currency contract above.
        if stock_data is not None and not stock_data.empty:
            close_col = stock_data['Close']
            # Flatten MultiIndex columns if present (yfinance sometimes returns ticker-indexed columns)
            if hasattr(close_col, 'columns'):
                close_col = close_col.iloc[:, 0]
            monthly = close_col.resample('ME').last().dropna()
            price_history = []
            for date_idx, val in monthly.items():
                price_val = float(val.item()) if hasattr(val, 'item') else float(val)
                if not pd.isna(price_val):
                    price_history.append({
                        'date': date_idx.strftime('%Y-%m'),
                        'price': price_val
                    })
            all_metrics['price_history_monthly'] = price_history
        else:
            all_metrics['price_history_monthly'] = []

        current_ebitda = latest_value(income_dic['ebitda'])
        current_cash_flow = cash_flow.columns[-1].year == income_statement.columns[-1].year
        if current_ebitda is None and current_cash_flow and ebit is not None and cf_dic['depreciation_latest'] is not None:
            current_ebitda = ebit + cf_dic['depreciation_latest']
        debt = total_debt_latest if same_year else None
        interest_inputs = None
        if interest_expense is None and debt is not None and debt > 0:
            year = income_statement.columns[-1].year
            debt_history = balance_sheet_dic['total_debt']
            interest_inputs = dict(
                interest_cover_inputs(income_statement),
                prior_debt=latest_value(debt_history[debt_history.index.year == year - 1]),
                income_year=year, balance_year=balance_sheet.columns[-1].year,
                original_reporting_currency=fundamentals.get('original_reporting_currency'),
                is_unmodeled_financial=unmodeled)
        all_metrics['survival_checks'] = survival_checks(
            interest_coverage=interest_coverage, total_debt=debt, interest_inputs=interest_inputs,
            is_unmodeled_financial=unmodeled,
            net_debt=debt - liquid_assets if debt is not None and liquid_assets is not None else None,
            current_ebitda=current_ebitda, normal_ebitda=earnings_audit.get('normal_ebitda'),
            fcf_latest=cf_dic['fcf_latest'] if current_cash_flow else None,
            cash_latest=balance_sheet_dic['cash_onhand'] if same_year else None,
            liquid_assets=liquid_assets, prepaid=prepaid, prepaid_ceiling=prepaid_ceiling)

        # Return screens apply the caps even when price alone already prevented BUY.
        all_metrics['return_screen'] = {
            'short_history': all_metrics['observed_income_years'] < MIN_YEARS_FOR_NORMALISATION,
            'research_capped': (normal_method == 'normalisation refused' or bool(earnings_audit.get('guard'))
                                or profit_from_eps),
            'survival_capped': all_metrics['survival_checks']['overall'] != 'pass',
        }

        # Generate intelligence report
        intel_report = generate_mosee_intelligence(
            ticker=ticker,
            current_price=current_price,
            metrics=all_metrics
        )

        # Store individual valuation range details for frontend transparency
        all_metrics['valuation_range_details'] = intel_report.valuation.to_dict() if intel_report.valuation else None

        # Transparency data: verdict rationale, quality breakdown, recommendation, confidence
        all_metrics['verdict_rationale'] = intel_report.verdict_rationale
        valuation = intel_report.valuation
        all_metrics['book_excluded'] = bool(valuation and valuation.book_excluded)
        if valuation:
            all_metrics['book_retention_reason'] = valuation.book_retention_reason
        # Phase 2: quality_breakdown remains the COMPOSITE (attractiveness blend),
        # retained for display/ranking; business_quality_breakdown is the NEW
        # price-free business-quality signal. Legacy rows lack the latter key —
        # that absence is the web legacy-label discriminator (2.4).
        all_metrics['quality_breakdown'] = intel_report.quality_breakdown
        all_metrics['composite_score'] = intel_report.composite_score
        all_metrics['business_quality_breakdown'] = intel_report.business_quality_breakdown
        all_metrics['recommendation_text'] = intel_report.recommendation
        all_metrics['confidence_breakdown'] = confidence.to_dict()

        # ===== WHAT DOES THE DIVIDEND PAY, AND CAN IT LAST? =====
        # The rating is already final, so this cannot change it. It does feed the expected return below.
        try:
            # Yahoo's newest price row can be blank, which leaves the market value blank too.
            value = stock_cap if stock_cap > 0 else shares_outstanding * current_price
            all_metrics['dividends'] = check_dividends(
                stock_data.attrs.get('dividends'), stock_data['Close'], all_metrics, value,
                datetime.strptime(end_date, '%Y-%m-%d').date())
        except Exception as e:
            print(f"    Dividend check failed for {ticker}: {e}")
            all_metrics['dividends'] = None

        # Implied annualised return (composite_base convergence over 5yr + clamped
        # dividend yield). None when guardrails fail — never a fabricated number.
        implied_annual_return = compute_implied_annual_return(intel_report, all_metrics)
        all_metrics['implied_annual_return'] = implied_annual_return
        all_metrics['return_dividend_yield'] = return_dividend_yield(all_metrics)  # the part of it from dividends

        # ===== IS THE BUSINESS WEAKER THAN ITS OWN PAST? =====
        # A warning for the stock page. The rating is already final here, so this cannot change it.
        try:
            all_metrics['deterioration'] = check_deterioration(all_metrics)
        except Exception as e:  # a warning must not cost the stock its rating
            print(f"    Weaker-than-its-past check failed for {ticker}: {e}")
            all_metrics['deterioration'] = None

        # ===== WHAT IT DOES, AND WHAT IT HAS REPORTED SINCE THOSE ACCOUNTS =====
        # For the stock page and FAF. The rating is already final here, so this cannot change it.
        try:
            all_metrics['business_summary'] = business_summary(scuttlebutt_info.get('business_summary'))
            all_metrics['newest_results'] = newest_results(
                scuttlebutt_info.get('newest'), accounts_end, reporting_currency, reporting_to_usd_rate,
                datetime.strptime(end_date, '%Y-%m-%d').date())
        except Exception as e:
            print(f"    Newest results not read for {ticker}: {e}")
            all_metrics['newest_results'] = None

        # ===== QUALITY CAPITULATION (price–fundamentals divergence screen) =====
        # Computed AFTER the intelligence report, deliberately: the verdict, the
        # valuation range and every score above are already final by this point, so
        # QC cannot influence them — verdict-neutrality holds by construction rather
        # than by discipline. QC is a screen; it produces candidates, not decisions.
        # It also depends on business_quality_breakdown, which the report supplies.
        try:
            from MOSEE.scoring.quality_capitulation import calculate_quality_capitulation
            from MOSEE.qc_assessment import assessment_from_row

            # The narrative assessment — the reserved 10 points — lives on its own
            # table so it survives re-analysis: a judgement written last month must
            # not be erased by this week's run. Absent (the normal case) the score
            # stays out of 90 and qc_total stays None.
            qc_assessment = None
            if db_client is not None:
                try:
                    qc_assessment = assessment_from_row(db_client.get_qc_assessment(ticker))
                except Exception:
                    qc_assessment = None

            qc = calculate_quality_capitulation(all_metrics, assessment=qc_assessment)
            all_metrics['quality_capitulation'] = qc.to_dict()
            all_metrics['qc_mechanical'] = qc.qc_mechanical
            all_metrics['qc_low'] = qc.qc_low
            all_metrics['qc_total'] = qc.qc_total
            all_metrics['qc_status'] = qc.qc_status
            all_metrics['qc_band'] = qc.qc_band
            all_metrics['qc_drawdown'] = qc.capitulation.get('drawdown_from_high')
            all_metrics['qc_normalized_ebit'] = qc.normalisation.get('normalized_ebit')
            all_metrics['qc_net_debt_ebitda'] = qc.normalisation.get('net_debt_to_ebitda')
            all_metrics['qc_statement_years'] = qc.normalisation.get('years_used')
            all_metrics['qc_narrative_assessed'] = bool(qc.narrative.get('applied'))
        except Exception as e:
            # A screen must never take down an analysis. Absent QC reads as
            # not-assessed, which is honest; a crashed run is not.
            print(f"    Quality Capitulation skipped: {e}")
            all_metrics['quality_capitulation'] = None
            all_metrics['qc_status'] = 'not_assessed'

        # Per-share valuations for the result dict (the contract profile.py's
        # `Valuations` expects — consistent with the intelligence report). Totals
        # are retained under *_Total. NOTE: save_analysis_result() does NOT read
        # these value keys, so this is display/profile-only — weekly DB rows are
        # unaffected either way.
        pad_per_share = per_share(pad_value)
        dcf_per_share = per_share(dcf_value)
        pad_dividend_per_share = None if unmodeled else (
            pad_dividend_valuation / shares_outstanding if shares_outstanding > 0 else 0)

        # Cap size: prefer supplied metadata, otherwise derive from USD market cap.
        # Without this fallback an on-demand re-analyse (whose ticker_info carries
        # no 'cap' key) would upsert cap_size=NULL and drop the ticker from
        # cap-size filters.
        cap_size = ticker_info.get('cap') or _derive_cap_size(stock_cap)

        return {
            'implied_annual_return': implied_annual_return,
            'Ticker Symbol': ticker,
            'company_name': ticker_info.get('name') or ticker,
            'industry': ticker_info.get('industry'),
            'country': ticker_info.get('country'),
            'cap_size': cap_size,
            'Market MoS': market_mos,
            'PAD MoS': pad_mos,
            'Pad Dividend MoS': pad_dividend_mos,
            'DCF MoS': dcf_mos,
            'Book MoS': book_mos,
            'Average Market Price': None if unmodeled else market_average_value,
            'Current Price': current_price,
            # Per-share valuations (profile.py contract)
            'PAD Value': pad_per_share,
            'PAD Dividend Value': pad_dividend_per_share,
            'DCF Value': dcf_per_share,
            'Book Value': None if unmodeled else book_value_per_share,
            # Totals retained for reference
            'PAD Value Total': pad_value,
            'DCF Value Total': dcf_value,
            'Book Value Total': None if unmodeled else book_valuation,
            'Market Cap': stock_cap,
            'Shares Outstanding': shares_outstanding,
            'Earnings per Dollar Equity': earnings_equity,
            'Market MOSEE': market_MOSEE,
            'PAD MOSEE': pad_MOSEE,
            'Pad Dividend MOSEE': pad_dividend_MOSEE,
            'DCF MOSEE': dcf_MOSEE,
            'Book MOSEE': book_MOSEE,
            'confidence': confidence.to_dict(),
            'intelligence_report': intel_report.to_dict(),
            'all_metrics': all_metrics,
            'raw_data': raw_data,
        }

    except (SplitPending, SourceUnavailable) as e:
        print(f"✗ {e}", end=" ")
        raise
    except Exception as e:
        import traceback
        print(f"    Error analyzing {ticker}: {e}")
        traceback.print_exc()
        return None
