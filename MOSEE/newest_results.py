"""
What has the company reported since the yearly accounts MOSEE uses, and what does it do?

Read from the company information Yahoo already sends for every stock, so it costs no request.
For the stock page and FAF only: never a rating and never a value. Yahoo covers companies
that report every half-year here, which its quarterly statements often do not.
"""
import math
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, Optional

from MOSEE.data_retrieval.market_data import normalize_currency_code

NEWER_DAYS = 45    # year ends are written a few days apart (52-week years), and no period is this short
STALE_DAYS = 550   # older than this, Yahoo has stopped following the company
MAX_GROWTH = 10.0  # eleven times as much is a tiny base or a mistake, and says nothing
MAX_SUMMARY = 1500


def _number(value: Any) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def _growth(value: Any) -> Optional[float]:
    growth = _number(value)
    return growth if growth is not None and abs(growth) <= MAX_GROWTH else None


def business_summary(text: Any) -> Optional[str]:
    """Yahoo's description, cut at the end of a sentence where it is very long."""
    if not isinstance(text, str) or not text.strip():
        return None
    words = ' '.join(text.split())
    if len(words) <= MAX_SUMMARY:
        return words
    cut = words[:MAX_SUMMARY]
    end = cut.rfind('. ')
    return cut[:end + 1] if end > 0 else cut.rstrip() + '…'


def newest_results(info: Optional[Dict[str, Any]], accounts_end: date, currency: str,
                   to_usd: float, today: date) -> Optional[Dict[str, Any]]:
    """
    The newest period Yahoo knows of. None when it has no usable date, or is behind the accounts.

    Growth is against the same months a year before. Amounts are in USD at the rate used for
    the accounts, and are left out when Yahoo names another currency than the accounts are in.
    """
    info = info or {}
    seconds = _number(info.get('mostRecentQuarter'))
    if seconds is None:
        return None
    as_of = datetime.fromtimestamp(seconds, tz=timezone.utc).date()
    # Behind MOSEE's own accounts, its "last 12 months" are older than the year MOSEE has.
    if as_of > today or today - as_of > timedelta(days=STALE_DAYS) or accounts_end - as_of > timedelta(days=NEWER_DAYS):
        return None

    rate = _number(to_usd)
    same = normalize_currency_code(info.get('financialCurrency')) == normalize_currency_code(currency)

    def usd(name: str) -> Optional[float]:
        value = _number(info.get(name))
        return value * rate if value is not None and same and rate is not None and rate > 0 else None

    cash, debt = usd('totalCash'), usd('totalDebt')
    return {
        'as_of': as_of.isoformat(),
        'accounts_to': accounts_end.isoformat(),
        'newer': as_of - accounts_end > timedelta(days=NEWER_DAYS),
        'sales_growth': _growth(info.get('revenueGrowth')),
        'profit_growth': _growth(info.get('earningsQuarterlyGrowth')),
        'sales_12m': usd('totalRevenue'),
        'profit_12m': usd('netIncomeToCommon'),
        'net_cash': cash - debt if cash is not None and debt is not None else None,
    }
