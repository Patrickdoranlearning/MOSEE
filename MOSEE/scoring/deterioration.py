"""
Is the business getting worse, judged against its own past?

Reads only the yearly accounts already in all_metrics['financial_statements']: never the
price, and never a rating. All years of a company are converted at one exchange rate, so a
falling currency does not look like falling sales.

Each sign needs BOTH of the last two years to be worse, so one bad year cannot raise it.
"Getting worse" needs two signs. Anything that cannot be tested is "unknown", never "ok".
"""
import math
from statistics import median
from typing import Any, Dict, List, Optional

from MOSEE.sectors import outside_model

RECENT_YEARS = 2
MIN_EARLIER_YEARS = 2  # so four years in a row is the least that can be tested
MAX_EARLIER_YEARS = 5
SIGNS_NEEDED = 2

SALES_FALL = 0.05        # over the two years together
MARGIN_POINTS = 0.02     # margins and returns must fall by this many points...
MARGIN_SHARE = 0.20      # ...and by this share of their usual level
RETURN_POINTS = 0.03
RETURN_SHARE = 0.25
DEBT_RISE = 1.0          # years of EBITDA added to net debt...
DEBT_LEVEL = 2.0         # ...and at least this many in both years
# Prices rise so fast here that sales in money can grow while the business shrinks.
HIGH_INFLATION = frozenset({'ARS', 'TRY', 'EGP', 'NGN', 'PKR', 'VES', 'LBP', 'IRR', 'GHS', 'ETB', 'ZWL'})
TAX_RATE = 0.25          # as calculate_roic_history

WORSE, OK, UNKNOWN = "worse", "ok", "unknown"


def _years(rows) -> Dict[int, float]:
    result = {}
    for row in rows if isinstance(rows, (list, tuple)) else ():
        try:
            year, value = int(row["year"]), float(row["value"])
        except (KeyError, TypeError, ValueError):
            continue
        if math.isfinite(value):
            result[year] = value
    return result


def _run(series: Dict[int, float], last_year: Optional[int]) -> List[int]:
    """The unbroken run of years ending at the latest accounts, oldest first."""
    year, run = last_year, []
    while year in series and len(run) < RECENT_YEARS + MAX_EARLIER_YEARS:
        run.append(year)
        year -= 1
    return run[::-1]


def _sign(name: str, status: str, detail: str) -> Dict[str, Any]:
    return {"name": name, "status": status, "detail": detail}


def _too_short(name: str, run: List[int]) -> Dict[str, Any]:
    need = RECENT_YEARS + MIN_EARLIER_YEARS
    return _sign(name, UNKNOWN, f"Needs {need} years in a row up to the latest accounts, has {len(run)}")


def _sales(sales: Dict[int, float], last_year, currency) -> Dict[str, Any]:
    name = "Sales"
    run = _run(sales, last_year)
    if len(run) < RECENT_YEARS + MIN_EARLIER_YEARS or min(sales[y] for y in run) <= 0:
        return _too_short(name, run)
    start, middle, last = (sales[y] for y in run[-3:])
    change = last / start - 1
    detail = f"{change:+.0%} from {run[-3]} to {run[-1]}"
    if last < middle < start and change <= -SALES_FALL:
        return _sign(name, WORSE, f"Fell two years in a row, {detail}")
    if currency in HIGH_INFLATION:
        return _sign(name, UNKNOWN, f"{detail}, but high inflation can hide a fall")
    return _sign(name, OK, detail)


def _level(name: str, series: Dict[int, float], last_year, points: float, share: float) -> Dict[str, Any]:
    """A margin or a return: both recent years well under the usual level of the years before."""
    run = _run(series, last_year)
    if len(run) < RECENT_YEARS + MIN_EARLIER_YEARS:
        return _too_short(name, run)
    usual = median(series[y] for y in run[:-RECENT_YEARS])
    recent = [series[y] for y in run[-RECENT_YEARS:]]
    detail = (f"{recent[0]:.1%} then {recent[1]:.1%} in {run[-2]} and {run[-1]}, "
              f"usually {usual:.1%} in {run[0]} to {run[-3]}")
    if usual <= 0:
        return _sign(name, UNKNOWN, f"{detail}: no positive level to fall from")
    fall = max(points, share * usual)
    return _sign(name, WORSE if all(usual - r >= fall for r in recent) else OK, detail)


