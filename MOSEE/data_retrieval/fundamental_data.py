import yfinance as yf
import pandas as pd
import numpy as np
from sklearn.linear_model import LinearRegression
from typing import Dict, Any, Optional, Tuple

# Import rate limiter utilities
from MOSEE.data_retrieval.rate_limiter import (
    get_financial_statements,
    get_ticker_info,
    get_ticker_object,
    with_rate_limit,
)
from MOSEE.data_retrieval.sec_edgar import (
    get_extended_financials as edgar_get_extended_financials,
    merge_with_yfinance,
)
from MOSEE.data_retrieval.fmp_client import (
    get_extended_financials as fmp_get_extended_financials,
)
from MOSEE.data_retrieval.yahoo_timeseries import (
    get_extended_financials as yahoo_ts_get_extended_financials,
)
from MOSEE.data_retrieval.market_data import (
    get_reporting_currency,
    normalize_currency_code,
)


# =============================================================================
# EARNINGS CLASSIFICATION — Cyclicality Detection
# =============================================================================

class EarningsClassification:
    """Earnings pattern classifications."""
    STEADY = "Steady Compounder"        # CV < 0.3, consistent growth
    CYCLICAL = "Cyclical"               # CV 0.3-0.8, earnings swing with cycles
    TURNAROUND = "Turnaround"           # Recent losses but recovering
    DISTRESSED = "Distressed"           # CV > 0.8 or persistent negative earnings
    INSUFFICIENT_DATA = "Insufficient Data"


def classify_earnings_pattern(
    net_income_series: pd.Series,
    min_years: int = 3
) -> Dict[str, Any]:
    """
    Classify a company's earnings pattern using coefficient of variation (CV).

    This determines whether a company is a steady compounder, cyclical,
    turnaround, or distressed — which changes how we project future earnings.

    Args:
        net_income_series: Historical net income values (pandas Series)
        min_years: Minimum data points required for classification

    Returns:
        Dictionary with:
        - classification: EarningsClassification string
        - cv: Coefficient of variation
        - has_negative_years: Whether any year had negative earnings
        - negative_year_count: Number of negative years
        - latest_positive: Whether the most recent year was positive
        - normalized_earnings: Average earnings (used for cyclicals)
    """
    if not isinstance(net_income_series, pd.Series):
        return {
            'classification': EarningsClassification.INSUFFICIENT_DATA,
            'cv': None,
            'has_negative_years': False,
            'negative_year_count': 0,
            'latest_positive': False,
            'normalized_earnings': 0,
            'latest_is_outlier': False,
            'latest_ratio': None,
        }

    clean = net_income_series.dropna()
    if len(clean) < min_years:
        return {
            'classification': EarningsClassification.INSUFFICIENT_DATA,
            'cv': None,
            'has_negative_years': False,
            'negative_year_count': 0,
            'latest_positive': len(clean) > 0 and float(clean.iloc[-1]) > 0,
            'normalized_earnings': float(clean.median()) if len(clean) > 0 else 0,
            'latest_is_outlier': False,
            'latest_ratio': None,
        }

    values = clean.values.astype(float)
    n = len(values)
    # Exponential decay weights: newest year = 1.0, oldest = 0.8^(n-1)
    decay = 0.8
    weights = np.array([decay ** (n - 1 - i) for i in range(n)])

    mean_val = float(np.average(values, weights=weights))
    std_val = np.std(values)
    negative_years = int(np.sum(values < 0))
    latest_positive = float(values[-1]) > 0

    # Coefficient of variation (use absolute mean to handle mixed-sign earnings)
    cv = float(std_val / abs(mean_val)) if mean_val != 0 else float('inf')

    # Normalized earnings: weighted average of recent years (mid-cycle proxy).
    # With 20 years of data, a simple median lands on ~2016 values which
    # badly underweights current earning power for growing companies.
    # The weighted average uses the same decay as regression (0.8).
    normalized_earnings = float(np.average(values, weights=weights))

    # Classification logic
    if negative_years > len(values) / 2:
        # More than half the years are negative
        classification = EarningsClassification.DISTRESSED
    elif negative_years > 0 and latest_positive and cv > 0.5:
        # Had losses but now profitable with high volatility — turnaround
        classification = EarningsClassification.TURNAROUND
    elif negative_years > 0 and negative_years <= len(values) / 2:
        # Has some bad years but majority profitable — cyclical
        # (e.g., PAH3.DE: 3 good years, 1 bad year = cyclical, not distressed)
        classification = EarningsClassification.CYCLICAL
    elif cv > 0.8:
        classification = EarningsClassification.DISTRESSED
    elif cv > 0.3:
        classification = EarningsClassification.CYCLICAL
    else:
        classification = EarningsClassification.STEADY

    # Outlier detection: check if latest year is anomalous vs prior years.
    # A single exceptional year (up or down) should not be extrapolated forward.
    # Uses simple ratio vs prior-years median — robust at n=3-4. (Munger: "keep it simple.")
    # Always compute the ratio — it's useful for any classification.
    latest_is_outlier = False
    latest_ratio = None
    if len(values) >= 3:
        # Use weighted average of prior years (not simple median) for outlier
        # detection, so recent years anchor the comparison appropriately.
        prior_weights = weights[:-1]
        prior_median = float(np.average(values[:-1], weights=prior_weights))
        if prior_median > 0:
            latest_ratio = float(values[-1] / prior_median)
            if latest_ratio > 1.8 or latest_ratio < 0.55:
                latest_is_outlier = True
                # Promote STEADY to CYCLICAL when outlier detected
                if classification == EarningsClassification.STEADY:
                    classification = EarningsClassification.CYCLICAL

    return {
        'classification': classification,
        'cv': round(cv, 3),
        'has_negative_years': negative_years > 0,
        'negative_year_count': negative_years,
        'latest_positive': latest_positive,
        'normalized_earnings': normalized_earnings,
        'latest_is_outlier': latest_is_outlier,
        'latest_ratio': round(latest_ratio, 2) if latest_ratio is not None else None,
    }


def dataframe_to_json(df: pd.DataFrame) -> dict:
    """
    Convert a yfinance financial statement DataFrame to a JSON-serializable dict.

    Preserves all line items and fiscal year columns.
    yfinance DataFrames have line items as the index and dates as columns.

    Returns:
        {
            "line_items": {
                "Total Revenue": {"2024": 123000000, "2023": 115000000, ...},
                ...
            },
            "years": ["2021", "2022", "2023", "2024"]
        }
    """
    if df is None or df.empty:
        return {"line_items": {}, "years": []}

    # Convert column dates to year strings, sorted chronologically
    years = []
    for col in df.columns:
        if hasattr(col, 'year'):
            years.append(str(col.year))
        else:
            years.append(str(col))

    line_items = {}
    for row_name in df.index:
        row_data = {}
        for col, year in zip(df.columns, years):
            val = df.loc[row_name, col]
            if pd.isna(val):
                row_data[year] = None
            elif isinstance(val, (np.integer, np.int64)):
                row_data[year] = int(val)
            elif isinstance(val, (np.floating, np.float64)):
                row_data[year] = float(val) if not (np.isnan(val) or np.isinf(val)) else None
            else:
                row_data[year] = val
        line_items[str(row_name)] = row_data

    return {"line_items": line_items, "years": sorted(set(years))}


