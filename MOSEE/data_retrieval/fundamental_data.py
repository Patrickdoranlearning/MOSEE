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
    merge_with_yfinance, annual_columns, _fiscal_end,
)
from MOSEE.data_retrieval.fmp_client import (
    get_extended_financials as fmp_get_extended_financials,
)
from MOSEE.data_retrieval.yahoo_timeseries import (
    get_extended_financials as yahoo_ts_get_extended_financials,
)
from MOSEE.sources import note_failure, require_all_sources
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
    """
    if not isinstance(net_income_series, pd.Series):
        return {
            'classification': EarningsClassification.INSUFFICIENT_DATA,
            'cv': None,
            'has_negative_years': False,
            'negative_year_count': 0,
            'latest_positive': False,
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

    if not hasattr(df.columns[0], 'year'):
        df = df.rename(columns=lambda y: pd.Timestamp(f'{y}-12-31'))
    df = annual_columns(df)
    years = [str(_fiscal_end(d).year) for d in df.columns]
    ends = {y: d.date().isoformat() for y, d in zip(years, df.columns)}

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

    return {"line_items": line_items, "years": years, "period_ends": ends}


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
    ends = history_json.get("period_ends", {})
    datetime_cols = [pd.Timestamp(ends.get(y, f"{y}-12-31")) for y in years]
    rows = {}
    for field_name, year_values in line_items.items():
        row = []
        for y in years:
            val = year_values.get(y)
            row.append(float(val) if val is not None else np.nan)
        rows[field_name] = row

    df = pd.DataFrame.from_dict(rows, orient="index", columns=datetime_cols)
    return df


def _statement_currency(currencies):
    """Newest period's currency codes, and the last fiscal year not wholly in them.

    Yahoo's company-level financialCurrency can contradict its own statements
    (HCLTECH.NS says USD over rupee figures). The tag on each figure is the unit.
    """
    if not currencies:
        return set(), None
    newest = currencies[max(currencies)]
    foreign = [_fiscal_end(end).year for end, codes in currencies.items() if codes and codes != newest]
    return newest, max(foreign, default=None)


def fundamental_downloads(ticker_temp, use_extended_history=True, db_client=None):
    """Fresh statements take precedence. Warehouse depth never gates live sources."""
    from collections import Counter

    keys = {'financials': 'income_statement', 'balance_sheet': 'balance_sheet',
            'cashflow': 'cash_flow'}
    frames = merge_with_yfinance(get_financial_statements(ticker_temp), {})
    sources = ['yfinance']
    currency = None
    last_foreign = None
    result = {}

    def depth():
        return max(len(frame.columns) for frame in frames.values())

    def same_currency(source):
        # Yahoo tags only recent years. Anything as old as the last foreign year
        # predates the switch, whichever source it comes from.
        if last_foreign is None:
            return source
        return {k: f[[end for end in f.columns if _fiscal_end(end).year > last_foreign]]
                for k, f in source.items() if k in keys}

    def backfill(extra, name):
        nonlocal frames
        if not extra:
            return
        extra = same_currency(extra)
        joined = merge_with_yfinance(frames, extra)
        if any(not joined[k].equals(frames[k]) for k in keys):
            sources.append(name)
        frames = joined

    if use_extended_history:
        for name, fetch in [('Yahoo Timeseries', yahoo_ts_get_extended_financials),
                            ('SEC EDGAR', edgar_get_extended_financials),
                            ('FMP', fmp_get_extended_financials)]:
            require_all_sources()  # no point asking the others
            # SEC resolves CIK internally and skips non-US names. Always give
            # companyfacts a chance to fill recent holes, even at full depth.
            if name != 'SEC EDGAR' and depth() >= 10:
                continue
            # SEC EDGAR figures are read in USD units only.
            if name == 'SEC EDGAR' and result.get('currency_verified') and currency != 'USD':
                continue
            try:
                extra = fetch(ticker_temp)
                if name == 'FMP' and extra:
                    currency = currency or get_reporting_currency(ticker_temp, result)
                    reported = extra.get('reported_currency')
                    if not reported or normalize_currency_code(reported) != normalize_currency_code(currency):
                        print(f"  [History] {ticker_temp}: FMP skipped (currency mismatch {currency} vs {reported})")
                        continue
                if name == 'Yahoo Timeseries' and extra:
                    codes, last_foreign = _statement_currency(extra.get('currencies'))
                    result['currency_conflict'] = len(codes) > 1
                    if len(codes) == 1:
                        code = next(iter(codes))
                        currency = normalize_currency_code(code)
                        result.update(reporting_currency=currency, original_reporting_currency=code,
                                      currency_verified=True)
                    if last_foreign is not None:
                        # yfinance reads the same endpoint, so its columns carry the same units.
                        print(f"  [History] {ticker_temp}: dropped years to {last_foreign}, another currency")
                        frames = same_currency(frames)
                backfill(extra, name)
            except Exception as exc:
                print(f"  [Extended History] {name} failed for {ticker_temp}: {exc}")

    require_all_sources()
    if db_client is not None:
        currency = currency or get_reporting_currency(ticker_temp, result)
        result['reporting_currency'] = currency
        ignored = Counter()
        warehouse = {}
        for key, statement in keys.items():
            try:
                history = db_client.get_financial_history(ticker_temp, statement, currency)
                if history:
                    ignored.update(history.get('ignored', {}))
                    warehouse[key] = json_to_dataframe(history)
            except Exception as exc:
                note_failure('the database', (ticker_temp, statement), exc)
        if sum(ignored.values()):
            print(f"  [Warehouse] {ticker_temp}: ignored {sum(ignored.values())} rows "
                  f"({ignored['old source']} old source, {ignored['currency mismatch']} currency mismatch)")
        backfill(warehouse, 'warehouse')

    print(f"  [History] {ticker_temp}: {depth()} years (sources: {'+'.join(sources)})")
    for key, output in [('financials', 'income_sheet_statements'),
                        ('balance_sheet', 'balance_sheet_statements'),
                        ('cashflow', 'cash_flow_statements')]:
        # Keep actual close dates through serialization. Fiscal-year labels for
        # downstream metrics are assigned by the runner after the snapshot.
        result[output] = frames[key]
    result['sources'] = sources
    return result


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
            candidate = df.loc[name].replace([np.inf, -np.inf], np.nan)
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


def latest_value(series):
    """Return only the current cell. Older observations remain usable as history."""
    if series is None or series.empty or pd.isna(series.iloc[-1]):
        return None
    return series.iloc[-1]


def fill_reported_eps_profit(income_statement):
    """Work out a just-reported year's profit as EPS x average shares.

    Yahoo first lists a new year with only revenue, EPS and share counts, and may
    take weeks to add profit. Dropping that year would hide a new loss. The product
    is common profit, so it is used only where it also matches the company's last
    full year within 5% (some EPS rows are in cents, or on another share basis).

    Returns the statement (a copy if changed) and whether the profit was filled.
    """
    unchanged = income_statement, False
    index, columns = income_statement.index, income_statement.columns
    common = 'Net Income Common Stockholders'
    targets = [row for row in (common, 'Net Income') if row in index]
    needed = ['Basic EPS', 'Basic Average Shares']
    if len(columns) < 2 or not targets or any(row not in index for row in needed):
        return unchanged
    end, before = columns[-1], columns[-2]
    if _fiscal_end(end).year - _fiscal_end(before).year != 1:
        return unchanged
    # Any reported profit line, under whatever name, outranks a worked-out one.
    reported = [row for row in index if row == 'Diluted NI Availto Com Stockholders'
                or (row.startswith('Net Income') and row != 'Net Income Discontinuous Operations')]
    if income_statement.loc[reported, end].notna().any():
        return unchanged
    cells = [income_statement.at[row, date] for row in needed for date in (end, before)]
    previous = income_statement.at[targets[0], before]
    if any(pd.isna(v) or not np.isfinite(float(v)) or v == 0 for v in cells + [previous]):
        return unchanged
    eps, last_eps, shares, last_shares = map(float, cells)
    if shares <= 0 or last_shares <= 0:
        return unchanged
    if abs(last_eps * last_shares - previous) > 0.05 * abs(previous):
        return unchanged
    filled = income_statement.copy()
    for row in targets:
        # Keep last year's total-to-common ratio. A ratio, unlike an amount, cannot
        # turn a common loss into a total profit; without a usable one, use 1.
        ratio = income_statement.at[row, before]
        ratio = float(ratio) / float(previous) if pd.notna(ratio) else 1.
        filled.loc[row, end] = eps * shares * (ratio if np.isfinite(ratio) and ratio > 0 else 1.)
    return filled, True


def presume_one_off_rise(net_income, one_off_gains):
    """Gains with any rise in a worked-out profit counted as one-off.

    EPS alone cannot show a disposal gain. This keeps a jump out of the growth
    rate; the runner separately stops it raising normal earnings.
    """
    gains = one_off_gains.copy()
    before = net_income.iloc[-2] - gains.iloc[-2]
    gains.iloc[-1] = max(gains.iloc[-1], net_income.iloc[-1] - before)
    return gains


def customers_money(balance_sheet) -> Tuple[Optional[float], Optional[float]]:
    """Money customers have paid in advance, on the latest balance sheet.

    Returns (reported, ceiling). `reported` is Yahoo's own line. Without one, `ceiling`
    is the most it could be: current liabilities less everything known to be something
    else. "Other Current Liabilities" stays in, because Yahoo often files deposits there
    (Air China, Delta). Both are None when nothing can be said, never 0.
    """
    def latest(*names):
        # Read directly: these lines are often absent, and _get_row_safe would log each one.
        for name in names:
            if name in balance_sheet.index:
                row = balance_sheet.loc[name]
                value = latest_value(row.iloc[0] if isinstance(row, pd.DataFrame) else row)
                if value is not None and np.isfinite(value):
                    return float(value)
        return None

    reported = latest('Current Deferred Revenue')
    if reported and reported > 0:
        return reported, None

    liabilities = latest('Current Liabilities', 'Total Current Liabilities')
    owed = latest('Payables And Accrued Expenses')
    if owed is None:
        owed = latest('Payables', 'Accounts Payable')
        if owed is not None:
            owed += max(0., latest('Current Accrued Expenses') or 0.)
    # Without payables, ordinary bills would look like customers' money. A total no larger
    # than payables is incomplete (Lennar, Rakuten).
    if liabilities is None or owed is None or liabilities <= owed:
        return None, None
    debt = latest('Current Debt And Capital Lease Obligation')
    if debt is None:
        debt = (latest('Current Debt', 'Short Term Debt') or 0.) + (latest('Current Capital Lease Obligation') or 0.)
    known = (debt, latest('Current Provisions') or 0.,
             latest('Pensionand Other Post Retirement Benefit Plans Current') or 0.)
    return None, max(0., liabilities - owed - sum(max(0., amount) for amount in known))


def customers_money_by_year(balance_sheet) -> pd.Series:
    """`customers_money` for each year, on the same basis as the latest one.

    A year with only the other basis is left out: a reported figure and a ceiling do not compare.
    """
    found = [customers_money(balance_sheet.iloc[:, [i]]) for i in range(balance_sheet.shape[1])]
    basis = 0 if found and found[-1][0] is not None else 1
    return pd.Series([pair[basis] for pair in found], index=balance_sheet.columns, dtype=float)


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
        if latest_value(row) is None:
            missing_critical_rows.append(label)
        return row

    # yfinance field names (may vary, so we try alternatives)
    cash_df = _get_row_safe(balance_sheet_statements, ['Cash And Cash Equivalents', 'Cash'], None)
    investments = _get_row_safe(balance_sheet_statements, [
        'Other Short Term Investments', 'Short Term Investments'], None)
    liquid = _get_row_safe(balance_sheet_statements, [
        'Cash And Cash Equivalents And Short Term Investments',
        'Cash Cash Equivalents And Short Term Investments'], None)
    if cash_df is not None:
        components = cash_df if investments is None else cash_df + investments.fillna(0)
        liquid = components if liquid is None else liquid.fillna(components)
    if cash_df is None:
        cash_df = liquid
    cash_onhand = latest_value(cash_df)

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

    total_assets = _crit(['Total Assets'], 'total_assets')
    total_liabilities = _crit([
        'Total Liabilities Net Minority Interest', 'Total Liabilities'
    ], 'total_liabilities')
    if total_assets is None:
        total_assets = pd.Series(np.nan, index=balance_sheet_statements.columns)
    tangible_assets = total_assets - intangible_assets
    net_assets = total_assets - total_liabilities if total_liabilities is not None else None

    # Additional fields for investment book metrics (Graham, Buffett, Lynch, Greenblatt)

    long_term_debt = _get_row_safe(balance_sheet_statements, [
        'Long Term Debt', 'Long Term Debt And Capital Lease Obligation'], None)
    short_term_debt = _get_row_safe(balance_sheet_statements, [
        'Current Debt', 'Current Debt And Capital Lease Obligation', 'Short Term Debt'], None)
    total_debt = _get_row_safe(balance_sheet_statements, ['Total Debt'], None)
    # Only a complete current/non-current split can replace an absent total.
    if total_debt is None and long_term_debt is not None and short_term_debt is not None:
        total_debt = long_term_debt + short_term_debt
    if latest_value(total_debt) is None:
        missing_critical_rows.append('total_debt')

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
    balance_sheet['cash_and_investments'] = liquid
    balance_sheet['cash_onhand'] = cash_onhand
    balance_sheet['customers_money'] = customers_money(balance_sheet_statements)
    # Only years with a cash figure to take it from, so it adds no empty year to the site's table.
    by_year = customers_money_by_year(balance_sheet_statements)
    balance_sheet['customers_money_by_year'] = by_year.iloc[:0] if liquid is None else by_year.where(liquid.notna())
    # current_assets / current_liabilities / total_debt / stockholders_equity
    # are stored as None when absent so the metric scalars propagate "unknown".
    balance_sheet['current_assets'] = current_assets
    balance_sheet['current_liabilities'] = current_liabilities
    balance_sheet['intangible_assets'] = intangible_assets
    balance_sheet['total_assets'] = total_assets
    balance_sheet['total_liabilities'] = total_liabilities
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


MAX_GAIN_TAX_RELIEF = 0.40


def _one_off_gains(statement, litigation_skips=None, *, before_tax=False):
    """Deduct only disclosed positive gains, in the statement's currency."""
    gains = pd.Series(0., index=statement.columns)
    for date, column in statement.items():
        def value(name):
            amount = column.get(name)
            return float(amount) if pd.notna(amount) and np.isfinite(amount) else None

        # Yahoo's unusual-items total excludes discontinued operations, already net of tax.
        gains[date] = max(0., value('Net Income Discontinuous Operations') or 0.)
        total = value('Total Unusual Items')
        if total is None:
            total = value('Total Unusual Items Excluding Goodwill')
        litigation = value('Gain On Litigation Settlement')
        # EDGAR settlement signs can be ambiguous. A corroborating positive
        # total already includes the gain, so never add the component again.
        if litigation and (not total or (litigation > 0) != (total > 0)):
            if litigation_skips is not None:
                litigation_skips[str(getattr(date, 'year', date))] = (
                    'missing unusual-items total' if total is None else 'unusual-items total disagrees in sign')
        if total is not None and total > 0:
            gross = total
        elif (value('Extraordinary Item Net Of Tax') or 0) > 0:
            gains[date] += value('Extraordinary Item Net Of Tax')
            continue
        else:
            # Sale subtotals can describe the same disposal in different feeds.
            sale = max(value(row) or 0 for row in (
                'Gain On Sale Of Assets', 'Gain On Sale Of Business', 'Gain On Sale Of Ppe'))
            gross = max(0, sale) + sum(max(0, value(row) or 0) for row in (
                'Gain On Sale Of Security',
                'Business Interruption Insurance Gain'))
            gross = max(gross, value('Special Income Charges') or 0)
        if gross <= 0:
            continue
        if before_tax:
            gains[date] += gross
            continue
        tax = value('Tax Effect Of Unusual Items')
        if tax is None or (total is not None and total <= 0):
            pretax, provision = value('Pretax Income'), value('Tax Provision')
            rate = provision / pretax if pretax and provision is not None else value('Tax Rate For Calcs')
            tax = gross * (rate or 0.)
        gains[date] += gross - min(gross * MAX_GAIN_TAX_RELIEF, max(0., tax))
    return gains


