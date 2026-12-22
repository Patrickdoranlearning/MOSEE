"""
SEC EDGAR Company Facts API — Extended Historical Financial Data

Yahoo Finance (yfinance) only returns 4 years of annual financial statements.
This module supplements that with 10-20 years of historical data from SEC EDGAR,
which is free, requires no API key, and is authoritative (direct from SEC filings).

Data flow:
1. Resolve ticker -> CIK via SEC's company_tickers.json
2. Fetch company facts from data.sec.gov/api/xbrl/companyfacts/
3. Extract annual (10-K) financial data, deduplicating by fiscal year
4. Return DataFrames in the same format as yfinance (rows=items, cols=dates)

Limitations:
- US-listed companies only (SEC filings)
- XBRL taxonomy changes mean some fields use different names pre-2018
- Rate limit: SEC asks for max 10 requests/second with proper User-Agent
"""

import time
import json
import urllib.request
import urllib.error
from datetime import datetime, timedelta
from typing import Dict, Optional, Tuple
import pandas as pd
import numpy as np

# Cache for CIK lookups and company facts
_cik_cache: Dict[str, Optional[int]] = {}
_facts_cache: Dict[str, Tuple[dict, float]] = {}  # ticker -> (data, timestamp)
_ticker_map: Optional[Dict[str, int]] = None
_ticker_map_loaded_at: float = 0

# SEC requires a descriptive User-Agent
_USER_AGENT = "MOSEE StockAnalysis contact@mosee.dev"
_CACHE_TTL = 3600  # 1 hour cache for company facts
_TICKER_MAP_TTL = 86400  # 24 hour cache for ticker-to-CIK map

# Rate limiting: SEC allows 10 req/sec, we'll be conservative
_last_request_time = 0
_MIN_REQUEST_INTERVAL = 0.15  # 150ms between requests


def _rate_limited_get(url: str) -> Optional[bytes]:
    """Make a rate-limited GET request to SEC EDGAR."""
    global _last_request_time

    elapsed = time.time() - _last_request_time
    if elapsed < _MIN_REQUEST_INTERVAL:
        time.sleep(_MIN_REQUEST_INTERVAL - elapsed)

    req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})

    try:
        _last_request_time = time.time()
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.read()
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        if e.code == 429:
            print(f"  [SEC EDGAR] Rate limited, waiting 2s...")
            time.sleep(2)
            _last_request_time = time.time()
            with urllib.request.urlopen(req, timeout=15) as resp:
                return resp.read()
        print(f"  [SEC EDGAR] HTTP {e.code} for {url}")
        return None
    except Exception as e:
        print(f"  [SEC EDGAR] Request failed: {e}")
        return None


def _load_ticker_map() -> Dict[str, int]:
    """Load the SEC ticker-to-CIK mapping (cached for 24h)."""
    global _ticker_map, _ticker_map_loaded_at

    if _ticker_map is not None and (time.time() - _ticker_map_loaded_at) < _TICKER_MAP_TTL:
        return _ticker_map

    data = _rate_limited_get("https://www.sec.gov/files/company_tickers.json")
    if data is None:
        _ticker_map = {}
        return _ticker_map

    parsed = json.loads(data)
    _ticker_map = {}
    for entry in parsed.values():
        ticker = entry.get("ticker", "").upper()
        cik = entry.get("cik_str")
        if ticker and cik:
            _ticker_map[ticker] = int(cik)

    _ticker_map_loaded_at = time.time()
    return _ticker_map


def resolve_cik(ticker: str) -> Optional[int]:
    """Resolve a stock ticker to its SEC CIK number."""
    ticker_upper = ticker.upper().replace(".", "-")  # SEC uses hyphens (BRK-B not BRK.B)

    if ticker_upper in _cik_cache:
        return _cik_cache[ticker_upper]

    ticker_map = _load_ticker_map()
    cik = ticker_map.get(ticker_upper)

    # Also try without the hyphen variant
    if cik is None and "-" in ticker_upper:
        cik = ticker_map.get(ticker_upper.replace("-", ""))

    _cik_cache[ticker_upper] = cik
    return cik


def get_company_facts(ticker: str) -> Optional[dict]:
    """
    Fetch all XBRL facts for a company from SEC EDGAR.

    Returns the full companyfacts JSON or None if not available.
    """
    # Check cache
    if ticker in _facts_cache:
        data, ts = _facts_cache[ticker]
        if (time.time() - ts) < _CACHE_TTL:
            return data

    cik = resolve_cik(ticker)
    if cik is None:
        # Non-US / unresolvable ticker — never cached, never retried (correct:
        # the CIK map is authoritative, a None here is a real "not US-listed").
        return None

    url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
    raw = _rate_limited_get(url)
    if raw is None:
        # Transient fetch failure — do NOT cache, so a later attempt can retry.
        return None

    data = json.loads(raw)
    # Only successful, non-empty facts are cached.
    _facts_cache[ticker] = (data, time.time())
    return data