def json_to_dataframe(history_json: dict) -> pd.DataFrame:
    """
    Inverse of dataframe_to_json(). Reconstruct a pandas DataFrame from
    warehouse JSON format.

    Returns DataFrame with line items as index and Timestamp columns
    (matching yfinance format).
    """
    if not history_json or not history_json.get('line_items'):
        return pd.DataFrame()

    line_items = history_json['line_items']
    years = sorted(history_json.get('years', []))

    if not years:
        return pd.DataFrame()

    # Build DataFrame: index=field_names, columns=Timestamps
    datetime_cols = [pd.Timestamp(f"{y}-12-31") for y in years]
    rows = {}
    for field_name, year_values in line_items.items():
        row = []
        for y in years:
            val = year_values.get(y)
            row.append(float(val) if val is not None else np.nan)
        rows[field_name] = row

    df = pd.DataFrame.from_dict(rows, orient="index", columns=datetime_cols)
    return df


def fundamental_downloads(ticker_temp, use_extended_history=True, db_client=None):
    """
    This function will download fundamental data using yfinance and extends
    it with historical data from the local warehouse and external APIs.

    Data source priority:
    1. Local warehouse (mosee_financial_history) — own accumulated data
    2. yfinance (always fetched for latest year)
    3. Yahoo Timeseries API (bypasses yfinance 4yr limit)
    4. SEC EDGAR (US companies, free, no key)
    5. FMP (global, free tier, needs API key)

    Args:
    - ticker_temp: the ticker of the security we are investigating
    - use_extended_history: if True, fetch additional history beyond yfinance
    - db_client: MOSEEDatabaseClient instance for warehouse access (optional)

    Returns:
    - fundamentals dictionary: of all fundamental data
    """

    fundamentals = {}

    # ---- STEP 0: Check local warehouse first ----
    warehouse_years = 0
    if db_client is not None:
        try:
            stmt_map = {
                'income_statement': 'income_sheet_statements',
                'balance_sheet': 'balance_sheet_statements',
                'cash_flow': 'cash_flow_statements',
            }
            warehouse_dfs = {}
            for stmt_type, fund_key in stmt_map.items():
                history = db_client.get_financial_history(ticker_temp, stmt_type)
                if history and history.get('years'):
                    warehouse_dfs[fund_key] = json_to_dataframe(history)
                    warehouse_years = max(warehouse_years, len(history['years']))

            if warehouse_years > 0:
                print(f"  [Warehouse] {ticker_temp}: {warehouse_years} years in local history")
        except Exception as e:
            print(f"  [Warehouse] Error reading history for {ticker_temp}: {e}")
            warehouse_dfs = {}

    # ---- STEP 1: Always fetch fresh from yfinance (latest year) ----
    # Use rate-limited function to get all financial statements from yfinance
    statements = get_financial_statements(ticker_temp)

    balance_sheet_statements = statements.get('balance_sheet', pd.DataFrame())
    cash_flow_statements = statements.get('cashflow', pd.DataFrame())
    income_sheet_statements = statements.get('financials', pd.DataFrame())

    # Sort columns chronologically (oldest to newest)
    if not balance_sheet_statements.empty:
        balance_sheet_statements = balance_sheet_statements.sort_index(axis=1)
    if not cash_flow_statements.empty:
        cash_flow_statements = cash_flow_statements.sort_index(axis=1)
    if not income_sheet_statements.empty:
        income_sheet_statements = income_sheet_statements.sort_index(axis=1)

    yf_years = max(
        len(balance_sheet_statements.columns) if not balance_sheet_statements.empty else 0,
        len(cash_flow_statements.columns) if not cash_flow_statements.empty else 0,
        len(income_sheet_statements.columns) if not income_sheet_statements.empty else 0,
    )

    # ---- STEP 2: Merge warehouse history with fresh yfinance data ----
    # Warehouse provides older years; yfinance provides latest (freshest).
    if warehouse_years and db_client is not None:
        warehouse_ext = {
            'financials': warehouse_dfs.get('income_sheet_statements', pd.DataFrame()),
            'balance_sheet': warehouse_dfs.get('balance_sheet_statements', pd.DataFrame()),
            'cashflow': warehouse_dfs.get('cash_flow_statements', pd.DataFrame()),
        }
        yf_data = {
            'financials': income_sheet_statements,
            'balance_sheet': balance_sheet_statements,
            'cashflow': cash_flow_statements,
        }
        merged = merge_with_yfinance(yf_data, warehouse_ext)
        income_sheet_statements = merged.get('financials', income_sheet_statements)
        balance_sheet_statements = merged.get('balance_sheet', balance_sheet_statements)
        cash_flow_statements = merged.get('cashflow', cash_flow_statements)

        merged_count = max(
            len(income_sheet_statements.columns) if not income_sheet_statements.empty else 0,
            len(balance_sheet_statements.columns) if not balance_sheet_statements.empty else 0,
            len(cash_flow_statements.columns) if not cash_flow_statements.empty else 0,
        )
        print(f"  [Warehouse] {ticker_temp}: {yf_years} yfinance + {warehouse_years} warehouse = {merged_count} years")

    # ---- STEP 3: Depth-driven source chain ----
    # Goal: reach IDEAL_DEPTH years of history. Earlier code stopped at the
    # first source that added ANY data (one extra Yahoo Timeseries year set
    # extended_source and skipped EDGAR's 15-20 free US years). We instead keep
    # trying remaining sources as long as depth is still below target —
    # REGARDLESS of whether an earlier source contributed. Each source
    # back-fills older years via merge_with_yfinance (yfinance preferred on
    # overlap — that semantic is unchanged).
    #
    # Source order (cheapest/broadest first):
    #   1) Yahoo Timeseries (all stocks — bypasses yfinance 4yr cap)
    #   2) SEC EDGAR (US only, free, no key, ~20yr, most fields)
    #   3) FMP (global, free tier needs API key)
    IDEAL_DEPTH = 10
    contributing_sources = []  # ordered list of sources that actually added years

    def _depth() -> int:
        return max(
            len(income_sheet_statements.columns) if not income_sheet_statements.empty else 0,
            len(balance_sheet_statements.columns) if not balance_sheet_statements.empty else 0,
            len(cash_flow_statements.columns) if not cash_flow_statements.empty else 0,
        )

    def _try_merge(ext_data, source_name) -> bool:
        """Accept same-depth fills too. The next source still depends on depth."""
        nonlocal income_sheet_statements, balance_sheet_statements, cash_flow_statements
        if ext_data is None:
            return False
        before = _depth()
        yf_data = {
            'financials': income_sheet_statements,
            'balance_sheet': balance_sheet_statements,
            'cashflow': cash_flow_statements,
        }
        merged = merge_with_yfinance(yf_data, ext_data)
        merged_income = merged.get('financials', income_sheet_statements)
        merged_balance = merged.get('balance_sheet', balance_sheet_statements)
        merged_cashflow = merged.get('cashflow', cash_flow_statements)
        after = max(
            len(merged_income.columns) if merged_income is not None and not merged_income.empty else 0,
            len(merged_balance.columns) if merged_balance is not None and not merged_balance.empty else 0,
            len(merged_cashflow.columns) if merged_cashflow is not None and not merged_cashflow.empty else 0,
        )
        changed = after > before or any(not merged[k].equals(v) for k, v in yf_data.items())
        if changed:
            income_sheet_statements = merged_income
            balance_sheet_statements = merged_balance
            cash_flow_statements = merged_cashflow
            contributing_sources.append(source_name)
        return changed

    def _fmp_currency_ok(ext_data) -> bool:
        """Gate the FMP merge on a verified currency match.

        FMP can report international tickers in a different currency than the
        ticker's own reporting currency. Stitching mismatched-currency years
        onto the base series distorts growth math, so we only merge when FMP's
        reported currency matches (after minor-unit normalisation). If FMP
        returns no currency metadata at all, we refuse to stitch unverifiable
        units. Both refusals log a single explanatory line.
        """
        if ext_data is None:
            return False
        fmp_currency = ext_data.get("reported_currency") if isinstance(ext_data, dict) else None
        base_currency = get_reporting_currency(ticker_temp)
        if not fmp_currency:
            print(f"  [History] {ticker_temp}: FMP skipped (currency mismatch {base_currency} vs unknown)")
            return False
        if normalize_currency_code(fmp_currency) != normalize_currency_code(base_currency):
            print(f"  [History] {ticker_temp}: FMP skipped (currency mismatch {base_currency} vs {fmp_currency})")
            return False
        return True

    if use_extended_history and _depth() < IDEAL_DEPTH:
        # Each source is gated only on remaining depth need, not on whether a
        # prior source succeeded. (ticker -> CIK resolution inside EDGAR
        # correctly returns None for non-US tickers, so .L/.T fall through.)
        source_fetchers = [
            ("Yahoo Timeseries", yahoo_ts_get_extended_financials),
            ("SEC EDGAR", edgar_get_extended_financials),
            ("FMP", fmp_get_extended_financials),
        ]
        for source_name, fetcher in source_fetchers:
            if _depth() >= IDEAL_DEPTH:
                break
            try:
                ext_data = fetcher(ticker_temp)
                # FMP can stitch non-US years in a foreign currency; only merge
                # when its reported currency is verified to match the base series.
                if source_name == "FMP" and not _fmp_currency_ok(ext_data):
                    continue
                _try_merge(ext_data, source_name)
            except Exception as e:
                print(f"  [Extended History] {source_name} failed for {ticker_temp}: {e}")

    # ---- Honest per-ticker depth logging (one line, always) ----
    final_depth = _depth()
    if contributing_sources:
        source_label = "+".join(contributing_sources)
        print(f"  [History] {ticker_temp}: {final_depth} years (sources: yfinance+{source_label})")
    elif final_depth > 0:
        base_label = "warehouse+yfinance" if warehouse_years > yf_years else "yfinance"
        print(f"  [History] {ticker_temp}: {final_depth} years (sources: {base_label})")
    else:
        print(f"  [History] {ticker_temp}: 0 years (sources: none)")

    fundamentals['balance_sheet_statements'] = balance_sheet_statements
    fundamentals['cash_flow_statements'] = cash_flow_statements
    fundamentals['income_sheet_statements'] = income_sheet_statements

    return fundamentals