def _debt(debt, cash, ebitda, last_year) -> Dict[str, Any]:
    name = "Debt"
    load = {}
    for year in set(debt) & set(cash):
        net = debt[year] - cash[year]
        if net <= 0:
            load[year] = 0.0
        elif year in ebitda:
            load[year] = net / ebitda[year] if ebitda[year] > 0 else math.inf
    run = _run(load, last_year)
    if len(run) < RECENT_YEARS + MIN_EARLIER_YEARS:
        return _too_short(name, run)
    usual = median(load[y] for y in run[:-RECENT_YEARS])
    recent = [load[y] for y in run[-RECENT_YEARS:]]

    def show(value):
        return "no operating profit to cover it" if math.isinf(value) else f"{value:.1f}"
    detail = (f"Years of operating profit (before depreciation) to repay net debt: {show(recent[0])} then "
              f"{show(recent[1])} in {run[-2]} and {run[-1]}, usually {show(usual)}")
    worse = not math.isinf(usual) and all(r >= DEBT_LEVEL and r - usual >= DEBT_RISE for r in recent)
    return _sign(name, WORSE if worse else OK, detail)


def check_deterioration(metrics: Dict[str, Any]) -> Dict[str, Any]:
    """
    Returns status, signs and counts. status is one of "getting worse" (two signs or more),
    "one sign", "no signs", "not enough history" and "not checked" (banks, insurers, property).
    """
    statements = metrics.get("financial_statements") or {}
    inc = statements.get("income_statement") or {}
    bs = statements.get("balance_sheet") or {}
    cf = statements.get("cash_flow") or {}
    result = {"status": "not checked", "signs": [], "worse": 0, "tested": 0, "latest_year": inc.get("latest_year")}
    if outside_model(metrics):
        return result

    sales, ebit = _years(inc.get("revenue")), _years(inc.get("ebit"))
    equity, debt = _years(bs.get("stockholders_equity")), _years(bs.get("total_debt"))
    depreciation, reported = _years(cf.get("depreciation")), _years(inc.get("ebitda"))
    ebitda = {**{y: ebit[y] + abs(depreciation[y]) for y in set(ebit) & set(depreciation)}, **reported}
    returns = {y: ebit[y] * (1 - TAX_RATE) / (equity[y] + debt[y])
               for y in set(ebit) & set(equity) & set(debt) if equity[y] + debt[y] > 0}
    last = inc.get("latest_year")

    margin = _level("Operating margin", _years(inc.get("operating_margin")), last, MARGIN_POINTS, MARGIN_SHARE)
    capital = _level("Return on capital", returns, last, RETURN_POINTS, RETURN_SHARE)
    # Lower profit shows in both, so together they are one sign and not two.
    pair = [margin, capital]
    status = next((s for s in (WORSE, OK, UNKNOWN) if s in (p["status"] for p in pair)), UNKNOWN)
    profit = _sign("Profitability", status, ". ".join(
        f"{p['name']}: {p['detail']}" for p in pair if p["status"] == status))
    signs = [
        _sales(sales, last, metrics.get("reporting_currency")),
        _level("Gross margin", _years(inc.get("gross_margin")), last, MARGIN_POINTS, MARGIN_SHARE / 2),
        profit,
        _debt(debt, _years(bs.get("cash_and_investments")), ebitda, last),
    ]
    worse = sum(s["status"] == WORSE for s in signs)
    tested = sum(s["status"] != UNKNOWN for s in signs)
    status = ("getting worse" if worse >= SIGNS_NEEDED else "one sign" if worse
              else "no signs" if tested >= 3 else "not enough history")
    return {**result, "status": status, "signs": signs, "worse": worse, "tested": tested}