# ============================================================================
# XBRL field mappings — maps yfinance row names to SEC EDGAR XBRL concepts
# Some concepts changed names over the years, so we try multiple.
# ============================================================================

# Income statement fields
_GAIN_FIELDS = {
    "Net Income Discontinuous Operations": [
        "IncomeLossFromDiscontinuedOperationsNetOfTaxAttributableToReportingEntity",
        "IncomeLossFromDiscontinuedOperationsNetOfTax",
    ],
    "Extraordinary Item Net Of Tax": ["ExtraordinaryItemNetOfTax"],
    "Gain On Sale Of Business": ["GainLossOnSaleOfBusiness"],
    "Gain On Sale Of Ppe": ["GainLossOnSaleOfPropertyPlantEquipment", "GainLossOnDispositionOfProperty"],
    "Gain On Sale Of Assets": ["GainLossOnDispositionOfAssets", "GainLossOnDispositionOfAssets1"],
    "Gain On Litigation Settlement": ["GainLossRelatedToLitigationSettlement"],
    "Business Interruption Insurance Gain": ["GainOnBusinessInterruptionInsuranceRecovery"],
    "Pretax Income": [
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
    ],
}

_INCOME_STMT_FIELDS = {
    "Total Revenue": [
        "RevenueFromContractWithCustomerExcludingAssessedTax",  # ASC 606 (2018+)
        "Revenues",
        "SalesRevenueNet",
        "SalesRevenueGoodsNet",
        "RevenueFromContractWithCustomerIncludingAssessedTax",
    ],
    "Gross Profit": ["GrossProfit"],
    "EBIT": [
        "OperatingIncomeLoss",
    ],
    "Operating Income": [
        "OperatingIncomeLoss",
    ],
    "Net Income": [
        "NetIncomeLoss",
        "NetIncomeLossAvailableToCommonStockholdersBasic",
    ],
    "Net Income Common Stockholders": [
        "NetIncomeLossAvailableToCommonStockholdersBasic",
    ],
    "Interest Expense": [
        "InterestExpense",
        "InterestExpenseDebt",
    ],
    "Tax Provision": [
        "IncomeTaxExpenseBenefit",
    ],
    "Basic EPS": [
        "EarningsPerShareBasic",
    ],
    "Diluted EPS": [
        "EarningsPerShareDiluted",
    ],
}

# Balance sheet fields
_BALANCE_SHEET_FIELDS = {
    "Cash And Cash Equivalents": [
        "CashAndCashEquivalentsAtCarryingValue",
    ],
    "Cash And Cash Equivalents And Short Term Investments": [
        "CashCashEquivalentsAndShortTermInvestments",
    ],
    "Current Assets": [
        "AssetsCurrent",
    ],
    "Current Liabilities": [
        "LiabilitiesCurrent",
    ],
    "Total Assets": [
        "Assets",
    ],
    "Total Liabilities Net Minority Interest": [
        "Liabilities",
    ],
    "Goodwill And Other Intangible Assets": [
        "IntangibleAssetsNetIncludingGoodwill",
        "Goodwill",
    ],
    "Stockholders Equity": [
        "StockholdersEquity",
        "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
    ],
    # Neither long-term debt (including its current portion) nor one
    # short-term borrowing category establishes total debt.
    "Long Term Debt": ["LongTermDebtNoncurrent"],
    "Current Debt": ["DebtCurrent"],
    "Inventory": [
        "InventoryNet",
        "InventoryFinishedGoodsAndWorkInProcess",
    ],
    "Accounts Receivable": [
        "AccountsReceivableNetCurrent",
        "AccountsReceivableNet",
    ],
    "Net PPE": [
        "PropertyPlantAndEquipmentNet",
    ],
    "Accounts Payable": [
        "AccountsPayableCurrent",
        "AccountsPayable",
    ],
    "Common Stock Shares Outstanding": [
        "CommonStockSharesOutstanding",
        "EntityCommonStockSharesOutstanding",
    ],
}