def _get_row_safe(df, possible_names, default=0):
    """
    Helper function to get a row from a DataFrame trying multiple possible names.
    yfinance uses different field names than FMP, so we need to try alternatives.

    Args:
    - df: DataFrame to search
    - possible_names: list of possible row names to try
    - default: default value if none found. Pass ``default=None`` for CRITICAL
      rows (equity, assets, liabilities, debt, revenue, net income, EBIT): an
      absent critical row returns ``None`` (unknown) instead of a fabricated
      zero Series, so downstream consumers can propagate "unknown" rather than
      let a missing metric masquerade as a real 0 (registry: NaN/absent-as-
      unknown, never as "fine"). Non-critical rows (inventory, R&D, SGA) keep a
      benign zero-Series default.

    Returns:
    - Series when the row is found (or a zero-Series for a non-None default);
      None when the row is absent and ``default is None``.
    """
    row = None
    for name in possible_names:
        if name in df.index:
            candidate = df.loc[name]
            row = candidate if row is None else row.fillna(candidate)
    if row is not None:
        return row
    # Log when falling back to default - helps diagnose missing data
    primary_name = possible_names[0] if possible_names else 'unknown'
    if default is None:
        # Critical row absent — propagate None (unknown), never a fabricated 0.
        print(f"    Warning: '{primary_name}' not found in financial data (tried {len(possible_names)} variants), propagating None (critical row unknown)")
        return None
    print(f"    Warning: '{primary_name}' not found in financial data (tried {len(possible_names)} variants), using default={default}")
    return pd.Series(default, index=df.columns)