_INTEREST_ROWS = ['Interest Expense', 'Interest Expense Non Operating']


def interest_cover_inputs(statement: pd.DataFrame) -> Dict[str, Any]:
    """Read the current cells before sign normalization or the EBIT fallback."""
    latest = statement.iloc[:, -1]

    def reported(names):
        return next((latest[name] for name in names if pd.notna(latest.get(name))), None)

    return dict(interest_expense=reported(_INTEREST_ROWS), ebit=reported(['EBIT']),
                operating_income=reported(['Operating Income', 'Operating Profit']),
                ebit_gains_latest=latest_value(_one_off_gains(statement.iloc[:, -1:], before_tax=True)))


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

    # Preserve historical cells but never use a prior year as the latest.
    missing_critical_rows = []

    def _crit(names, label):
        row = _get_row_safe(income_statement, names, default=None)
        if latest_value(row) is None:
            missing_critical_rows.append(label)
            if row is None:
                return pd.Series(np.nan, index=income_statement.columns)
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
    interest_expense = _get_row_safe(income_statement, _INTEREST_ROWS, None)
    # Interest expense is typically negative, make it positive for ratio calculation
    if isinstance(interest_expense, pd.Series):
        interest_expense = interest_expense.abs()
    
    # Tax expense (for NOPAT calculation)
    tax_expense = _get_row_safe(income_statement, [
        'Tax Provision',
        'Income Tax Expense'
    ], default=None)
    
    # Filing EPS may predate a split. Use dollar amounts on the current
    # share basis. A blank current common-income cell remains unknown.
    common = _get_row_safe(income_statement, ['Net Income Common Stockholders'], None)
    if common is None:
        common = net_income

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
    ], None)
    
    # Calculate margins
    gross_margin = gross_profit / revenue if isinstance(revenue, pd.Series) and (revenue != 0).any() else pd.Series(0, index=revenue.index if hasattr(revenue, 'index') else [])
    operating_margin = ebit / revenue if isinstance(revenue, pd.Series) and (revenue != 0).any() else pd.Series(0, index=revenue.index if hasattr(revenue, 'index') else [])
    net_margin = net_income / revenue if isinstance(revenue, pd.Series) and (revenue != 0).any() else pd.Series(0, index=revenue.index if hasattr(revenue, 'index') else [])
    
    # Calculate effective tax rate for NOPAT
    if isinstance(tax_expense, pd.Series) and isinstance(ebit, pd.Series):
        # interest_expense may be None (no genuine expense row — e.g. banks after
        # the Net Interest Income fallback removal); treat as 0 here so the
        # ticker degrades to missing-coverage instead of a Series-minus-None crash
        _ie = interest_expense.fillna(0) if isinstance(interest_expense, pd.Series) else 0
        # Avoid division by zero - replace inf with NaN before operating
        pretax = ebit - _ie
        tax_rate = tax_expense / pretax.where(pretax > 0)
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
    income_data['common_income'] = common
    income_data['litigation_skips'] = {}
    income_data['one_off_gains'] = _one_off_gains(income_statement, income_data['litigation_skips'])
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
    for field in ('revenue', 'ebit', 'net_income', 'interest_expense', 'common_income'):
        income_data[field + '_latest'] = latest_value(income_data[field])
    if latest_value(common) is None and common is not net_income:
        missing_critical_rows.append('common_income')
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
    depreciation = _get_row_safe(cash_flow_statement, [
        'Depreciation And Amortization', 'Depreciation',
        'Depreciation Amortization Depletion'], None)
    capex = _get_row_safe(cash_flow_statement, ['Capital Expenditure', 'Capital Expenditures'], None)
    if capex is not None:
        capex = capex.abs()
    operating = _get_row_safe(cash_flow_statement, [
        'Operating Cash Flow', 'Cash Flow From Continuing Operating Activities',
        'Net Cash Provided By Operating Activities'], None)
    fcf = operating - capex if operating is not None and capex is not None else None
    inputs = dict(capex=capex, operating_cash_flow=operating, depreciation=depreciation)
    result = dict(inputs, free_cash_flow=fcf, missing_critical_rows=[
        key for key, series in inputs.items() if latest_value(series) is None])
    for key, series in [('capex', capex), ('fcf', fcf), ('depreciation', depreciation)]:
        current = latest_value(series)
        result[key + '_latest'] = current
        if key == 'fcf':
            # The same window everywhere: some markets only ever supply about five years.
            recent = series.tail(5).dropna() if series is not None else []
            result['fcf_avg'] = float(recent.mean()) if len(recent) else None
        else:
            result[key + '_avg'] = series.mean() if current is not None else None
    return result


