"""
Value for insurers, from book value and return on equity (PLAN-insurer-valuation).

An industrial valuation reads an insurer wrongly: premiums arrive before claims, so
cash flow looks best when an insurer is growing recklessly. Book value and the return
earned on it over a full decade are the figures that carry over.

This is ONE method. Book x ROE / k and average earnings / k share the same net income,
so they do not confirm each other. Reserves and solvency are not in our data, which is
why an insurer is never rated a BUY.
"""

import math
from statistics import mean, median, stdev
from typing import Any, Dict, List, Optional

from MOSEE.constants import DISCOUNT_RATE

# Life insurers' books changed meaning with the 2022 accounting rules, and specialty
# insurers (mortgage, title, guaranty) can go ten years without showing their real losses.
COVERED_INDUSTRIES = frozenset({
    'Insurance - Property & Casualty',
    'Insurance - Diversified',
    'Insurance - Reinsurance',
})
CONGLOMERATES = frozenset({'BRK-A', 'BRK-B'})
# Listed shares per share counted on the balance sheet, where the two differ.
SHARE_UNITS = {'BRK-B': 1500}

WINDOW_YEARS = 10
MIN_YEARS = 8
CAUTIOUS_RATE = 0.12
MAX_NORMAL_ROE = 0.20       # high underwriting returns attract competitors
MIN_TANGIBLE_SHARE = 0.50
MAX_EQUITY_RISE = 0.50      # beyond these, a merger or an accounting change, not a year's trading
MAX_EQUITY_FALL = -0.40
MIN_LATEST_ROE_SHARE = 0.50
MIN_PROFIT_KEPT = 0.60
MAX_ACCOUNTS_AGE = 2            # calendar years: a February run still has only the year before last
MAX_SHARE_COUNT_CHANGE = 0.20   # since the accounts: more is a split or a wrong count

CAVEAT = "Claims reserves and solvency are not checked, so this is never a BUY."
CONGLOMERATE_NOTE = ("Its railroad, energy and other businesses are on the books at old cost, "
                     "so this is probably low.")

# Statement rows read by the runner. `Stockholders Equity` is the one equity row that both
# SEC and Yahoo years carry; mixing in `Common Stock Equity` would join two definitions.
INPUT_ROWS = {
    'equity': ('balance_sheet', ('Stockholders Equity',)),
    'common_equity': ('balance_sheet', ('Common Stock Equity',)),
    'shares': ('balance_sheet', ('Ordinary Shares Number',)),
    'tangible_book': ('balance_sheet', ('Tangible Book Value', 'Net Tangible Assets')),
    'net_income': ('income_statement', ('Net Income',)),
    'dividends': ('cash_flow', ('Cash Dividends Paid', 'Common Stock Dividend Paid')),
    'buybacks': ('cash_flow', ('Repurchase Of Capital Stock', 'Common Stock Payments')),
}


def is_covered(industry) -> bool:
    return isinstance(industry, str) and industry.strip() in COVERED_INDUSTRIES


def _finite(value) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _by_year(rows) -> Dict[int, float]:
    """Finite values by year. A year given twice with different values is unknown."""
    values, clashes = {}, set()
    for row in rows or []:
        year, value = int(row['year']), _finite(row.get('value'))
        if value is None:
            continue
        if values.setdefault(year, value) != value:
            clashes.add(year)
    return {y: v for y, v in values.items() if y not in clashes}


def _refused(reason: str) -> Dict[str, Any]:
    return {'status': 'refused', 'reason': reason}