def balance_sheet_data_dic(balance_sheet_statements):
    """
    This function will extract certain assets and liabilities of interest from the balance sheet statement

    Args:
    - balance_sheet_statements dataframe: takes in the balance statement from yfinance

    Returns:
    - balance_sheet dictionary: which contains key data from balance sheet,
    """
    balance_sheet = {}

    # Missing-critical-row honesty (Phase 1.1): CRITICAL rows are fetched with
    # default=None so a genuinely-absent row is recorded here rather than
    # fabricated as a zero Series. missing_critical_rows feeds the confidence
    # deduction (1.2) and lets the metric-driving latest scalars propagate None
    # (roe/D-E/current-ratio become "unknown", not a fabricated good/bad value).
    missing_critical_rows = []

    def _crit(names, label):
        row = _get_row_safe(balance_sheet_statements, names, default=None)
        if row is None:
            missing_critical_rows.append(label)
        return row

    # yfinance field names (may vary, so we try alternatives)
    cash_df = _get_row_safe(balance_sheet_statements, [
        'Cash And Cash Equivalents',
        'Cash And Cash Equivalents And Short Term Investments',
        'Cash Cash Equivalents And Short Term Investments',
        'Cash'
    ])
    cash_onhand = cash_df.iloc[-1] if len(cash_df) > 0 else 0

    # CRITICAL rows — None when absent (recorded above). current_assets /
    # current_liabilities / total_debt / stockholders_equity stay None so the
    # metric scalars extracted in analysis_runner propagate "unknown".
    current_assets = _crit(['Current Assets', 'Total Current Assets'], 'current_assets')
    current_liabilities = _crit(['Current Liabilities', 'Total Current Liabilities'], 'current_liabilities')

    intangible_assets = _get_row_safe(balance_sheet_statements, [
        'Goodwill And Other Intangible Assets',
        'Intangible Assets',
        'Other Intangible Assets',
        'Goodwill'
    ])

    # CRITICAL. total_assets / total_liabilities feed book_value (a valuation
    # leg) which does an unconditional Series subtraction, so store a zero-Series
    # for those two when absent (book value degrades to 0 → drops from the
    # composite as invalid — the honest, never-inflating direction) while still
    # recording the missing row for the confidence deduction.
    total_assets = _crit(['Total Assets'], 'total_assets')
    total_liabilities = _crit([
        'Total Liabilities Net Minority Interest',
        'Total Liabilities',
        'Total Liabilities And Stockholders Equity'
    ], 'total_liabilities')
    _zero_index = balance_sheet_statements.columns
    total_assets_series = total_assets if total_assets is not None else pd.Series(0, index=_zero_index)
    total_liabilities_series = total_liabilities if total_liabilities is not None else pd.Series(0, index=_zero_index)

    tangible_assets = total_assets_series - intangible_assets
    net_assets = total_assets_series - total_liabilities_series

    # Additional fields for investment book metrics (Graham, Buffett, Lynch, Greenblatt)

    # Debt metrics (Graham, Buffett)
    total_debt = _crit([
        'Total Debt',
        'Long Term Debt And Capital Lease Obligation',
        'Long Term Debt'
    ], 'total_debt')

    long_term_debt = _get_row_safe(balance_sheet_statements, [
        'Long Term Debt',
        'Long Term Debt And Capital Lease Obligation'
    ])

    short_term_debt = _get_row_safe(balance_sheet_statements, [
        'Current Debt',
        'Current Debt And Capital Lease Obligation',
        'Short Term Debt'
    ])

    # Stockholders equity (Graham, Buffett - for ROE) — CRITICAL
    stockholders_equity = _crit([
        'Stockholders Equity',
        'Total Stockholders Equity',
        'Common Stock Equity',
        'Total Equity Gross Minority Interest'
    ], 'stockholders_equity')

    # Inventory (Lynch)
    inventory = _get_row_safe(balance_sheet_statements, [
        'Inventory',
        'Total Inventory'
    ])
    
    # Accounts receivable
    accounts_receivable = _get_row_safe(balance_sheet_statements, [
        'Accounts Receivable',
        'Receivables',
        'Net Receivables'
    ])
    
    # Property, plant & equipment (Greenblatt - for Return on Capital)
    net_ppe = _get_row_safe(balance_sheet_statements, [
        'Net PPE',
        'Net Property Plant And Equipment',
        'Property Plant Equipment Net'
    ])
    
    # Working capital components — None when either critical input is absent.
    net_working_capital = (
        current_assets - current_liabilities
        if current_assets is not None and current_liabilities is not None
        else None
    )

    balance_sheet['cash_df'] = cash_df
    balance_sheet['cash_onhand'] = cash_onhand
    # current_assets / current_liabilities / total_debt / stockholders_equity
    # are stored as None when absent so the metric scalars propagate "unknown".
    balance_sheet['current_assets'] = current_assets
    balance_sheet['current_liabilities'] = current_liabilities
    balance_sheet['intangible_assets'] = intangible_assets
    # total_assets / total_liabilities stored as zero-coalesced Series so the
    # book_value leg (unconditional Series subtraction) stays crash-safe.
    balance_sheet['total_assets'] = total_assets_series
    balance_sheet['total_liabilities'] = total_liabilities_series
    balance_sheet['tangible_assets'] = tangible_assets
    balance_sheet['net_assets'] = net_assets

    # New fields for investment book metrics
    balance_sheet['total_debt'] = total_debt
    balance_sheet['long_term_debt'] = long_term_debt
    balance_sheet['short_term_debt'] = short_term_debt
    balance_sheet['stockholders_equity'] = stockholders_equity
    balance_sheet['inventory'] = inventory
    balance_sheet['accounts_receivable'] = accounts_receivable
    balance_sheet['net_ppe'] = net_ppe
    balance_sheet['net_working_capital'] = net_working_capital
    balance_sheet['missing_critical_rows'] = missing_critical_rows

    return balance_sheet