def net_income_expected(cash_flow_statement, years_projection=10, decay_rate=0.8, income_statement=None,
                        normal_earnings=None, one_off_gains=None):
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
    - normal_earnings: the runner's common earnings basis for projections.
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
        # Risk classification and displayed history remain as reported.
        if one_off_gains is not None:
            net_income_clean = net_income_clean - one_off_gains.reindex(net_income_clean.index, fill_value=0.)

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

            normalized = net_income_average if normal_earnings is None else normal_earnings
            # PROJECTION STRATEGY based on earnings classification
            if classification in (EarningsClassification.CYCLICAL, EarningsClassification.TURNAROUND):
                # CYCLICAL/TURNAROUND: Use normalized (average) earnings instead of
                # linear extrapolation. Cyclical companies mean-revert; extrapolating
                # a bad year forward is the #1 cause of absurd projections (PAH3.DE bug).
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
                normalized = max(0, normalized)
                expected_net_income = [normalized] * years_projection
                projection_method = 'normalized'
                print(f"    [Distressed] Using flat normalized earnings: {normalized:.0f}")

            elif r_squared is not None and r_squared < 0.3:
                # POOR FIT: Regression doesn't explain the data well.
                # Fall back to normalized earnings with capped growth.
                modest_growth = max(0, min(net_income_average_growth, 0.05))
                expected_net_income = [
                    normalized * ((1 + modest_growth) ** (i + 1))
                    for i in range(years_projection)
                ]
                projection_method = 'normalized'
                print(f"    [Low R²={r_squared:.2f}] Using normalized earnings instead of regression")

            else:
                # STEADY: Linear regression is appropriate
                if normal_earnings is None:
                    expected_net_income = model.predict([[len(y) + i] for i in range(years_projection)])
                else:
                    # Use a rate: the fitted dollar slope includes non-common earnings.
                    slope = max(0, normal_earnings) * net_income_average_growth
                    expected_net_income = normal_earnings + slope * np.arange(1, years_projection + 1)
                projection_method = 'regression'

            # FLOOR: No projected net income below zero for valuation purposes.
            # A company can't have negative market cap. Negative projections from
            # extrapolation are the model breaking, not reality.
            expected_net_income = [max(0, float(x)) for x in expected_net_income]

        elif len(net_income_clean) == 1:
            net_income_average = float(net_income_clean.values[0])
            net_income_average_growth = 0
            expected_net_income = [max(0, net_income_average if normal_earnings is None else normal_earnings)] * years_projection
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


