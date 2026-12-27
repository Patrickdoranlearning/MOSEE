"""
Hold a stock back while Yahoo's share count has not caught up with a split.

Yahoo re-bases prices the morning a split takes effect, but can take days to update the
share count. In between, market value is wrong by the split factor and every per-share
value by the same amount: on 23 December 2026 Bosch India read as worth $143 at a $30
price when it was worth about $7.
"""

import math
from datetime import date, timedelta
from typing import Dict, Iterable, Optional

HOLD_DAYS = 30          # later, Yahoo has restated the old accounts to the new count
MIN_FACTOR = 1.2        # smaller stock dividends move a value by less than the method's own error
TOLERANCE = 0.10        # share issues and buybacks since the accounts


class SplitPending(Exception):
    """The price reflects a split that the share count does not. Try again tomorrow."""


def _positive(value) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and number > 0 else None


def take_events(frame, end: date):
    """
    Move the split dates of a yfinance download into frame.attrs['splits'], and the dividends
    per share, in the quoted unit, into frame.attrs['dividends'].

    The download must reach two days past `end`: yfinance drops events dated on its own end
    date, the day of the split is the day that matters, and in Asia that can already be
    tomorrow. Returns the prices a download to `end` without events would have given:
    nothing from `end` onwards, and no row of blank or zero prices that yfinance keeps
    only because it carries an event.
    """
    if frame is None or not hasattr(frame, 'columns') or frame.empty:
        return frame
    names = frame.columns.get_level_values(0)
    events = names.isin(['Dividends', 'Stock Splits', 'Capital Gains'])
    splits = {}
    for column in frame.loc[:, names == 'Stock Splits'].items():
        splits.update({day.date(): float(f) for day, f in column[1].items() if _positive(f)})
    # Yahoo's library writes a dividend in another currency as text, '0.5 USD'. One payment that
    # cannot be read makes the whole record unknown: a gap in it would look like a cut.
    dividends = {} if (names == 'Dividends').any() else None
    for column in frame.loc[:, names == 'Dividends'].items():
        for day, paid in column[1].dropna().items():
            if _positive(paid):
                if dividends is not None:
                    dividends[day.date()] = float(paid)
            elif paid != 0:
                dividends = None
    happened = frame.loc[:, events].fillna(0).ne(0).any(axis=1)
    prices = frame.loc[:, ~events]
    quoted = prices.loc[:, prices.columns.get_level_values(0) != 'Volume'].fillna(0).ne(0).any(axis=1)
    prices = prices[(quoted | ~happened) & (prices.index.date < end)].copy()
    if hasattr(prices.columns, 'remove_unused_levels'):
        prices.columns = prices.columns.remove_unused_levels()
    prices.attrs['splits'] = splits
    prices.attrs['dividends'] = dividends  # None if not known, empty if there were none
    return prices


def check_share_count(splits: Optional[Dict[date, float]], accounts_count,
                      todays_counts: Iterable, today: date) -> None:
    """Raise SplitPending if a recent split is not yet in every share count we use."""
    recent = {day: f for day, f in (splits or {}).items()
              if today - timedelta(days=HOLD_DAYS) <= day <= today + timedelta(days=1)}
    factor = math.prod(recent.values())
    if 1 / MIN_FACTOR < factor < MIN_FACTOR:
        return

    before = _positive(accounts_count)
    counts = [_positive(c) for c in todays_counts]
    if before is not None and counts and None not in counts:
        # Yahoo's event can understate the change (Bosch: 5 listed, 20 real), so the count
        # must have moved at least this far, not exactly this far.
        moved = [c / before for c in counts]
        if factor > 1 and min(moved) >= factor * (1 - TOLERANCE):
            return
        if factor < 1 and max(moved) <= factor * (1 + TOLERANCE):
            return
    day = max(recent)
    raise SplitPending(f"Share split on {day.day} {day:%b %Y}: Yahoo's share count has not caught up yet. "
                       f"Try again in a few days.")