# Cash flow fields
_CASH_FLOW_FIELDS = {
    "Net Income From Continuing Operations": [
        "NetIncomeLoss",
    ],
    "Net Income": [
        "NetIncomeLoss",
    ],
    "Depreciation And Amortization": [
        "DepreciationDepletionAndAmortization",
        "DepreciationAmortizationAndAccretionNet",
        "Depreciation",
    ],
    # PPE alone can understate total capex, including the historical average
    # used by owner earnings. Keep these out of total capex in every year.
    "Purchase Of PPE": [
        "PaymentsToAcquirePropertyPlantAndEquipment",
        "PaymentsToAcquireProductiveAssets",
    ],
    "Operating Cash Flow": [
        "NetCashProvidedByOperatingActivities",
    ],
    "Cash Dividends Paid": [
        "PaymentsOfDividends",
        "PaymentsOfDividendsCommonStock",
    ],
    "Repurchase Of Capital Stock": [
        "PaymentsForRepurchaseOfCommonStock",
        "StockRepurchasedAndRetiredDuringPeriodValue",
    ],
    "Issuance Of Capital Stock": [
        "ProceedsFromIssuanceOfCommonStock",
        "ProceedsFromStockOptionsExercised",
    ],
}


def _extract_annual_series(
    facts: dict,
    xbrl_concepts: list,
    unit_type: str = "USD",
    require_full_year: bool = True,
    strict_annual: bool = False,
) -> Dict[str, float]:
    """
    Extract annual (10-K) values for a given XBRL concept.

    Args:
        facts: The 'us-gaap' facts dict from companyfacts
        xbrl_concepts: List of XBRL concept names to try (first match wins)
        unit_type: 'USD', 'USD/shares', or 'shares'
        require_full_year: Prefer entries spanning >= 300 days.
        strict_annual: Reject undated and partial periods even without a full-year alternative.

    Returns:
        Dict mapping fiscal year end date string (YYYY-MM-DD) to value
    """
    for concept in xbrl_concepts:
        concept_data = facts.get(concept, {})
        units = concept_data.get("units", {})

        # Try the requested unit type
        entries = units.get(unit_type, [])
        if not entries and unit_type == "USD":
            # Some fields might be in USD/shares
            entries = units.get("USD/shares", [])
        if not entries and unit_type == "shares":
            entries = units.get("shares", [])

        if not entries:
            continue

        # Filter to 10-K filings only
        annual = [e for e in entries if e.get("form") == "10-K"]
        if not annual:
            continue

        # Filter to full-year entries (not quarterly segments within 10-K)
        if require_full_year:
            filtered = []
            for entry in annual:
                if strict_annual and not entry.get("start"):
                    continue
                if "start" in entry:
                    start = datetime.strptime(entry["start"], "%Y-%m-%d")
                    end = datetime.strptime(entry["end"], "%Y-%m-%d")
                    if (end - start).days < 300:
                        continue
                filtered.append(entry)
            annual = filtered if strict_annual or filtered else annual

        # Deduplicate by end date — take the most recently filed version
        by_end: Dict[str, Tuple[str, float]] = {}
        for entry in annual:
            end_date = entry["end"]
            filed = entry.get("filed", "")
            val = entry["val"]
            if end_date not in by_end or filed > by_end[end_date][0]:
                by_end[end_date] = (filed, val)

        if by_end:
            return {end: val for end, (_, val) in sorted(by_end.items())}

    return {}


def _fiscal_end(date):
    # A 52/53-week December close can land in the first week of January.
    # Align it before annual deduplication (e.g. FLO Jan 2 and Dec 31).
    if date.month == 1 and date.day <= 7:
        return date - pd.Timedelta(days=date.day)
    return date


def annual_columns(frame):
    """Keep the last close whole, retaining real dates for cross-source checks."""
    if frame.empty:
        return frame
    frame = frame.sort_index(axis=1)
    years = pd.Index([_fiscal_end(d).year for d in frame.columns])
    return frame.loc[:, ~years.duplicated(keep="last")]


def _build_dataframe(
    facts: dict,
    field_mapping: Dict[str, list],
    min_years: int = 5,
    unit_overrides: Optional[Dict[str, str]] = None,
) -> pd.DataFrame:
    """
    Build a DataFrame from SEC EDGAR facts matching yfinance format.

    Returns DataFrame with:
    - Index: field names (matching yfinance row names)
    - Columns: datetime timestamps (fiscal year end dates)
    """
    if not facts:
        return pd.DataFrame()

    us_gaap = facts.get("facts", {}).get("us-gaap", {})
    if not us_gaap:
        return pd.DataFrame()

    all_dates = set()
    series_data = {}

    for yf_name, xbrl_concepts in field_mapping.items():
        unit = "USD"
        if unit_overrides and yf_name in unit_overrides:
            unit = unit_overrides[yf_name]
        elif "EPS" in yf_name:
            unit = "USD/shares"
        elif "Shares" in yf_name:
            unit = "shares"

        values = _extract_annual_series(us_gaap, xbrl_concepts, unit_type=unit)
        if values:
            series_data[yf_name] = values
            all_dates.update(values.keys())

    if not all_dates:
        return pd.DataFrame()

    # Convert date strings to datetime and sort
    sorted_dates = sorted(all_dates)
    datetime_cols = [pd.Timestamp(d) for d in sorted_dates]

    # Build the DataFrame: fields as rows, dates as columns
    rows = {}
    for field_name, values in series_data.items():
        row = []
        for d in sorted_dates:
            row.append(values.get(d, np.nan))
        rows[field_name] = row

    df = pd.DataFrame.from_dict(rows, orient="index", columns=datetime_cols)

    return annual_columns(df)