def get_owners_earnings(income_statement, cash_flow_statement, cash_data=None):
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
    cf = cash_data if cash_data is not None else cash_flow_data_dic(cash_flow_statement)
    net_income = _get_row_safe(cash_flow_statement, [
        'Net Income', 'Net Income From Continuing Operations',
        'Net Income From Continuing Operation Net Minority Interest'], None)
    depreciation, capex = cf['depreciation'], cf['capex']
    avg_capex = cf['capex_avg']
    owners = None
    if net_income is not None and depreciation is not None and avg_capex is not None:
        owners = net_income + depreciation - avg_capex
    latest = latest_value(owners)
    return dict(net_income=net_income, depreciation=depreciation, capex=capex,
                avg_capex=avg_capex, owners_earnings=owners, owners_earnings_latest=latest,
                owners_earnings_avg=owners.mean() if latest is not None else None)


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
    assets = _get_row_safe(balance_sheet_statements, ['Total Assets'], None)
    cash = _get_row_safe(balance_sheet_statements, [
        'Cash And Cash Equivalents', 'Cash And Cash Equivalents And Short Term Investments',
        'Cash'], None)
    liabilities = _get_row_safe(balance_sheet_statements, [
        'Current Liabilities', 'Total Current Liabilities'], None)
    current_debt = _get_row_safe(balance_sheet_statements, [
        'Current Debt', 'Current Debt And Capital Lease Obligation', 'Short Term Debt'], None)
    nibcl = None
    if liabilities is not None and current_debt is not None:
        nibcl = liabilities - current_debt
    capital = None
    if assets is not None and cash is not None and nibcl is not None:
        capital = assets - cash - nibcl
    latest = latest_value(capital)
    return dict(total_assets=assets, cash=cash, nibcl=nibcl, invested_capital=capital,
                invested_capital_latest=latest,
                invested_capital_avg=capital.mean() if latest is not None else None)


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
        
        shares = ticker_info.get('shares')
        if pd.notna(shares) and shares > 0:
            return shares
        # The quoted class alone can undercount a multi-class company.
        estimates = (ticker_info.get('impliedSharesOutstanding'), ticker_info.get('sharesOutstanding'))
        return max((n for n in estimates if pd.notna(n) and n > 0), default=0)
    except Exception:
        return 0
