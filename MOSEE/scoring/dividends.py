"""
What does the dividend pay, can the company afford it, and is it growing?

Two sources. The payments per share come with the daily prices (attrs['dividends'], see
MOSEE/splits.py) in the currency of the share price. The yearly totals come from the
accounts, in USD. Nothing here can change a rating. The yield is counted in the expected return.

A one-off payment is shown, but it is left out of the yield and the growth. Where the two
sources do not agree, no yield is given.
"""
import math
from bisect import bisect_left
from datetime import date, timedelta
from statistics import median
from typing import Any, Dict, List, Optional, Tuple

from MOSEE.scoring.deterioration import _years
from MOSEE.sectors import outside_model

YEAR = 365.25
# A one-off is this many times the biggest payment of the 18 months before it:
EXTRA = 1.5              # when it came on top of the usual payment days (and against the 18 months after)
IN_PLACE = 3.0           # when it came on one of them. Then only the part above the usual is one-off
NEAR_DAYS = 550
MISSED = 1.3             # times the usual gap between payments: a payment day was missed
LATE = 1.15              # times the usual gap between payments, plus 45 days...
OVERDUE = 400            # ...and never more days than this
MAX_YIELD = 0.30         # above this the figures are wrong, or the price is about to be
TOO_BIG = 0.5            # of the share price, in one payment: a unit mistake at Yahoo, not money
AGREE = 3.0              # the two sources may differ this many times over, for timing and preference shares
COVER_YEARS = 3
TIGHT = 0.75             # of profit or cash paid out
RISE = 0.01              # smaller moves are rounding or exchange rates
CUT = 0.10
MIN_USUAL_MONTHS = 60
USUAL_YEARS = 10

COVERED, TIGHT_COVER, NOT_COVERED, UNKNOWN = "covered", "tight", "not covered", "unknown"
PROFIT_ONLY, CASH_ONLY = "profit only", "cash only"


def _gaps(days: List[date]) -> List[int]:
    return [(b - a).days for a, b in zip(days, days[1:])]


def _late_after(days: List[date]) -> float:
    """How long after its latest payment the next one is overdue, judged by the longest recent gap."""
    recent = days[-6:]
    # Under a year of payments does not show the longest gap: April and July, then April again.
    longest = max(_gaps(recent)) if (days[-1] - days[0]).days >= 330 else YEAR
    return min(LATE * min(longest, YEAR) + 45, OVERDUE)


def _split_payments(payments: Dict[date, float], price_before):
    """Ordinary payments, one-offs, and payments too big to believe."""
    unbelievable = {day: paid for day, paid in payments.items()
                    if price_before(day) is not None and paid > TOO_BIG * price_before(day)}
    rest = sorted((day, paid) for day, paid in payments.items() if day not in unbelievable)
    ordinary, one_offs = dict(rest), {}
    for day, paid in rest:
        earlier = [d for d, _ in rest if d < day]
        before = [d for d in earlier if (day - d).days <= NEAR_DAYS]
        after = [d for d, _ in rest if 0 < (d - day).days <= NEAR_DAYS]
        if not before or (day - earlier[0]).days < 330:
            continue  # less than a year of payments does not show what is usual
        gaps = _gaps(earlier[-6:])
        due = [d + timedelta(days=365) for d in before if abs((day - d).days - YEAR) <= 45]
        beside = min(abs((o - day).days) for o, _ in rest if o != day)
        if beside < 0.6 * min(gaps, default=YEAR):
            in_place = False  # squeezed in next to another payment
        elif after:  # without this payment, would the company have missed a payment day?
            in_place = ((after[0] - before[-1]).days > MISSED * max(_gaps(before), default=YEAR)
                        or any(abs((day - d).days) == min(abs((o - d).days) for o, _ in rest) <= 20 for d in due))
        else:  # the newest: it paid at this time last year too, or the usual payment came late
            in_place = bool(due) or (day - before[-1]).days > 1.1 * max(gaps, default=YEAR)
        if in_place:
            # Set against the same time last year: a final payment is often bigger than an interim one.
            # Its ordinary part, or a special last year would hide the one this year.
            usual = (ordinary[min(due, key=lambda d: abs((day - d).days)) - timedelta(days=365)] if due
                     else ordinary[before[-1]])
            next_year = [d for d in after if abs((d - day).days - YEAR) <= 45]
            stayed = payments[next_year[0]] if next_year else median([payments[d] for d in after] or [0])
            special = paid > IN_PLACE * usual and paid > EXTRA * max(stayed, payments[before[-1]])
        else:
            # An extra payment is set against the middle one, or two extras would hide each other.
            # One that comes back at the same time of year is a yearly payment, not an extra.
            usual = 0
            yearly = any(abs(abs((day - d).days) - YEAR) <= 45 and payments[d] * EXTRA >= paid for d in before + after)
            special = (not yearly and paid > EXTRA * median([payments[d] for d in before])
                       and paid > EXTRA * median([payments[d] for d in after] or [0]))
        if special:
            one_offs[day], ordinary[day] = paid - usual, usual
    return {d: p for d, p in ordinary.items() if p > 0}, one_offs, unbelievable


