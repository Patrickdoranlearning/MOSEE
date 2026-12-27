"""
Is the business weaker than its own past?

Reads only the yearly accounts already in all_metrics['financial_statements']: never the
price, and never a rating. All years of a company are converted at one exchange rate, so a
falling currency does not look like falling sales.

Each sign needs BOTH of the last two years to be worse, so one bad year cannot raise it.
"Weaker" needs two signs with different causes. Anything that cannot be tested is
"unknown", never "ok". It describes what has happened: a test on past accounts did not show
that it predicts a further fall (see PROGRESS.md, 2026-12-27).
"""
import math
from statistics import median
from typing import Any, Dict, List, Optional

from MOSEE.sectors import outside_model

RECENT_YEARS = 2
MIN_EARLIER_YEARS = 2  # so four years in a row is the least that can be tested
MAX_EARLIER_YEARS = 5
SIGNS_NEEDED = 2

SALES_FALL = 0.05        # over the two years together, ending under the usual level...
SALES_BELOW = 0.10       # ...or both years this far under the usual level
PROFIT_BELOW = 0.10      # operating profit this far down is a cause of its own, apart from new debt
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
        except (KeyError, TypeError, ValueError, OverflowError):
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


def _sign(name: str, status: str, detail: str, earlier: int = 0) -> Dict[str, Any]:
    return {"name": name, "status": status, "detail": detail, "earlier": earlier}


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
    earlier = len(run) - RECENT_YEARS
    start, middle, last = (sales[y] for y in run[-3:])
    usual = median(sales[y] for y in run[:-RECENT_YEARS])
    detail = f"{last / start - 1:+.0%} from {run[-3]} to {run[-1]}"
    if last < middle < start and last < usual and _at_least(1 - last / start, SALES_FALL):
        return _sign(name, WORSE, f"Fell two years in a row, {detail}", earlier)
    if all(_at_least(1 - s / usual, SALES_BELOW) for s in (middle, last)):
        return _sign(name, WORSE, f"{1 - middle / usual:.0%} then {1 - last / usual:.0%} under their usual level "
                                  f"in {run[-2]} and {run[-1]}", earlier)
    if currency in HIGH_INFLATION:
        return _sign(name, UNKNOWN, f"{detail}, but high inflation can hide a fall")
    return _sign(name, OK, detail, earlier)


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
        return _sign(name, WORSE, detail, len(run) - RECENT_YEARS)
    if usual <= 0 or recent[-1] <= 0:  # a loss that is not getting deeper is no pass
        return _sign(name, UNKNOWN, detail)
    return _sign(name, OK, detail, len(run) - RECENT_YEARS)


def _years_to_repay(owed: Dict[int, float], ebitda: Dict[int, float]) -> Dict[int, float]:
    return {year: 0.0 if net <= 0 else net / ebitda[year] if ebitda[year] > 0 else math.inf
            for year, net in owed.items() if net <= 0 or year in ebitda}


def _show(load: float) -> str:
    return "no operating profit to cover it" if math.isinf(load) else f"{load:.1f}"


def _debt(debt, cash, ebitda, last_year, prepaid) -> Dict[str, Any]:
    """Money customers paid in advance is not the company's own cash. As in `survival_checks`,
    a pass that depends on it is "unknown", and it never makes a sign "worse"."""
    sign = _debt_sign(debt, cash, ebitda, last_year)
    if sign["status"] != OK or last_year not in prepaid:
        return sign
    recent = (last_year - 1, last_year)
    # The year before may have no figure of its own: take the latest. Earlier years without one keep
    # all their cash, the hardest comparison, so debt that is heavy now is not cleared by a gap.
    taken = {y: min(amount, max(cash.get(y, 0.0), 0.0))
             for y, amount in {recent[0]: prepaid[last_year], **prepaid}.items()}
    # A doubt needs real money in a recent year, not a guess or a crumb from currency conversion.
    if not any(y in prepaid and taken[y] > 1e-9 * abs(cash.get(y, 0.0)) for y in recent):
        return sign
    own = {y: cash[y] - taken.get(y, 0.0) for y in cash}
    for y in set(own) & set(debt):
        if abs(debt[y] - own[y]) < 1e-9 * abs(cash[y]):
            own[y] = debt[y]  # currency conversion leaves crumbs, and a crumb of debt is not debt
    full, load = (_years_to_repay({y: debt[y] - held[y] for y in set(debt) & set(held)}, ebitda)
                  for held in (cash, own))
    without = " and ".join(f"{_show(load[y])} in {y}" for y in recent
                           if y in prepaid and y in load and _show(load[y]) != _show(full[y]))
    # "Worse" takes DEBT_LEVEL in both years, so a lighter one settles it, whatever came before.
    light = not math.isinf(load.get(last_year, math.inf)) and any(
        not _at_least(load[y], DEBT_LEVEL) for y in recent if y in load)
    if not light and _debt_sign(debt, own, ebitda, last_year)["status"] != OK:
        sign["status"] = UNKNOWN
        sign["detail"] += ". The cash may be customers' money, paid in advance" + (without and f". Without it: {without}")
    elif without:
        sign["detail"] += f". Without money customers may have paid in advance: {without}"
    return sign


