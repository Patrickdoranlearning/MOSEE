"""
MOSEE Capitulation Metrics — how far the PRICE has fallen, and how the current
valuation compares with the company's own history.

This module is the price-derived half of the Quality Capitulation screen. It is
deliberately separate from MOSEE/scoring/business_quality.py, which is bound by a
price-free contract that must never be weakened. Nothing here may be imported
into that module.

THE CURRENCY CONTRACT (read before touching anything)
    MOSEE holds two currency spaces inside one metrics dict:

      TRADING space   price_history_monthly — built from stock_data['Close'],
                      minor units already normalised (GBp -> GBP), but NEVER
                      FX-converted.
      USD space       every statement series, market_cap, current_price — all
                      multiplied by a single reporting_to_usd_rate.

    Mixing them silently is the Market-MoS bug (a ratio with one side in pence
    and the other in dollars). The rules this module obeys:

    1. PRICE-ONLY RATIOS (drawdown, range position, equity-value decline) are
       computed entirely within the price series, or as a ratio of two market
       caps built the same way on both sides. The currency cancels exactly. The
       "current" side must come from the price series itself — NEVER from
       metrics['current_price'], which is USD.

    2. THE HISTORIC MULTIPLE BAND un-converts the statements rather than
       converting the prices. Dividing by reporting_to_usd_rate is the exact
       inverse of the upstream conversion: it needs no historical FX series,
       fabricates nothing, and is FX-invariant by construction. It is valid only
       when trading currency == reporting currency; otherwise the band is None
       with reason 'currency_mismatch_no_historical_fx'. MOSEE has no historical
       FX series and will not invent one.

    Why un-convert instead of letting a constant cancel: cancellation works for
    ratios and products but NOT for sums, and enterprise value is a sum
    (market cap + net debt). Leaving prices in trading currency and debt in USD
    puts the two terms of that sum in different spaces — for a JPY ticker the
    equity term would be mis-scaled against the debt term by ~150x.

    NOTE ON SHARE COUNTS: convert_dataframe_to_usd used to multiply EVERY numeric
    row of a statement frame, including the share-count row, which left
    historical_shares_outstanding FX-scaled for non-USD reporters. That was
    harmless only to trend-based consumers, where a constant factor cancels. It is
    now fixed at source (_NON_MONETARY_ROWS), so share counts arrive AS REPORTED
    and must NOT be un-converted here — only the monetary statement series are.

MEASUREMENT CAVEATS, published rather than hidden
    - Highs are the highest MONTHLY CLOSE in the window, not an intraday or
      intra-month peak, so drawdowns are systematically slightly understated.
    - Statement years carry only a year, not a fiscal-year-end month, so a
      statement is aligned to the last monthly close within its calendar year.
      Non-December fiscal year-ends are approximate by that much.
    - Every window figure is returned WITH the span it was actually measured
      over. A drawdown without its window is not a number, it is an anecdote.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple
import math


# A band needs enough paired observations to be a band rather than a coincidence.
MIN_YEARS_FOR_MULTIPLE_BAND = 4
# Monthly points required before a drawdown is meaningful.
MIN_MONTHS_FOR_DRAWDOWN = 12

CURRENCY_MISMATCH_REASON = "currency_mismatch_no_historical_fx"


@dataclass
class CapitulationMetrics:
    """Price-side capitulation evidence. None means unknown, never zero."""
    drawdown_from_high: Optional[float] = None        # 0.62 == 62% below the high
    window_years: Optional[float] = None
    high_price: Optional[float] = None
    high_date: Optional[str] = None
    last_price: Optional[float] = None
    price_range_position: Optional[float] = None      # 0 == at window low, 1 == at high
    months_since_peak: Optional[int] = None

    equity_value_decline: Optional[float] = None      # 0.65 == market cap 65% below peak

    historic_pe_median: Optional[float] = None
    historic_pe_current: Optional[float] = None
    historic_pe_discount: Optional[float] = None      # 0.40 == 40% below its own median
    historic_ev_ebit_median: Optional[float] = None
    historic_ev_ebit_current: Optional[float] = None
    historic_ev_ebit_discount: Optional[float] = None
    band_years_used: int = 0
    band_unavailable_reason: Optional[str] = None

    notes: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "drawdown_from_high": self.drawdown_from_high,
            "window_years": self.window_years,
            "high_price": self.high_price,
            "high_date": self.high_date,
            "last_price": self.last_price,
            "price_range_position": self.price_range_position,
            "months_since_peak": self.months_since_peak,
            "equity_value_decline": self.equity_value_decline,
            "historic_pe_median": self.historic_pe_median,
            "historic_pe_current": self.historic_pe_current,
            "historic_pe_discount": self.historic_pe_discount,
            "historic_ev_ebit_median": self.historic_ev_ebit_median,
            "historic_ev_ebit_current": self.historic_ev_ebit_current,
            "historic_ev_ebit_discount": self.historic_ev_ebit_discount,
            "band_years_used": self.band_years_used,
            "band_unavailable_reason": self.band_unavailable_reason,
            "notes": list(self.notes),
        }


# --- helpers ----------------------------------------------------------------

def _finite(value) -> bool:
    if value is None or isinstance(value, bool):
        return False
    try:
        f = float(value)
    except (TypeError, ValueError):
        return False
    return math.isfinite(f)


def _clean_price_series(price_history_monthly) -> List[Tuple[str, float]]:
    """
    [{'date': 'YYYY-MM', 'price': float}, ...] -> sorted [(date, price)] with
    non-finite and non-positive prices dropped. A zero or negative close is bad
    data, not a real quote.
    """
    out: List[Tuple[str, float]] = []
    if not isinstance(price_history_monthly, (list, tuple)):
        return out
    for row in price_history_monthly:
        if not isinstance(row, dict):
            continue
        date, price = row.get("date"), row.get("price")
        if not isinstance(date, str) or not _finite(price) or float(price) <= 0:
            continue
        out.append((date, float(price)))
    out.sort(key=lambda p: p[0])
    return out


def _months_between(earlier: str, later: str) -> Optional[int]:
    """Whole months between two 'YYYY-MM' strings."""
    try:
        ey, em = int(earlier[:4]), int(earlier[5:7])
        ly, lm = int(later[:4]), int(later[5:7])
    except (ValueError, IndexError, TypeError):
        return None
    return (ly - ey) * 12 + (lm - em)


def _median(values: List[float]) -> Optional[float]:
    vals = sorted(v for v in values if _finite(v))
    if not vals:
        return None
    n = len(vals)
    mid = n // 2
    return float(vals[mid]) if n % 2 else float((vals[mid - 1] + vals[mid]) / 2.0)


def _yearly_map(rows) -> Dict[int, float]:
    """[{'year','value'}] -> {year: value}, dropping non-finite entries."""
    out: Dict[int, float] = {}
    if not isinstance(rows, (list, tuple)):
        return out
    for row in rows:
        if not isinstance(row, dict):
            continue
        year, val = row.get("year"), row.get("value")
        if year is None or not _finite(val):
            continue
        try:
            out[int(year)] = float(val)
        except (TypeError, ValueError):
            continue
    return out


def _last_close_in_year(prices: List[Tuple[str, float]], year: int) -> Optional[float]:
    """
    The last monthly close within a calendar year — the statement/price alignment
    rule. MOSEE's yearly blocks carry no fiscal-year-end month, so this is exact
    for December year-ends and approximate (by up to a year) for others.
    """
    candidates = [p for d, p in prices if d[:4] == str(year)]
    return candidates[-1] if candidates else None


# --- price-only measures (FX cancels exactly) -------------------------------

def drawdown_from_high(price_history_monthly) -> Tuple[Optional[float], Optional[Dict[str, Any]]]:
    """
    How far below its highest monthly close the price now sits.

    Returns (drawdown, detail) where drawdown is a positive fraction (0.62 == 62%
    below the high) and detail carries the high, its date, the last price, the
    window span in years, months since the peak, and the position within the
    window's price range.

    PRICE-ONLY: both sides come from the same series, so the trading currency
    cancels and no FX rate is involved or needed.
    """
    prices = _clean_price_series(price_history_monthly)
    if len(prices) < MIN_MONTHS_FOR_DRAWDOWN:
        return None, None

    last_date, last_price = prices[-1]
    # The LAST date the price traded at its maximum, not the first. "Months since
    # peak" should measure how long the price has been off its high — a stock that
    # sat at 100 for a year and then fell peaked at the END of that year, not the
    # beginning. max() returns the first occurrence, so scan in reverse.
    high_price = max(p for _, p in prices)
    high_date = max(d for d, p in prices if p == high_price)
    low_price = min(p for _, p in prices)

    if high_price <= 0:
        return None, None

    drawdown = 1.0 - (last_price / high_price)
    span_months = _months_between(prices[0][0], last_date)
    window_years = round(span_months / 12.0, 1) if span_months else None

    spread = high_price - low_price
    range_position = ((last_price - low_price) / spread) if spread > 0 else None

    return float(drawdown), {
        "high_price": high_price,
        "high_date": high_date,
        "last_price": last_price,
        "low_price": low_price,
        "window_years": window_years,
        "months_since_peak": _months_between(high_date, last_date),
        "price_range_position": range_position,
    }


def equity_value_decline(price_history_monthly, historical_shares_outstanding) -> Optional[float]:
    """
    The equity leg of the Earnings Recovery Gap: how far market capitalisation has
    fallen from its peak, accounting for share-count changes.

    Both sides are built the same way — price from the series, shares from the
    yearly block — so the trading currency AND the share-count FX scaling cancel
    exactly. This is why the current side must NOT come from metrics['market_cap']
    (USD): that would put one side of the ratio in a different space.

    Falls back to a pure price decline when share history is unavailable, noting
    that buybacks/issuance are then unaccounted for.
    """
    prices = _clean_price_series(price_history_monthly)
    if len(prices) < MIN_MONTHS_FOR_DRAWDOWN:
        return None

    shares = _yearly_map(historical_shares_outstanding)
    last_date, last_price = prices[-1]
    high_price = max(p for _, p in prices)
    high_date = max(d for d, p in prices if p == high_price)

    if not shares:
        return float(1.0 - (last_price / high_price)) if high_price > 0 else None

    def _shares_for(date_str: str) -> Optional[float]:
        try:
            year = int(date_str[:4])
        except (ValueError, TypeError):
            return None
        if year in shares:
            return shares[year]
        # Nearest available year — share counts move slowly; the nearest is a far
        # better estimate than dropping the observation.
        nearest = min(shares.keys(), key=lambda y: abs(y - year))
        return shares[nearest]

    peak_shares = _shares_for(high_date)
    last_shares = _shares_for(last_date)
    if not _finite(peak_shares) or not _finite(last_shares) or peak_shares <= 0 or last_shares <= 0:
        return float(1.0 - (last_price / high_price)) if high_price > 0 else None

    peak_cap = high_price * peak_shares
    last_cap = last_price * last_shares
    if peak_cap <= 0:
        return None
    return float(1.0 - (last_cap / peak_cap))


# --- the historic multiple band (un-converts the statements) ----------------

def historic_multiple_band(price_history_monthly,
                           historical_shares_outstanding,
                           income_statement: Optional[Dict[str, Any]],
                           balance_sheet: Optional[Dict[str, Any]],
                           reporting_to_usd_rate: Optional[float],
                           stock_currency: Optional[str],
                           reporting_currency: Optional[str]) -> Dict[str, Any]:
    """
    The company's own valuation history: median P/E and EV/EBIT across the years
    where a price and a statement can be paired, plus today's multiples and the
    discount to those medians.

    Implements rule 2 of the currency contract: statement series and share counts
    are divided by reporting_to_usd_rate (the exact inverse of the upstream
    conversion), putting everything in reporting currency alongside the untouched
    price series. Valid only when trading currency == reporting currency.

    EV is a SUM (market cap + total debt - cash), which is exactly why both the
    debt and the cash series are required as per-year series. A year missing
    either is dropped from the EV band rather than backfilled from a current
    scalar — reusing today's cash for a past year is silently wrong precisely
    when cash is moving, which is the capitulation case.

    Returns a dict with the band values and, on failure, an explicit reason.
    Never raises.
    """
    out: Dict[str, Any] = {
        "pe_median": None, "pe_current": None, "pe_discount": None,
        "ev_ebit_median": None, "ev_ebit_current": None, "ev_ebit_discount": None,
        "years_used": 0, "reason": None, "notes": [],
    }

    # --- currency gate ---
    if not stock_currency or not reporting_currency:
        out["reason"] = "currency_unknown"
        return out
    if str(stock_currency).upper() != str(reporting_currency).upper():
        out["reason"] = CURRENCY_MISMATCH_REASON
        out["notes"].append(
            f"trades in {stock_currency}, reports in {reporting_currency}; MOSEE has no "
            f"historical FX series and will not approximate one with a current rate"
        )
        return out

    rate = reporting_to_usd_rate
    if not _finite(rate) or float(rate) <= 0:
        out["reason"] = "reporting_rate_unavailable"
        return out
    rate = float(rate)

    prices = _clean_price_series(price_history_monthly)
    if len(prices) < MIN_MONTHS_FOR_DRAWDOWN:
        out["reason"] = "insufficient_price_history"
        return out

    inc = income_statement or {}
    bs = balance_sheet or {}
    # Un-convert: exact inverse of the single uniform upstream multiplication.
    net_income = {y: v / rate for y, v in _yearly_map(inc.get("net_income")).items()}
    ebit = {y: v / rate for y, v in _yearly_map(inc.get("ebit")).items()}
    debt = {y: v / rate for y, v in _yearly_map(bs.get("total_debt")).items()}
    liquid = bs.get("cash_and_investments", bs.get("cash_and_equivalents"))
    cash = {y: v / rate for y, v in _yearly_map(liquid).items()}
    # Share counts are NOT divided by the rate. They are counts, not amounts of
    # money, and convert_dataframe_to_usd exempts them from FX multiplication
    # (_NON_MONETARY_ROWS), so they already arrive as reported. Dividing them here
    # would double-correct and put the EV sum's equity term back into a different
    # space from its debt term — the exact bug this module exists to prevent.
    shares = _yearly_map(historical_shares_outstanding)

    if not shares:
        out["reason"] = "no_share_history"
        return out

    # --- historical P/E ---
    pe_values: List[float] = []
    years_paired = 0
    for year, ni in sorted(net_income.items()):
        if year not in shares or ni <= 0:
            continue  # a loss year has no meaningful P/E; excluded, not zeroed
        price = _last_close_in_year(prices, year)
        if price is None or shares[year] <= 0:
            continue
        cap = price * shares[year]
        pe_values.append(cap / ni)
        years_paired += 1

    # --- historical EV/EBIT (a SUM — needs both debt and cash per year) ---
    ev_values: List[float] = []
    ev_years_dropped = 0
    for year, e in sorted(ebit.items()):
        if e <= 0 or year not in shares:
            continue
        if year not in debt or year not in cash:
            ev_years_dropped += 1
            continue
        price = _last_close_in_year(prices, year)
        if price is None or shares[year] <= 0:
            continue
        ev = (price * shares[year]) + debt[year] - cash[year]
        if ev <= 0:
            continue  # net-cash company: EV/EBIT is not interpretable
        ev_values.append(ev / e)

    if ev_years_dropped:
        out["notes"].append(
            f"{ev_years_dropped} year(s) dropped from the EV band — debt or cash row absent "
            f"(never backfilled from a current scalar)"
        )

    out["years_used"] = max(len(pe_values), len(ev_values))
    if out["years_used"] < MIN_YEARS_FOR_MULTIPLE_BAND:
        out["reason"] = "insufficient_paired_years"
        return out

    # --- today's multiples, built the SAME way so they are comparable ---
    last_date, last_price = prices[-1]
    latest_year = max(shares.keys())
    latest_shares = shares[latest_year]
    current_cap = last_price * latest_shares

    if len(pe_values) >= MIN_YEARS_FOR_MULTIPLE_BAND:
        out["pe_median"] = _median(pe_values)
        latest_ni_year = max((y for y, v in net_income.items() if v > 0), default=None)
        if latest_ni_year is not None and net_income[latest_ni_year] > 0:
            out["pe_current"] = current_cap / net_income[latest_ni_year]
        if _finite(out["pe_median"]) and _finite(out["pe_current"]) and out["pe_median"] > 0:
            out["pe_discount"] = 1.0 - (out["pe_current"] / out["pe_median"])

    if len(ev_values) >= MIN_YEARS_FOR_MULTIPLE_BAND:
        out["ev_ebit_median"] = _median(ev_values)
        latest_ebit_year = max((y for y, v in ebit.items() if v > 0), default=None)
        # Debt and cash come from the LATEST balance sheet, not from whichever old
        # year happened to have positive EBIT. In a capitulation the company has
        # usually burned cash and raised debt since then, so pairing today's market
        # cap with a stale net-debt figure understates enterprise value and
        # overstates the discount.
        debt_year = max(debt.keys(), default=None)
        cash_year = max(cash.keys(), default=None)
        if (latest_ebit_year is not None and debt_year is not None
                and cash_year is not None and ebit[latest_ebit_year] > 0):
            current_ev = current_cap + debt[debt_year] - cash[cash_year]
            if current_ev > 0:
                out["ev_ebit_current"] = current_ev / ebit[latest_ebit_year]
            if latest_ebit_year != debt_year:
                out["notes"].append(
                    f"current EV/EBIT pairs today's balance sheet ({debt_year}) with the last "
                    f"positive-EBIT year ({latest_ebit_year}) — the company is not currently "
                    f"earning, so the multiple is a basis mix")
        if (_finite(out["ev_ebit_median"]) and _finite(out["ev_ebit_current"])
                and out["ev_ebit_median"] > 0):
            out["ev_ebit_discount"] = 1.0 - (out["ev_ebit_current"] / out["ev_ebit_median"])

    return out


def calculate_capitulation_metrics(metrics: Optional[Dict[str, Any]]) -> CapitulationMetrics:
    """
    Assemble the full capitulation picture from an all_metrics dict.

    Reads: price_history_monthly, historical_shares_outstanding,
    financial_statements, stock_currency, reporting_currency,
    reporting_to_usd_rate. Reads NOTHING from metrics['current_price'] or
    metrics['market_cap'] — both are USD and would break the currency contract.
    """
    result = CapitulationMetrics()
    m = metrics or {}

    prices = m.get("price_history_monthly")
    shares = m.get("historical_shares_outstanding")

    drawdown, detail = drawdown_from_high(prices)
    if drawdown is not None and detail:
        result.drawdown_from_high = drawdown
        result.window_years = detail.get("window_years")
        result.high_price = detail.get("high_price")
        result.high_date = detail.get("high_date")
        result.last_price = detail.get("last_price")
        result.price_range_position = detail.get("price_range_position")
        result.months_since_peak = detail.get("months_since_peak")
    else:
        result.notes.append("insufficient monthly price history for a drawdown measure")

    result.equity_value_decline = equity_value_decline(prices, shares)

    fs = m.get("financial_statements") if isinstance(m.get("financial_statements"), dict) else {}
    from MOSEE.sectors import outside_model
    if outside_model(m):
        result.band_unavailable_reason = "sector not modelled"
        return result

    band = historic_multiple_band(
        prices, shares,
        fs.get("income_statement"), fs.get("balance_sheet"),
        m.get("reporting_to_usd_rate"), m.get("stock_currency"), m.get("reporting_currency"),
    )
    result.historic_pe_median = band.get("pe_median")
    result.historic_pe_current = band.get("pe_current")
    result.historic_pe_discount = band.get("pe_discount")
    result.historic_ev_ebit_median = band.get("ev_ebit_median")
    result.historic_ev_ebit_current = band.get("ev_ebit_current")
    result.historic_ev_ebit_discount = band.get("ev_ebit_discount")
    result.band_years_used = band.get("years_used", 0)
    result.band_unavailable_reason = band.get("reason")
    result.notes.extend(band.get("notes", []))

    return result