def income_statement_data_dic(income_statement):
    """
    Extract key metrics from the income statement for investment book criteria.
    
    Used by:
    - Graham: P/E ratio, earnings stability
    - Greenblatt: EBIT for earnings yield and return on capital
    - Fisher: Revenue growth, profit margins
    - Buffett: Interest coverage
    
    Args:
        income_statement: DataFrame from yfinance financials
        
    Returns:
        Dictionary with income statement metrics
    """
    income_data = {}

    # Missing-critical-row honesty (Phase 1.1). revenue / ebit / net_income are
    # CRITICAL: fetched with default=None to detect a genuinely-absent row, then
    # coalesced to a zero-Series for the (wide) income/valuation machinery. A
    # zero-Series degrades earnings/valuation DOWNWARD (the honest, never-
    # inflating direction) while missing_critical_rows carries the honest signal
    # into the confidence deduction (1.2).
    missing_critical_rows = []

    def _crit(names, label):
        row = _get_row_safe(income_statement, names, default=None)
        if row is None:
            missing_critical_rows.append(label)
            return pd.Series(0, index=income_statement.columns)
        return row

    # Revenue / Sales (Fisher)
    revenue = _crit(['Total Revenue', 'Revenue', 'Operating Revenue'], 'revenue')

    # Gross Profit (Fisher - for margin analysis)
    gross_profit = _get_row_safe(income_statement, [
        'Gross Profit'
    ])

    # Operating Income / EBIT (Greenblatt)
    ebit = _crit(['EBIT', 'Operating Income', 'Operating Profit'], 'ebit')

    # Net Income (Graham, Buffett)
    net_income = _crit([
        'Net Income',
        'Net Income Common Stockholders',
        'Net Income From Continuing Operations'
    ], 'net_income')
    
    # Interest Expense (Buffett - debt coverage)
    # NOTE: 'Net Interest Income' is deliberately NOT a fallback here — it is a
    # bank's REVENUE line, and .abs()'ing it into "interest expense" produces
    # garbage coverage ratios for financials.
    interest_expense = _get_row_safe(income_statement, [
        'Interest Expense',
        'Interest Expense Non Operating'
    ])
    # Interest expense is typically negative, make it positive for ratio calculation
    if isinstance(interest_expense, pd.Series):
        interest_expense = interest_expense.abs()
    
    # Tax expense (for NOPAT calculation)
    tax_expense = _get_row_safe(income_statement, [
        'Tax Provision',
        'Income Tax Expense'
    ])
    
    # EPS (Graham)
    eps = _get_row_safe(income_statement, [
        'Basic EPS',
        'Diluted EPS'
    ], default=None)

    # Research & Development (Fisher - scuttlebutt)
    research_development = _get_row_safe(income_statement, [
        'Research And Development',
        'Research Development',
        'ResearchAndDevelopment',
    ])

    # Selling, General & Administrative (Fisher - operating leverage)
    sga_expense = _get_row_safe(income_statement, [
        'Selling General And Administration',
        'Selling And Marketing Expense',
        'General And Administrative Expense',
        'Operating Expense',
    ])

    # REPORTED EBITDA, when a source supplied one. yahoo_timeseries already
    # fetches 'annualEBITDA' and maps it to an 'EBITDA' row (yahoo_timeseries.py:44,87)
    # but nothing read it, so every consumer fell back to an EBIT + D&A proxy even
    # where the real figure was sitting in the frame. Non-critical row: absent is
    # a benign zero-Series here, and the consumer decides whether to use it.
    ebitda = _get_row_safe(income_statement, [
        'EBITDA',
        'Normalized EBITDA',
    ])
    
    # Calculate margins
    gross_margin = gross_profit / revenue if isinstance(revenue, pd.Series) and (revenue != 0).any() else pd.Series(0, index=revenue.index if hasattr(revenue, 'index') else [])
    operating_margin = ebit / revenue if isinstance(revenue, pd.Series) and (revenue != 0).any() else pd.Series(0, index=revenue.index if hasattr(revenue, 'index') else [])
    net_margin = net_income / revenue if isinstance(revenue, pd.Series) and (revenue != 0).any() else pd.Series(0, index=revenue.index if hasattr(revenue, 'index') else [])
    
    # Calculate effective tax rate for NOPAT
    if isinstance(tax_expense, pd.Series) and isinstance(ebit, pd.Series):
        # interest_expense may be None (no genuine expense row — e.g. banks after
        # the Net Interest Income fallback removal); treat as 0 here so the
        # ticker degrades to missing-coverage instead of a Series-minus-None crash
        _ie = interest_expense if isinstance(interest_expense, pd.Series) else 0
        # Avoid division by zero - replace inf with NaN before operating
        tax_rate = (tax_expense / (ebit - _ie))
        tax_rate = tax_rate.replace([np.inf, -np.inf], np.nan).fillna(0.25)  # Default 25% if can't calculate
        tax_rate = tax_rate.clip(0, 0.5)  # Reasonable bounds
    else:
        tax_rate = 0.25
    
    # R&D intensity (R&D / Revenue) — scuttlebutt signal for innovation
    rd_intensity = research_development / revenue if isinstance(revenue, pd.Series) and (revenue != 0).any() else pd.Series(0, index=revenue.index if hasattr(revenue, 'index') else [])
    # SGA ratio (SGA / Revenue) — efficiency signal
    sga_ratio = sga_expense / revenue if isinstance(revenue, pd.Series) and (revenue != 0).any() else pd.Series(0, index=revenue.index if hasattr(revenue, 'index') else [])

    income_data['revenue'] = revenue
    income_data['gross_profit'] = gross_profit
    income_data['ebit'] = ebit
    income_data['net_income'] = net_income
    income_data['interest_expense'] = interest_expense
    income_data['tax_expense'] = tax_expense
    income_data['eps'] = eps
    income_data['gross_margin'] = gross_margin
    income_data['operating_margin'] = operating_margin
    income_data['net_margin'] = net_margin
    income_data['tax_rate'] = tax_rate
    income_data['research_development'] = research_development
    income_data['sga_expense'] = sga_expense
    income_data['ebitda'] = ebitda
    income_data['rd_intensity'] = rd_intensity
    income_data['sga_ratio'] = sga_ratio
    
    # Get latest values for convenience
    income_data['revenue_latest'] = revenue.iloc[-1] if isinstance(revenue, pd.Series) and len(revenue) > 0 else 0
    income_data['ebit_latest'] = ebit.iloc[-1] if isinstance(ebit, pd.Series) and len(ebit) > 0 else 0
    income_data['net_income_latest'] = net_income.iloc[-1] if isinstance(net_income, pd.Series) and len(net_income) > 0 else 0
    income_data['interest_expense_latest'] = interest_expense.iloc[-1] if isinstance(interest_expense, pd.Series) and len(interest_expense) > 0 else 0
    income_data['eps_latest'] = eps.iloc[-1] if isinstance(eps, pd.Series) and len(eps) > 0 else None
    income_data['missing_critical_rows'] = missing_critical_rows

    return income_data


def cash_flow_data_dic(cash_flow_statement):
    """
    Extract key metrics from cash flow statement for investment book criteria.
    
    Used by:
    - Buffett: Owner earnings (depreciation, capex)
    
    Args:
        cash_flow_statement: DataFrame from yfinance cashflow
        
    Returns:
        Dictionary with cash flow metrics
    """
    cash_flow_data = {}
    
    # Depreciation & Amortization (Buffett - Owner Earnings)
    depreciation = _get_row_safe(cash_flow_statement, [
        'Depreciation And Amortization',
        'Depreciation',
        'Depreciation Amortization Depletion'
    ])
    
    # Capital Expenditures (Buffett - Owner Earnings)
    capex = _get_row_safe(cash_flow_statement, [
        'Capital Expenditure',
        'Purchase Of PPE',
        'Capital Expenditures'
    ])
    # CapEx is typically negative in cash flow, make positive
    if isinstance(capex, pd.Series):
        capex = capex.abs()
    
    # Free Cash Flow
    operating_cash_flow = _get_row_safe(cash_flow_statement, [
        'Operating Cash Flow',
        'Cash Flow From Continuing Operating Activities',
        'Net Cash Provided By Operating Activities'
    ])
    
    # Calculate Free Cash Flow
    free_cash_flow = operating_cash_flow - capex if isinstance(operating_cash_flow, pd.Series) else pd.Series(0)
    
    cash_flow_data['depreciation'] = depreciation
    cash_flow_data['capex'] = capex
    cash_flow_data['operating_cash_flow'] = operating_cash_flow
    cash_flow_data['free_cash_flow'] = free_cash_flow
    
    # Get averages and latest values
    cash_flow_data['depreciation_avg'] = depreciation.mean() if isinstance(depreciation, pd.Series) and len(depreciation) > 0 else 0
    cash_flow_data['capex_avg'] = capex.mean() if isinstance(capex, pd.Series) and len(capex) > 0 else 0
    cash_flow_data['capex_latest'] = capex.iloc[-1] if isinstance(capex, pd.Series) and len(capex) > 0 else 0
    cash_flow_data['fcf_latest'] = free_cash_flow.iloc[-1] if isinstance(free_cash_flow, pd.Series) and len(free_cash_flow) > 0 else 0
    cash_flow_data['fcf_avg'] = free_cash_flow.mean() if isinstance(free_cash_flow, pd.Series) and len(free_cash_flow) > 0 else 0
    
    return cash_flow_data