def value_insurer(metrics: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """
    Value per share, or the one reason there is none. None when not a covered insurer.

    Reads metrics['insurer_inputs'] (yearly rows named in INPUT_ROWS), insurer_as_of_year,
    ticker, current_price and shares_outstanding, all in one currency.
    """
    if not is_covered(metrics.get('industry')):
        return None

    price = _finite(metrics.get('current_price'))
    if price is None or price <= 0:
        return _refused("price unknown")

    inputs = metrics.get('insurer_inputs') or {}
    equity, income, dividends, buybacks = (
        _by_year(inputs.get(k)) for k in ('equity', 'net_income', 'dividends', 'buybacks'))

    years: List[int] = []
    # The newest year in any row: an incomplete latest year must not fall back to the one before.
    year = max((int(r['year']) for rows in inputs.values() for r in rows or []), default=0)
    if year and not (year in income and year in equity):
        return _refused(f"{year} accounts are not complete yet")
    while len(years) < WINDOW_YEARS and year in income and year in equity and year - 1 in equity:
        years.insert(0, year)
        year -= 1
    if len(years) < MIN_YEARS:
        return _refused(f"needs {MIN_YEARS} years of accounts in a row, has {len(years)}")

    first, latest = years[0] - 1, years[-1]
    as_of = _finite(metrics.get('insurer_as_of_year'))
    if as_of is None or as_of - latest > MAX_ACCOUNTS_AGE:
        return _refused(f"latest accounts are from {latest}")
    for y in [first, *years]:
        if equity[y] <= 0:
            return _refused(f"negative equity in {y}")

    tangible = _by_year(inputs.get('tangible_book')).get(latest)
    if tangible is None:
        return _refused("tangible book value unknown")
    if tangible < MIN_TANGIBLE_SHARE * equity[latest]:
        return _refused("book value is mostly goodwill and other intangibles")

    for y in years:
        change = equity[y] / equity[y - 1] - 1
        if change > MAX_EQUITY_RISE or change < MAX_EQUITY_FALL:
            return _refused(f"equity moved {change:+.0%} in {y}: accounts not comparable")

    returns = [income[y] / ((equity[y] + equity[y - 1]) / 2) for y in years]
    average = mean(returns)
    error = stdev(returns) / math.sqrt(len(returns))
    normal = min(average, median(returns), MAX_NORMAL_ROE)
    if normal - error <= 0:
        return _refused("returns too low or uneven to value")
    if returns[-1] < MIN_LATEST_ROE_SHARE * normal:
        return _refused(f"{latest} return on equity ({returns[-1]:.1%}) far below normal ({normal:.1%})")

    # Profit that never reaches book value or shareholders is the shape of hidden losses.
    # Unknown payouts can only lower this ratio, so they never cause a wrong pass. New shares
    # can raise it, and we do not hold them for every year, so the page says so.
    kept = equity[latest] - equity[first] + sum(
        abs(paid.get(y, 0.0)) for y in years for paid in (dividends, buybacks))
    profit = sum(income[y] for y in years)
    if profit <= 0:
        return _refused("no profit over the period")
    profit_kept = kept / profit
    payouts_known = all(y in dividends and y in buybacks for y in years)
    if profit_kept < MIN_PROFIT_KEPT and payouts_known:
        return _refused("reported profit did not reach book value")

    # Book and shares from the same balance sheet: dividing December's book by today's count
    # after a buyback overstates it. Today's count is the independent check on both.
    common = _by_year(inputs.get('common_equity')).get(latest)
    counted = _by_year(inputs.get('shares')).get(latest)
    today = _finite(metrics.get('shares_outstanding'))
    if common is None or common <= 0 or counted is None or counted <= 0 or today is None or today <= 0:
        return _refused("book value per share unknown")
    shares = counted * SHARE_UNITS.get(str(metrics.get('ticker', '')).upper(), 1)
    if abs(today / shares - 1) > MAX_SHARE_COUNT_CHANGE:
        return _refused("share count does not match the accounts")

    book = common / shares
    result = {
        'status': 'valued',
        'conservative': book * (normal - error) / CAUTIOUS_RATE,
        'base': book * normal / DISCOUNT_RATE,
        'optimistic': book * (average + error) / DISCOUNT_RATE,
        'book_value_per_share': book,
        'normal_roe': normal,
        'average_roe': average,
        'roe_error': error,
        'worst_roe': min(returns),
        'years': [years[0], latest],
        'profit_kept': profit_kept,
        'profit_check': ('nothing missing, but new share issues are not checked' if profit_kept >= MIN_PROFIT_KEPT
                         else 'not possible: payouts missing'),
        'caveat': CAVEAT,
    }
    if str(metrics.get('ticker', '')).upper() in CONGLOMERATES:
        result['caveat'] = f"{CONGLOMERATE_NOTE} {CAVEAT}"
    result['calculation_chain'] = [
        f"Return on equity {years[0]}-{latest}: average {average:.1%}, worst {min(returns):.1%}",
        f"Normal return = lower of average and middle year, capped at {MAX_NORMAL_ROE:.0%} = {normal:.1%}",
        f"Cautious = book ${book:,.2f} x ({normal:.1%} - {error:.1%} error) / {CAUTIOUS_RATE:.0%} "
        f"= ${result['conservative']:,.2f}",
        f"Base = book ${book:,.2f} x {normal:.1%} / {DISCOUNT_RATE:.0%} = ${result['base']:,.2f}",
        f"Optimistic = book ${book:,.2f} x ({average:.1%} + {error:.1%} error) / {DISCOUNT_RATE:.0%} "
        f"= ${result['optimistic']:,.2f}",
    ]
    return result
