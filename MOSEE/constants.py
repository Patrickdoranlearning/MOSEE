"""
MOSEE shared constants.

Values that MUST have exactly one definition because more than one caller depends
on them agreeing. A constant that is copy-pasted into several entry scripts is a
divergence waiting to happen — see PRICE_LOOKBACK_YEARS below.
"""

from datetime import date, timedelta
from typing import Optional

# The whole string must match. Keep in step with web/src/lib/ticker.ts.
TICKER_PATTERN = r'[A-Z0-9][A-Z0-9.&-]{0,14}'

# Annual base rate for projected cash flows and range scenarios.
DISCOUNT_RATE = 0.10

# Eligibility depends on the original statement currency, before FX conversion.
LOW_INFLATION_CURRENCIES = frozenset({
    'USD', 'EUR', 'GBP', 'GBp', 'JPY', 'CHF', 'SEK', 'DKK', 'NOK',
    'CAD', 'AUD', 'NZD', 'SGD', 'HKD', 'TWD', 'KRW', 'ILS',
})


# ---------------------------------------------------------------------------
# Price-history window
# ---------------------------------------------------------------------------
# How far back price history is fetched, in years.
#
# This used to be a hardcoded "2020-01-01" literal in FOUR entry scripts
# (run_weekly_analysis, run_on_demand, run_local_report, run_test_analysis).
# That is a real hazard, not a style problem: run_single_analysis takes
# start_date as a parameter, so the engine cannot defend itself. If the weekly
# run and the on-demand run disagree about the window, an on-demand re-analyse
# upserts over the weekly row with a differently-windowed drawdown and the
# "single analysis engine" guarantee is silently broken.
#
# The window is a LOOKBACK, not a fixed date, so it does not quietly shrink as
# the years pass (by 2030 the old literal would have been a 10-year window
# labelled as five).
#
# 15 years is chosen so a "previous major high" can predate the 2020 COVID
# trough and the 2021-22 peak — a drawdown measured against a window that only
# starts in 2020 cannot see a 2018 high, which is exactly the measurement the
# Quality Capitulation screen depends on.
PRICE_LOOKBACK_YEARS = 15

# Days per year used only to turn the lookback into a start date. Deliberately
# 365.25 so leap years do not drift the window over long lookbacks.
_DAYS_PER_YEAR = 365.25


def price_history_start_date(end_date: Optional[str] = None,
                             lookback_years: int = PRICE_LOOKBACK_YEARS) -> str:
    """
    Return the price-history start date (YYYY-MM-DD) for a given end date.

    Args:
        end_date: End of the window as 'YYYY-MM-DD'. Defaults to today.
        lookback_years: Override the shared lookback (tests and one-off scripts
            only — production paths should take the default so every dispatch
            route agrees).

    Returns:
        'YYYY-MM-DD' start date.

    Never raises on a malformed end_date; falls back to today so a bad argument
    degrades the window rather than killing the run.
    """
    try:
        if end_date:
            parts = [int(p) for p in str(end_date).split("-")[:3]]
            end = date(parts[0], parts[1], parts[2])
        else:
            end = date.today()
    except (ValueError, IndexError, TypeError):
        end = date.today()

    start = end - timedelta(days=int(lookback_years * _DAYS_PER_YEAR))
    return start.strftime("%Y-%m-%d")

# Methodology-version stamp (PLAN-bagger-methodology, task 1.8). Merged into
# mosee_analysis_runs.scope at run start so PLAN-verdict-outcomes' enrollment can
# segment cohorts pre/post overhaul (the Phase-2 verdict-flip burst and the
# quality_score semantic change must not pollute LdP's outcome statistics). Each
# later phase bumps this constant: bagger-p1 -> bagger-p2 -> ... -> bagger-p4.
# The website labels ratings with no stamp, or a "bagger" one, as old rules
# (IS_OLD_RULES in web/src/lib/db.ts), so every entry script must write it.
METHODOLOGY_VERSION = "half-value-3"

# The buy price (Patrick, 2026-12-27): pay at most 50c for each 1 euro of middle
# value, the same for every stock, and only for grade C or better. The deeper line
# is where a BUY becomes a STRONG BUY. Defined once, here.
BUY_PRICE_FRACTION = 0.50
DEEP_DISCOUNT_FRACTION = 0.35
# A buy price is never above this many times the cautious value (Patrick, 2026-12-27).
# A cheap stock over the limit is WATCHLIST, not REDUCE or SELL.
MAX_BUY_OVER_CAUTIOUS = 1.50
# A company that makes money is never REDUCE or SELL until its price is over this many
# times the middle value. One cent past the buy price is no reason to sell (Patrick, 2026-12-27).
SELL_OVER_MIDDLE = 1.50
MIN_BUY_QUALITY = 60  # grade C on the one grade scale (_calculate_quality_grade)