def net_income_expected(cash_flow_statement, years_projection=10, decay_rate=0.8, income_statement=None):
    """
    This function will return the net_income statistics and projections.

    Now includes:
    - Earnings classification (steady/cyclical/turnaround/distressed)
    - R² regression fit quality
    - Projection flooring at zero (no absurd negative extrapolations)
    - Normalized earnings for cyclical companies (mean-reversion)

    Args:
    - cash_flow_statement: DataFrame, takes in the cashflow statement from yfinance.
        Need to be previously downloaded.
    - years_projection int:
    - decay_rate float: weights the expected earnings to more recent years.
        Values < 1.0 give MORE weight to recent years (recommended: 0.8).
        Year 0 (oldest) gets weight decay^N, year N (newest) gets weight 1.0.
    - income_statement: DataFrame, optional income statement from yfinance.
        If provided, net income will be sourced from here first as it's more accurate
        (cash flow's "Net Income From Continuing Operations" can be pretax for some companies)

    Returns:
    - net_income: dictionary containing the following keys:
        - net_income_df
        - expected_net_income
        - net_income_average
        - net_income_average_growth
        - earnings_classification (dict with classification, cv, etc.)
        - r_squared (regression fit quality, 0-1)
        - projection_method ('regression', 'normalized', 'flat')

    """
    # Cashflow fundamentals
    net_income = {}

    # PRIORITY: Try income statement first - it has the true bottom-line net income
    # The cash flow statement's "Net Income From Continuing Operations" can sometimes
    # be pretax income or include minority interests (e.g., DTE.DE shows 23B vs 11B actual)
    net_income_df = None

    if income_statement is not None and not income_statement.empty:
        # Prefer income statement's Net Income (most accurate bottom-line figure)
        net_income_df = _get_row_safe(income_statement, [
            'Net Income',
            'Net Income Common Stockholders',
            'Net Income From Continuing Operation Net Minority Interest',
            'Net Income From Continuing And Discontinued Operation'
        ])
        # Check if we got valid data
        if isinstance(net_income_df, pd.Series) and len(net_income_df.dropna()) == 0:
            net_income_df = None

    # Fallback to cash flow statement if income statement didn't provide data
    if net_income_df is None or (isinstance(net_income_df, pd.Series) and net_income_df.isna().all()):
        net_income_df = _get_row_safe(cash_flow_statement, [
            'Net Income',
            'Net Income From Continuing Operations',
            'Net Income From Continuing Operation Net Minority Interest'
        ])

    # Default classification and R²
    earnings_classification = {
        'classification': EarningsClassification.INSUFFICIENT_DATA,
        'cv': None,
        'has_negative_years': False,
        'negative_year_count': 0,
        'latest_positive': False,
        'normalized_earnings': 0,
        'latest_is_outlier': False,
        'latest_ratio': None,
    }
    r_squared = None
    projection_method = 'flat'

    if isinstance(net_income_df, pd.Series) and len(net_income_df) > 0:
        # Drop NaN values for calculations
        net_income_clean = net_income_df.dropna()

        # Classify earnings pattern BEFORE projecting
        earnings_classification = classify_earnings_pattern(net_income_clean)
        classification = earnings_classification['classification']

        if len(net_income_clean) > 1:  # Need at least 2 points for regression
            numerical_years = list(range(len(net_income_clean)))

            # Prepare your data
            X = pd.DataFrame(numerical_years)
            y = net_income_clean.values  # Dependent variable (net income)

            # Fit a linear regression model with more weight on recent years
            # Reverse index so newest year (last) gets weight 1.0, oldest gets decay^N
            n = len(y)
            weights = np.array([decay_rate ** (n - 1 - i) for i in range(n)])
            model = LinearRegression()
            model.fit(X, y, sample_weight=weights)

            # WEIGHTED average — uses same decay weights as regression so that
            # recent years count more. With 20 years of data, a simple mean
            # gets dragged down by early low-earning years (e.g., AAPL 2007
            # earned $3.5B vs $112B in 2025). The weighted average properly
            # reflects current earning power.
            net_income_average = float(np.average(y, weights=weights))

            # Calculate R² (regression fit quality)
            y_pred = model.predict(X)
            ss_res = np.sum(weights * (y - y_pred) ** 2)
            ss_tot = np.sum(weights * (y - net_income_average) ** 2)
            r_squared = float(1 - ss_res / ss_tot) if ss_tot != 0 else 0.0

            # Growth is only defined for a positive earnings base. When the
            # weighted-average net income is <= 0 (loss-maker), slope / negative
            # base SIGN-FLIPS a deepening loss (slope < 0) into a fabricated
            # POSITIVE growth rate (then capped at +15%). A loss-maker has no
            # meaningful earnings-growth rate — return 0.0 (no growth), never a
            # positive rate. Downstream consumers treat 0 as "no growth" and
            # degrade confidence honestly (Lynch awards 0 points, DCF uses a
            # flat base). None is deliberately NOT used here: several callers do
            # unguarded numeric comparisons on this value (e.g.
            # mosee_intelligence.py `earnings_growth < 0`) that would raise on
            # None, whereas 0.0 matches the function's other degenerate cases.
            net_income_average_growth = model.coef_[0] / net_income_average if net_income_average > 0 else 0

            # Cap growth rate at sustainable levels
            MAX_SUSTAINABLE_GROWTH = 0.15  # 15% annual growth cap
            MIN_GROWTH = -0.10  # -10% floor for declining businesses
            net_income_average_growth = max(MIN_GROWTH, min(MAX_SUSTAINABLE_GROWTH, net_income_average_growth))

            # PROJECTION STRATEGY based on earnings classification
            if classification in (EarningsClassification.CYCLICAL, EarningsClassification.TURNAROUND):
                # CYCLICAL/TURNAROUND: Use normalized (average) earnings instead of
                # linear extrapolation. Cyclical companies mean-revert; extrapolating
                # a bad year forward is the #1 cause of absurd projections (PAH3.DE bug).
                normalized = earnings_classification['normalized_earnings']
                # Use modest growth from normalized base (mean-reversion assumption)
                modest_growth = max(0, min(net_income_average_growth, 0.05))
                expected_net_income = [
                    normalized * ((1 + modest_growth) ** (i + 1))
                    for i in range(years_projection)
                ]
                projection_method = 'normalized'
                outlier_note = ""
                if earnings_classification.get('latest_is_outlier'):
                    outlier_note = f" (latest year {earnings_classification['latest_ratio']:.1f}x prior median — outlier)"
                print(f"    [Cyclical] Using normalized earnings ({classification}){outlier_note}: {normalized:.0f} with {modest_growth:.1%} growth")

            elif classification == EarningsClassification.DISTRESSED:
                # DISTRESSED: Use normalized earnings with no growth
                normalized = max(0, earnings_classification['normalized_earnings'])
                expected_net_income = [normalized] * years_projection
                projection_method = 'normalized'
                print(f"    [Distressed] Using flat normalized earnings: {normalized:.0f}")

            elif r_squared is not None and r_squared < 0.3:
                # POOR FIT: Regression doesn't explain the data well.
                # Fall back to normalized earnings with capped growth.
                normalized = earnings_classification['normalized_earnings']
                modest_growth = max(0, min(net_income_average_growth, 0.05))
                expected_net_income = [
                    normalized * ((1 + modest_growth) ** (i + 1))
                    for i in range(years_projection)
                ]
                projection_method = 'normalized'
                print(f"    [Low R²={r_squared:.2f}] Using normalized earnings instead of regression")

            else:
                # STEADY: Linear regression is appropriate
                future_time_points = [[max(numerical_years) + i + 1] for i in range(years_projection)]
                expected_net_income = model.predict(future_time_points)
                projection_method = 'regression'

            # FLOOR: No projected net income below zero for valuation purposes.
            # A company can't have negative market cap. Negative projections from
            # extrapolation are the model breaking, not reality.
            expected_net_income = [max(0, float(x)) for x in expected_net_income]

        elif len(net_income_clean) == 1:
            net_income_average = float(net_income_clean.values[0])
            net_income_average_growth = 0
            expected_net_income = [max(0, net_income_average)] * years_projection
            projection_method = 'flat'
        else:
            net_income_average = 0
            net_income_average_growth = 0
            expected_net_income = [0] * years_projection
    else:
        net_income_average = 0
        net_income_average_growth = 0
        expected_net_income = [0] * years_projection

    net_income['net_income_df'] = net_income_df
    net_income['expected_net_income'] = expected_net_income
    net_income['net_income_average'] = net_income_average
    net_income['net_income_average_growth'] = net_income_average_growth
    net_income['earnings_classification'] = earnings_classification
    net_income['r_squared'] = r_squared
    net_income['projection_method'] = projection_method

    return net_income


