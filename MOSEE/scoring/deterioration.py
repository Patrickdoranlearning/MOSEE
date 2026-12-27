"""
Is the business weaker than its own past?

Reads only the yearly accounts already in all_metrics['financial_statements']: never the
price, and never a rating. All years of a company are converted at one exchange rate, so a
falling currency does not look like falling sales.

Each sign needs BOTH of the last two years to be worse, so one bad year cannot raise it.
"Weaker" needs two signs with different causes. Anything that cannot be tested is
"unknown", never "ok". It describes what has happened: tested on past accounts, it did not
predict a further fall (see PROGRESS.md, 2026-12-27).
"""
import math
from statistics import median
from typing import Any, Dict, List, Optional

from MOSEE.sectors import outside_model

RECENT_YEARS = 2
MIN_EARLIER_YEARS = 2  # so four years in a row is the least that can be tested
MAX_EARLIER_YEARS = 5
SIGNS_NEEDED = 2

SALES_FALL = 0.05        # over the two years together...
SALES_BELOW = 0.10       # ...or both years this far under the usual level
MARGIN_POINTS = 0.02     # margins and returns must fall by this many points...
MARGIN_SHARE = 0.20      # ...and by this share of their usual level
GROSS_SHARE = 0.10       # gross margins move less
RETURN_POINTS = 0.03
RETURN_SHARE = 0.25
DEBT_RISE = 1.0          # years of EBITDA added to net debt...
DEBT_LEVEL = 2.0         # ...and at least this many in both years...
DEBT_GROWTH = 0.10       # ...with net debt itself up by this much, so lower profit alone is not a debt sign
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


def _at_least(value: float, limit: float) -> bool:
    """Not thrown by float error when a figure is exactly on a limit."""
    return round(value - limit, 9) >= 0


def _sales(sales: Dict[int, float], last_year, currency) -> Dict[str, Any]:
    name = "Sales"
    run = _run(sales, last_year)
    if len(run) < RECENT_YEARS + MIN_EARLIER_YEARS:
        return _too_short(name, run)
    if min(sales[y] for y in run) <= 0:
        return _sign(name, UNKNOWN, "The accounts show a year with no sales")
    start, middle, last = (sales[y] for y in run[-3:])
    usual = median(sales[y] for y in run[:-RECENT_YEARS])
    detail = f"{last / start - 1:+.0%} from {run[-3]} to {run[-1]}"
    if last < middle < start and _at_least(1 - last / start, SALES_FALL):
        return _sign(name, WORSE, f"Fell two years in a row, {detail}")
    if all(_at_least(1 - s / usual, SALES_BELOW) for s in (middle, last)):
        return _sign(name, WORSE, f"{1 - middle / usual:.0%} then {1 - last / usual:.0%} under their usual level "
                                  f"in {run[-2]} and {run[-1]}")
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
    fall = max(points, share * abs(usual))
    if all(_at_least(usual - r, fall) for r in recent):
        return _sign(name, WORSE, detail)
    if usual <= 0 or recent[-1] <= 0:  # a loss that is not getting deeper is no pass
        return _sign(name, UNKNOWN, detail)
    return _sign(name, OK, detail)


def _debt(debt, cash, ebitda, last_year) -> Dict[str, Any]:
    name = "Debt"
    load, owed = {}, {y: debt[y] - cash[y] for y in set(debt) & set(cash)}
    for year, net in owed.items():
        if net <= 0:
            load[year] = 0.0
        elif year in ebitda:
            load[year] = net / ebitda[year] if ebitda[year] > 0 else math.inf
    run = _run(load, last_year)
    if len(run) < RECENT_YEARS + MIN_EARLIER_YEARS:
        return _too_short(name, run)
    earlier, recent = run[:-RECENT_YEARS], [load[y] for y in run[-RECENT_YEARS:]]
    usual, usually_owed = median(load[y] for y in earlier), max(median(owed[y] for y in earlier), 0.0)

    def show(value):
        return "no operating profit to cover it" if math.isinf(value) else f"{value:.1f}"
    detail = (f"Years of operating profit (before depreciation) to repay net debt: {show(recent[0])} then "
              f"{show(recent[1])} in {run[-2]} and {run[-1]}, usually {show(usual)}")
    grew = all(_at_least(owed[y] / usually_owed - 1, DEBT_GROWTH) if usually_owed else owed[y] > 0
               for y in run[-RECENT_YEARS:])
    if grew and not math.isinf(usual) and all(
            _at_least(r, DEBT_LEVEL) and _at_least(r - usual, DEBT_RISE) for r in recent):
        return _sign(name, WORSE, detail)
    return _sign(name, UNKNOWN if math.isinf(recent[-1]) or math.isinf(usual) else OK, detail)


def check_deterioration(metrics: Dict[str, Any]) -> Dict[str, Any]:
    """
    Returns status, signs and counts. status is one of "weaker" (two signs or more),
    "one sign", "no signs", "cannot tell" and "not checked" (banks, insurers, property).
    """
    statements = metrics.get("financial_statements") or {}
    inc = statements.get("income_statement") or {}
    bs = statements.get("balance_sheet") or {}
    cf = statements.get("cash_flow") or {}
    result = {"status": "not checked", "signs": [], "worse": 0, "tested": 0, "earlier_years": 0,
              "latest_year": inc.get("latest_year")}
    if outside_model(metrics):
        return result

    sales, ebit = _years(inc.get("revenue")), _years(inc.get("ebit"))
    equity, debt = _years(bs.get("stockholders_equity")), _years(bs.get("total_debt"))
    depreciation, reported = _years(cf.get("depreciation")), _years(inc.get("ebitda"))
    ebitda = {**{y: ebit[y] + depreciation[y] for y in set(ebit) & set(depreciation)}, **reported}
    returns = {y: ebit[y] * (1 - TAX_RATE) / (equity[y] + debt[y])
               for y in set(ebit) & set(equity) & set(debt) if equity[y] + debt[y] > 0}
    last = inc.get("latest_year")

    # A lower gross margin shows again in the operating margin and in the return on capital.
    # One cause, so together they are one sign.
    parts = [_level("Operating margin", _years(inc.get("operating_margin")), last, MARGIN_POINTS, MARGIN_SHARE),
             _level("Return on capital", returns, last, RETURN_POINTS, RETURN_SHARE),
             _level("Gross margin", _years(inc.get("gross_margin")), last, MARGIN_POINTS, GROSS_SHARE)]
    if WORSE in (p["status"] for p in parts):
        status = WORSE
    else:  # a good gross margin does not show that the company makes money
        status = OK if OK in (p["status"] for p in parts[:2]) else UNKNOWN
    profit = _sign("Profitability", status, ". ".join(
        f"{p['name']}: {p['detail']}" for p in parts if p["status"] == status) or "Not enough yearly figures")
    signs = [_sales(sales, last, metrics.get("reporting_currency")), profit,
             _debt(debt, _years(bs.get("cash_and_investments")), ebitda, last)]
    worse = sum(s["status"] == WORSE for s in signs)
    tested = sum(s["status"] != UNKNOWN for s in signs)
    status = ("weaker" if worse >= SIGNS_NEEDED else "one sign" if worse
              else "no signs" if profit["status"] == OK and tested >= 2 else "cannot tell")
    earlier = max((len(_run(x, last)) - RECENT_YEARS for x in (sales, _years(inc.get("operating_margin")))), default=0)
    return {**result, "status": status, "signs": signs, "worse": worse, "tested": tested,
            "earlier_years": max(earlier, 0)}