def _yearly(ordinary: Dict[date, float], first_day: date) -> List[Tuple[int, float]]:
    """
    Totals for the 12 months up to the latest payment, the 12 before that, and so on, newest first.

    Counting back from the latest payment, not from 1 January, because payment days drift: a
    December payment that slips into January would look like a cut one year and a rise the next.
    """
    days = sorted(ordinary)
    gaps = _gaps(days[-6:])
    # The years are cut halfway to the next payment day, as last year's gap at this time shows it,
    # so that a payment some weeks early or late stays in its own year.
    last_year = min(days[:-1], key=lambda d: abs((days[-1] - d).days - YEAR), default=None)
    if last_year and abs((days[-1] - last_year).days - YEAR) <= 45:
        gaps = [(days[days.index(last_year) + 1] - last_year).days]
    margin = min(120, min(gaps) // 2) if gaps else 45
    end, totals = days[-1] + timedelta(days=margin), []
    while True:
        k = len(totals)
        newest, oldest = end - timedelta(days=round(YEAR * k)), end - timedelta(days=round(YEAR * (k + 1)))
        if oldest < first_day:
            return totals
        totals.append(((newest - timedelta(days=margin)).year,
                       sum(p for d, p in ordinary.items() if oldest < d <= newest)))


def _growth(totals: List[Tuple[int, float]], years: int) -> Optional[float]:
    if len(totals) <= years or totals[0][1] <= 0 or totals[years][1] <= 0:
        return None
    return (totals[0][1] / totals[years][1]) ** (1 / years) - 1


def _rises(totals) -> int:
    count = 0
    for (_, newer), (_, older) in zip(totals, totals[1:]):
        if older <= 0 or newer / older - 1 < RISE:
            break
        count += 1
    return count


def _last_cut(totals) -> Optional[Dict[str, Any]]:
    """The latest fall of 10% or more. A cut lands in two of our years, so falls in a row are one."""
    i = 0
    while i < len(totals) - 1:
        low = i
        while i < len(totals) - 1 and totals[i][1] < totals[i + 1][1] * (1 - RISE):
            i += 1
        fall = round(1 - totals[low][1] / totals[i][1], 9) if i > low else 0
        if fall >= CUT:
            return {"from_year": totals[i][0], "year": totals[low][0], "by": fall}
        i = max(i, low + 1)
    return None


def _run_of(series: Dict[int, float], last: Optional[int]) -> List[int]:
    years = [last - i for i in range(COVER_YEARS)] if isinstance(last, int) else []
    return years if years and all(y in series for y in years) else []


def check_cover(metrics: Dict[str, Any]) -> Dict[str, Any]:
    """Share of profit, and of the cash left after investment, paid out over the last three accounts."""
    statements = metrics.get("financial_statements") or {}
    cash_flow, income = statements.get("cash_flow") or {}, statements.get("income_statement") or {}
    paid = _years(metrics.get("historical_dividends"))
    profit = _years([{"year": r.get("year"), "value": r.get("net_income")}
                     for r in metrics.get("historical_earnings") or () if isinstance(r, dict)])
    industry = str(metrics.get("industry") or "")
    property_company = industry.startswith(("REIT", "Real Estate"))
    # Property: profit is after writing down buildings, and buying them counts as investment.
    # Banks, insurers and other financials: cash flow is mostly other people's money.
    bases = (["operating cash"] if property_company else ["profit"] if outside_model(metrics)
             else ["profit", "free cash"])
    earned = {"profit": profit, "free cash": _years(cash_flow.get("free_cash_flow")),
              "operating cash": _years(cash_flow.get("operating_cash_flow"))}
    last = income.get("latest_year")
    years = _run_of(paid, last)
    total = sum(paid[y] for y in years)
    result = {"status": UNKNOWN, "years": sorted(years), "paid": total if years else None, "parts": []}
    if not years or total <= 0 or any(paid[y] < 0 for y in years):
        return result
    for name in bases:
        known = bool(_run_of(earned[name], last))
        made = sum(earned[name][y] for y in years) if known else None
        share = total / made if made is not None and made > 0 else None
        result["parts"].append({"name": name, "earned": made, "share": share})

    # Profit and cash can disagree for good reasons: a write-down costs no cash, and the cash of
    # a carmaker with a loan arm (Toyota) falls when it lends. So neither one overrules the other.
    over = [p["name"] for p in result["parts"] if p["earned"] is not None and (p["share"] is None or p["share"] > 1)]
    if any(p["earned"] is None for p in result["parts"]):
        status = UNKNOWN
    elif len(over) == len(bases):
        status = NOT_COVERED
    elif over:
        status = CASH_ONLY if over == ["profit"] else PROFIT_ONLY
    elif any(p["share"] > TIGHT for p in result["parts"]):
        status = TIGHT_COVER
    else:
        status = COVERED
    return {**result, "status": status}


def check_dividends(payments: Optional[Dict[date, float]], closes, metrics: Dict[str, Any],
                    stock_cap: float, today: date) -> Dict[str, Any]:
    """
    payments: every payment per share, by ex-dividend day, in the currency of `closes`, or None if not known.
    closes:   daily closing prices, a pandas Series.
    stock_cap: market value in USD, the currency of the accounts.

    status is "pays", "stopped", "never", "no record" (the accounts show dividends, the payments
    do not), "disagree", "too high" or "not known".
    """
    closes = closes.dropna()
    closes = closes[closes > 0]
    accounts = _years(metrics.get("historical_dividends"))
    result: Dict[str, Any] = {"status": "not known", "currency": metrics.get("stock_currency"), "cover": check_cover(metrics)}
    if payments is None or closes.empty:
        return result
    days = [d.date() for d in closes.index]
    price, first_day = float(closes.iloc[-1]), days[0]

    def price_before(day: date) -> Optional[float]:
        at = bisect_left(days, day)
        return float(closes.iloc[at - 1]) if at else None

    payments = {d: float(p) for d, p in payments.items() if math.isfinite(p) and p > 0 and first_day <= d <= today}
    ordinary, one_offs, unbelievable = _split_payments(payments, price_before)
    result["ignored"] = [{"date": d.isoformat(), "value": p} for d, p in sorted(unbelievable.items())]
    if not ordinary:
        recent = [v for y, v in accounts.items() if y >= today.year - 3]
        return {**result, "status": "no record" if any(v > 0 for v in recent) or unbelievable else "never"}

    # Do the payments add up to roughly what the accounts say was paid?
    real = {d: ordinary.get(d, 0) + one_offs.get(d, 0) for d in {**ordinary, **one_offs}}
    years = [y for y in sorted(accounts)[-COVER_YEARS:] if y > first_day.year]
    in_accounts = sum(accounts[y] for y in years) / stock_cap * price if stock_cap > 0 else 0  # NaN is not above 0
    # Company years rarely end in December, so a one-off can fall on either side: any of these will do.
    sums = [sum(p for d, p in group.items() if d.year + shift in years) for group in (real, ordinary) for shift in (0, 1)]
    if in_accounts > 0 and max(sums) > 0 and not any(1 / AGREE <= s / in_accounts <= AGREE for s in sums):
        return {**result, "status": "disagree"}

    by_year = {y: {"year": y, "ordinary": 0.0, "one_off": 0.0} for y in range(min(real).year, today.year + 1)}
    for kind, group in (("ordinary", ordinary), ("one_off", one_offs)):
        for day, paid in group.items():
            by_year[day.year][kind] += paid
    order = sorted(ordinary)
    latest = order[-1]
    # False if the accounts show no dividends to hold the payments against. Shown, but not counted in the return.
    result["checked"] = in_accounts > 0
    result.update(
        by_year=list(by_year.values()),
        one_offs=[{"date": d.isoformat(), "value": p} for d, p in sorted(one_offs.items())],
        last_payment={"date": latest.isoformat(), "value": ordinary[latest]})

    if (today - latest).days > _late_after(order):
        return {**result, "status": "stopped"}

    totals = _yearly(ordinary, first_day)
    if not totals:  # listed for less than a year
        return result
    # Counting back from the latest payment can reach a big one more than a year old. The yield
    # must not: it takes the lower figure, unless a yearly payment is only a few weeks late.
    last_year = sum(p for d, p in ordinary.items() if (today - d).days <= 372)
    to_today = 0 < last_year < totals[0][1]
    a_year = last_year if to_today else totals[0][1]
    if a_year / price > MAX_YIELD:
        return {**result, "status": "too high"}
    paying = next((i for i, (_, t) in enumerate(totals) if t <= 0), len(totals))
    result.update(
        status="pays", a_year=a_year, a_year_to=(today if to_today else latest).isoformat(), yield_now=a_year / price,
        payments_a_year=sum(1 for d in order if (latest - d).days < YEAR - 20),
        growth_5=_growth(totals, 5), growth_10=_growth(totals, 10),
        years_paid=paying, whole_window=paying == len(totals),
        rises_in_a_row=_rises(totals), last_cut=_last_cut(totals))

    # The yield you would normally have got: each month's price against the 12 months of payments before it.
    monthly = closes.groupby([closes.index.year, closes.index.month]).tail(1)
    yields = []
    for day, close in zip((d.date() for d in monthly.index), monthly):
        if day - timedelta(days=365) < max(first_day, today - timedelta(days=round(YEAR * (USUAL_YEARS + 1)))):
            continue
        paid = sum(p for d, p in ordinary.items() if day - timedelta(days=365) < d <= day)
        # Only the years without a break: what it paid before a suspension is not its usual.
        yields = yields + [paid / float(close)] if paid > 0 else []
    if len(yields) >= MIN_USUAL_MONTHS:
        result.update(usual_yield=median(yields), usual_years=len(yields) // 12)

    # What a buyer back then gets now, on the price they paid.
    for held in (10, 5):
        bought = today - timedelta(days=round(YEAR * held))
        if first_day <= bought:
            cost = price_before(bought + timedelta(days=1))
            result["bought_before"] = {
                "years": held, "price": cost, "yield_on_cost": a_year / cost,
                "paid_back": sum(p for d, p in real.items() if d > bought) / cost}
            break
    return result