def dividends_expected_dic(cash_flow_statement, years_projection=10):
    """
    This function will calculate the money returned to investors either by dividends or stock buy backs

    Args:
    - cash_flow_statement: takes in the cashflow statement from yfinance
    - years_projection: how many years into the future are you looking to project

    Returns:
    - dividends_dic dictionary
    """
    # Cashflow fundamentals
    dividends_dic = {}

    # yfinance uses different names for dividends
    dividends_df = _get_row_safe(cash_flow_statement, [
        'Cash Dividends Paid',
        'Common Stock Dividend Paid',
        'Payment Of Dividends',
        'Dividends Paid'
    ])

    # Dividends paid is typically negative in cash flow, so we negate it
    if isinstance(dividends_df, pd.Series):
        dividends_df = -dividends_df

    if isinstance(dividends_df, pd.Series) and len(dividends_df) > 0:
        # Drop NaN values for calculations
        dividends_clean = dividends_df.dropna()
        
        if len(dividends_clean) > 1:  # Need at least 2 points for regression
            y = dividends_clean.values
            n = len(y)
            # Weighted average — same decay as net income to weight recent years more
            div_weights = np.array([0.8 ** (n - 1 - i) for i in range(n)])
            dividend_average = float(np.average(y, weights=div_weights))

            numerical_years = list(range(len(dividends_clean)))

            # Prepare your data
            X = pd.DataFrame(numerical_years)

            # Fit a linear regression model
            model = LinearRegression()
            model.fit(X, y)

            # Make predictions for future time points
            future_time_points = [[max(numerical_years) + i + 1] for i in range(years_projection)]
            expected_dividend = model.predict(future_time_points)
            dividend_average_growth = model.coef_[0] / dividend_average if dividend_average != 0 else 0

            # Cap dividend growth at sustainable levels
            MAX_DIVIDEND_GROWTH = 0.10  # 10% annual growth cap for dividends
            MIN_GROWTH = -0.05  # -5% floor
            dividend_average_growth = max(MIN_GROWTH, min(MAX_DIVIDEND_GROWTH, dividend_average_growth))
        elif len(dividends_clean) == 1:
            dividend_average = float(dividends_clean.values[0])
            dividend_average_growth = 0
            expected_dividend = [dividend_average] * years_projection
        else:
            dividend_average = 0
            dividend_average_growth = 0
            expected_dividend = [0] * years_projection
    else:
        dividend_average = 0
        dividend_average_growth = 0
        expected_dividend = [0] * years_projection

    dividends_dic['dividends_df'] = dividends_df
    dividends_dic['dividend_average_growth'] = dividend_average_growth
    dividends_dic['expected_dividend'] = expected_dividend
    dividends_dic['dividends_average'] = dividend_average

    return dividends_dic


def stock_buybacks_expected(cash_flow_statement, years_projection=10, decay_rate=0.8):
    """
    This function will calculate the value of stock buybacks using weighted linear regression.

    Args:
    - cash_flow_statement: cash flow statement from yfinance
    - years_projection: how many years into the future you want to project
    - decay_rate: rate of exponential decay for assigning weights (default is 1.5)

    Returns:
    - stock_buybacks_dic: dictionary containing information about stock buybacks
    """
    # Cashflow fundamentals
    stock_buybacks_dic = {}

    # yfinance uses different field names for stock operations
    stock_repurchased = _get_row_safe(cash_flow_statement, [
        'Repurchase Of Capital Stock',
        'Common Stock Payments',
        'Repurchase Of Common Stock'
    ])

    stock_issued = _get_row_safe(cash_flow_statement, [
        'Issuance Of Capital Stock',
        'Common Stock Issuance',
        'Proceeds From Stock Option Exercised'
    ])

    # Net buybacks (repurchases are typically negative, issuances positive)
    stock_buybacks_df = -stock_repurchased - stock_issued

    if isinstance(stock_buybacks_df, pd.Series) and len(stock_buybacks_df) > 0:
        # Drop NaN values for calculations
        buybacks_clean = stock_buybacks_df.dropna()
        
        if len(buybacks_clean) > 1:  # Need at least 2 points for regression
            y = buybacks_clean.values
            n = len(y)
            # Weighted average — same decay as net income
            bb_weights = np.array([0.8 ** (n - 1 - i) for i in range(n)])
            buyback_average = float(np.average(y, weights=bb_weights))

            numerical_years = list(range(len(buybacks_clean)))

            # Prepare your data
            X = pd.DataFrame(numerical_years)

            # Fit a weighted linear regression model (more weight on recent years)
            weights = [decay_rate ** (n - 1 - i) for i in range(n)]
            model = LinearRegression()
            model.fit(X, y, sample_weight=weights)
            buyback_average_growth = model.coef_[0] / buyback_average if buyback_average != 0 else 0

            # Make predictions for future time points
            future_time_points = [[max(numerical_years) + i + 1] for i in range(years_projection)]
            expected_buyback = model.predict(future_time_points)
        elif len(buybacks_clean) == 1:
            buyback_average = float(buybacks_clean.values[0])
            buyback_average_growth = 0
            expected_buyback = [buyback_average] * years_projection
        else:
            buyback_average = 0
            buyback_average_growth = 0
            expected_buyback = [0] * years_projection
    else:
        buyback_average = 0
        buyback_average_growth = 0
        expected_buyback = [0] * years_projection

    stock_buybacks_dic['stock_buybacks_df'] = stock_buybacks_df
    stock_buybacks_dic['buyback_average_growth'] = buyback_average_growth
    stock_buybacks_dic['expected_buyback'] = expected_buyback
    stock_buybacks_dic['buyback_average'] = buyback_average
    stock_buybacks_dic['stock_issued'] = stock_issued if isinstance(stock_issued, pd.Series) else pd.Series()

    return stock_buybacks_dic