def get_extended_financials(ticker: str) -> Optional[Dict[str, pd.DataFrame]]:
    """
    Fetch extended historical financial statements from SEC EDGAR.

    Returns dict with keys matching yfinance format:
    - 'financials': income statement (rows=items, cols=dates)
    - 'balance_sheet': balance sheet
    - 'cashflow': cash flow statement

    Returns None if the ticker is not found in SEC (e.g., non-US stocks).
    """
    facts = get_company_facts(ticker)
    if facts is None:
        return None

    entity_name = facts.get("entityName", ticker)

    income_stmt = _build_dataframe(facts, _INCOME_STMT_FIELDS)
    # A quarterly gain in a 10-K must never become an annual deduction or add a close.
    us_gaap = facts.get("facts", {}).get("us-gaap", {})
    for label, concepts in _GAIN_FIELDS.items():
        values = {}
        for concept in reversed(concepts):
            values.update(_extract_annual_series(us_gaap, [concept], strict_annual=True))
        if values and not income_stmt.empty:
            income_stmt.loc[label] = [values.get(d.date().isoformat(), np.nan) for d in income_stmt.columns]
    balance_sheet = _build_dataframe(
        facts,
        _BALANCE_SHEET_FIELDS,
        unit_overrides={"Common Stock Shares Outstanding": "shares"},
    )
    # Keep the existing tangible-book fallback, but identify a goodwill-only
    # series so it cannot establish the change in total acquired intangibles.
    if ('Goodwill And Other Intangible Assets' in balance_sheet.index
            and not _extract_annual_series(us_gaap, ['IntangibleAssetsNetIncludingGoodwill'])):
        balance_sheet.attrs['goodwill_only'] = True
    cashflow = _build_dataframe(facts, _CASH_FLOW_FIELDS)

    # Make capital expenditure and dividends negative to match yfinance convention
    for field in ["Purchase Of PPE"]:
        if field in cashflow.index:
            cashflow.loc[field] = -cashflow.loc[field].abs()

    # Dividends paid should be negative (cash outflow)
    for field in ["Cash Dividends Paid"]:
        if field in cashflow.index:
            cashflow.loc[field] = -cashflow.loc[field].abs()

    # Stock repurchases should be negative (cash outflow)
    for field in ["Repurchase Of Capital Stock"]:
        if field in cashflow.index:
            cashflow.loc[field] = -cashflow.loc[field].abs()

    years_available = max(
        len(income_stmt.columns) if not income_stmt.empty else 0,
        len(balance_sheet.columns) if not balance_sheet.empty else 0,
        len(cashflow.columns) if not cashflow.empty else 0,
    )

    if years_available > 0:
        print(f"  [SEC EDGAR] {entity_name}: {years_available} years of historical data")

    return {
        "financials": income_stmt,
        "balance_sheet": balance_sheet,
        "cashflow": cashflow,
    }


def merge_with_yfinance(
    yf_data: Dict[str, pd.DataFrame],
    edgar_data: Dict[str, pd.DataFrame],
) -> Dict[str, pd.DataFrame]:
    """Keep the preferred close. Fill blanks only from a comparable period."""
    merged = {}
    for key in ("financials", "balance_sheet", "cashflow"):
        primary = annual_columns(yf_data.get(key, pd.DataFrame()))
        other = annual_columns(edgar_data.get(key, pd.DataFrame()))
        if primary.empty or other.empty:
            merged[key] = other if primary.empty else primary
            continue
        dates = {_fiscal_end(d).year: d for d in primary.columns}
        aligned = {}
        for end in other.columns:
            target = dates.get(_fiscal_end(end).year, end)
            if abs((target.date() - end.date()).days) <= 10:
                aligned[end] = target
        if aligned:
            other = other[list(aligned)].rename(columns=aligned)
            primary = primary.combine_first(other).sort_index(axis=1)
        merged[key] = primary
    return merged