def _debt_sign(debt, cash, ebitda, last_year) -> Dict[str, Any]:
    name = "Debt"
    owed = {y: debt[y] - cash[y] for y in set(debt) & set(cash)}
    load = _years_to_repay(owed, ebitda)
    if owed and last_year is not None and max(owed) > last_year:
        return _sign(name, UNKNOWN, f"The balance sheet is for {max(owed)}, the profit figures stop at {last_year}")
    run = _run(load, last_year)
    if len(run) < RECENT_YEARS + MIN_EARLIER_YEARS:
        return _too_short(name, run)
    earlier, recent = run[:-RECENT_YEARS], [load[y] for y in run[-RECENT_YEARS:]]
    usual, usually_owed = median(load[y] for y in earlier), median(owed[y] for y in earlier)

    detail = (f"Years of operating profit (before depreciation) to repay net debt: {_show(recent[0])} then "
              f"{_show(recent[1])} in {run[-2]} and {run[-1]}, usually {_show(usual)}")
    grew = usually_owed <= 0 or all(
        _at_least(owed[y] / usually_owed - 1, DEBT_GROWTH) for y in run[-RECENT_YEARS:])
    if grew and all(_at_least(r, DEBT_LEVEL) and _at_least(r - usual, DEBT_RISE) for r in recent):
        return _sign(name, WORSE, detail, len(earlier))
    return _sign(name, UNKNOWN if math.isinf(recent[-1]) or math.isinf(usual) else OK, detail, len(earlier))


def _profit_fell(ebit: Dict[int, float], last_year) -> bool:
    """Operating profit itself well under its usual level in both recent years, or never there."""
    run = _run(ebit, last_year)
    usual = median(ebit[y] for y in run[:-RECENT_YEARS])
    return usual <= 0 or all(_at_least(1 - ebit[y] / usual, PROFIT_BELOW) for y in run[-RECENT_YEARS:])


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
    margins = _years(inc.get("operating_margin"))
    parts = [_level("Operating margin", margins, last, MARGIN_POINTS, MARGIN_SHARE),
             _level("Return on capital", returns, last, RETURN_POINTS, RETURN_SHARE),
             _level("Gross margin", _years(inc.get("gross_margin")), last, MARGIN_POINTS, GROSS_SHARE)]
    if WORSE in (p["status"] for p in parts):
        status = WORSE
    else:  # a good gross margin does not show that the company makes money, and a loss is no pass
        loss = any(series.get(last, 1) <= 0 for series in (margins, returns))
        status = OK if OK in (p["status"] for p in parts[:2]) and not loss else UNKNOWN
    profit = _sign("Profitability", status, ". ".join(
        f"{p['name']}: {p['detail']}" for p in parts if p["status"] == status) or "Not enough yearly figures",
        min((p["earlier"] for p in parts if p["status"] == status), default=0))
    signs = [_sales(sales, last, metrics.get("reporting_currency")), profit,
             _debt(debt, _years(bs.get("cash_and_investments")), ebitda, last, _years(bs.get("customers_money")))]
    worse = sum(s["status"] == WORSE for s in signs)
    # New borrowing also lowers the return on capital. Unless profit fell too, that is one cause.
    if signs[2]["status"] == WORSE and [p["status"] == WORSE for p in parts] == [False, True, False] \
            and not _profit_fell(ebit, last):
        worse -= 1
        signs[2]["detail"] += ". The new debt also lowered the return on capital, so the two count as one sign"
    tested = sum(s["status"] != UNKNOWN for s in signs)
    status = ("weaker" if worse >= SIGNS_NEEDED else "one sign" if worse
              else "no signs" if profit["status"] == OK and tested >= 2 else "cannot tell")
    # The weakest comparison behind any sign that could be tested.
    earlier = min((s["earlier"] for s in signs if s["status"] != UNKNOWN), default=0)
    return {**result, "status": status, "signs": signs, "worse": worse, "tested": tested, "earlier_years": earlier}