def earnings_return_to_shareholders(cash_flow_statement, years_projection=10):
    """
    This function will calculate the earnings returned to investors either by dividends or stock buy backs

    Args:
    - cash_flow_statement: takes in the cashflow statement from yfinance

    Returns:
    - dividends: the dividends paid to shareholders
    - dividends_growth: growth in the dividends being paid
    - stock_buybacks: the value of stock buybacks
    - total_value_returned: dividends & stock_buybacks
    - net_income: Net income
    - retained_earnings: Net_income - total_value_returned
    """
    total_earnings_returned = {}
    dividends_dic = dividends_expected_dic(cash_flow_statement, years_projection)
    buybacks_dic = stock_buybacks_expected(cash_flow_statement, years_projection)

    total_earnings_returned['past_value'] = dividends_dic['dividends_df'] + buybacks_dic['stock_buybacks_df']
    total_earnings_returned['future_value'] = dividends_dic['expected_dividend'] + buybacks_dic['expected_buyback']

    return total_earnings_returned


def get_owners_earnings(income_statement, cash_flow_statement):
    """
    Calculate Owner Earnings - Warren Buffett's preferred measure of true earning power.
    
    Owner Earnings = Net Income + Depreciation & Amortization - Average CapEx
    
    This represents the cash that owners could extract from the business while
    maintaining its competitive position (maintenance capex only).
    
    Source: Warren Buffett's Letters to Shareholders
    
    Args:
        income_statement: DataFrame from yfinance financials
        cash_flow_statement: DataFrame from yfinance cashflow
        
    Returns:
        Dictionary with owner earnings metrics
    """
    owners_earnings_dic = {}
    
    # Get net income
    net_income = _get_row_safe(cash_flow_statement, [
        'Net Income',
        'Net Income From Continuing Operations',
        'Net Income From Continuing Operation Net Minority Interest'
    ])
    
    # Get depreciation & amortization
    depreciation = _get_row_safe(cash_flow_statement, [
        'Depreciation And Amortization',
        'Depreciation',
        'Depreciation Amortization Depletion'
    ])
    
    # Get capital expenditures (make positive)
    capex = _get_row_safe(cash_flow_statement, [
        'Capital Expenditure',
        'Purchase Of PPE',
        'Capital Expenditures'
    ])
    if isinstance(capex, pd.Series):
        capex = capex.abs()
    
    # Calculate owner earnings for each year
    if isinstance(net_income, pd.Series) and isinstance(depreciation, pd.Series) and isinstance(capex, pd.Series):
        # Use average capex as proxy for maintenance capex (conservative estimate)
        avg_capex = capex.mean() if len(capex) > 0 else 0
        
        # Owner Earnings = Net Income + D&A - Maintenance CapEx
        # We use average capex as a proxy for maintenance capex
        owners_earnings = net_income + depreciation - avg_capex
        
        owners_earnings_dic['owners_earnings'] = owners_earnings
        owners_earnings_dic['owners_earnings_latest'] = owners_earnings.iloc[-1] if len(owners_earnings) > 0 else 0
        owners_earnings_dic['owners_earnings_avg'] = owners_earnings.mean() if len(owners_earnings) > 0 else 0
        owners_earnings_dic['net_income'] = net_income
        owners_earnings_dic['depreciation'] = depreciation
        owners_earnings_dic['capex'] = capex
        owners_earnings_dic['avg_capex'] = avg_capex
    else:
        owners_earnings_dic['owners_earnings'] = pd.Series(0)
        owners_earnings_dic['owners_earnings_latest'] = 0
        owners_earnings_dic['owners_earnings_avg'] = 0
        owners_earnings_dic['net_income'] = net_income
        owners_earnings_dic['depreciation'] = depreciation
        owners_earnings_dic['capex'] = capex
        owners_earnings_dic['avg_capex'] = 0
    
    return owners_earnings_dic


def get_invested_capital(balance_sheet_statements):
    """
    Calculate Invested Capital for ROIC calculation.
    
    Invested Capital = Total Assets - Cash - Non-interest-bearing Current Liabilities
    
    Alternative: Invested Capital = Debt + Equity - Cash
    
    Source: Warren Buffett, Joel Greenblatt
    
    Args:
        balance_sheet_statements: DataFrame from yfinance balance sheet
        
    Returns:
        Dictionary with invested capital metrics
    """
    invested_capital_dic = {}
    
    # Get total assets
    total_assets = _get_row_safe(balance_sheet_statements, ['Total Assets'])
    
    # Get cash
    cash = _get_row_safe(balance_sheet_statements, [
        'Cash And Cash Equivalents',
        'Cash And Cash Equivalents And Short Term Investments',
        'Cash'
    ])
    
    # Get current liabilities (non-interest bearing)
    current_liabilities = _get_row_safe(balance_sheet_statements, [
        'Current Liabilities',
        'Total Current Liabilities'
    ])
    
    # Get accounts payable (non-interest bearing)
    accounts_payable = _get_row_safe(balance_sheet_statements, [
        'Accounts Payable',
        'Payables'
    ])
    
    # Get current debt (interest bearing - should be excluded from non-interest bearing)
    current_debt = _get_row_safe(balance_sheet_statements, [
        'Current Debt',
        'Current Debt And Capital Lease Obligation',
        'Short Term Debt'
    ])
    
    # Non-interest bearing current liabilities = Current Liabilities - Current Debt
    nibcl = current_liabilities - current_debt
    
    # Invested Capital = Total Assets - Cash - Non-interest-bearing Current Liabilities
    if isinstance(total_assets, pd.Series) and isinstance(cash, pd.Series) and isinstance(nibcl, pd.Series):
        invested_capital = total_assets - cash - nibcl
        
        invested_capital_dic['invested_capital'] = invested_capital
        invested_capital_dic['invested_capital_latest'] = invested_capital.iloc[-1] if len(invested_capital) > 0 else 0
        invested_capital_dic['invested_capital_avg'] = invested_capital.mean() if len(invested_capital) > 0 else 0
    else:
        invested_capital_dic['invested_capital'] = pd.Series(0)
        invested_capital_dic['invested_capital_latest'] = 0
        invested_capital_dic['invested_capital_avg'] = 0
    
    invested_capital_dic['total_assets'] = total_assets
    invested_capital_dic['cash'] = cash
    invested_capital_dic['nibcl'] = nibcl
    
    return invested_capital_dic


def get_shares_outstanding(ticker_symbol, ticker_info=None):
    """
    Get shares outstanding for per-share calculations.
    
    Uses rate limiting and caching to handle Yahoo Finance rate limits.
    
    Args:
        ticker_symbol: Stock ticker symbol
        ticker_info: Optional pre-fetched ticker info dict to avoid redundant API calls
        
    Returns:
        Shares outstanding (float)
    """
    try:
        # Use pre-fetched info if available, otherwise fetch with rate limiting
        if ticker_info is None:
            ticker_info = get_ticker_info(ticker_symbol)
        
        shares = ticker_info.get('shares') or ticker_info.get('sharesOutstanding') or ticker_info.get('impliedSharesOutstanding', 0)
        return shares or 0
    except Exception:
        return 0
