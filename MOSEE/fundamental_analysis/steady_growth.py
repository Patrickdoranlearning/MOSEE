"""Conservative fallback for dispersion refusals only."""

import math
from statistics import median
from typing import Optional

import pandas as pd

from MOSEE.constants import LOW_INFLATION_CURRENCIES


def _annual(series, years):
    if series is None:
        return {}
    return {d.year: float(v) for d, v in series.items()
            if d.year in years and pd.notna(v) and math.isfinite(v)}


def _growth_failure(values, name):
    # Split an odd number of annual intervals halfway through the middle
    # interval, giving each half an equal share of that year's log growth.
    if values[-1] <= values[0]:
        return f'{name} did not grow'
    logs = [math.log(v) for v in values]
    mid = (logs[(len(logs) - 1) // 2] + logs[len(logs) // 2]) / 2
    third = (logs[-1] - logs[0]) / 3
    smaller = min(mid - logs[0], logs[-1] - mid)
    if smaller < third and not math.isclose(smaller, third, abs_tol=1e-14, rel_tol=0):
        return f'one half supplied less than a third of {name} growth'


def _split_failure(splits, start, end):
    # Statement counts can be as filed. Never infer a split from the counts
    # or apply a second adjustment to a source that may already reflect it.
    if splits is None or splits.empty:
        return 'split history unavailable'
    dates = splits.index.tz_localize(None)
    if dates.min() > start or dates.max() < end:
        return 'split history does not cover the share span'
    span = splits[(dates > start) & (dates <= end)]
    if span.empty or span.isna().any():
        return 'split history incomplete'
    if (span != 0).any():
        return 'split in share span, adjustment unverified'


def steady_growth_failure(window, years, currency, balance, splits, period_ends,
                          audit) -> Optional[str]:
    """Return the first failed condition, retaining evidence in the earnings audit."""
    if currency not in LOW_INFLATION_CURRENCIES:
        return 'unknown or unlisted reporting currency'
    if 'one_off_gains' not in window:
        return 'one-off gain adjustment unavailable'
    data = {key: _annual(window.get(key), years) for key in ('revenue', 'ebit', 'net_income')}
    run = []
    for year in reversed(years):
        if any(year not in row for row in data.values()):
            break
        run.append(year)
    run.reverse()
    audit['steady_growth_years'] = run
    if len(run) < 8:
        return 'fewer than eight consecutive years of revenue, EBIT and adjusted net income'
    labels = {'revenue': 'revenue', 'ebit': 'EBIT', 'net_income': 'adjusted net income'}
    series = {key: [row[y] for y in run] for key, row in data.items()}
    for key, values in series.items():
        if min(values) <= 0:
            return f'nonpositive {labels[key]}'
    for key, limit in [('revenue', .05), ('ebit', .15)]:
        values = series[key]
        declines = [(a, b) for a, b in zip(values, values[1:]) if b < a]
        if len(declines) > 1:
            return f'{labels[key]} fell more than once'
        if declines and declines[0][1] < declines[0][0] * (1 - limit):
            return f'{labels[key]} fell more than {limit:.0%}'
    for key, values in series.items():
        if values[-1] < values[-2]:
            return f'latest {labels[key]} fell'
    for key in ('revenue', 'ebit'):
        reason = _growth_failure(series[key], labels[key])
        if reason:
            return reason
    margins = [data['ebit'][y] / data['revenue'][y] for y in run]
    if margins[-1] > 1.25 * median(margins):
        return 'latest EBIT margin exceeds 1.25 times the median'

    def row(name):
        return _annual(balance.loc[name], years) if balance is not None and name in balance.index else {}

    # Never splice issued shares (which can include treasury stock) into
    # an outstanding-share series.
    shares = {**row('Common Stock Shares Outstanding'), **row('Ordinary Shares Number')}
    if not shares:
        shares = row('Share Issued')
    if not shares or max(shares) - min(shares) < 3:
        return 'share count missing or less than three years apart'
    start, end = min(shares), max(shares)
    if shares[start] <= 0 or shares[end] <= 0:
        return 'nonpositive share count'
    audit['share_span'] = [start, end]
    if period_ends is None:
        period_ends = {str(d.year): d for d in balance.columns}
    if not period_ends.get(str(start)) or not period_ends.get(str(end)):
        return 'share period ends unavailable'
    reason = _split_failure(splits, pd.Timestamp(period_ends[str(start)]), pd.Timestamp(period_ends[str(end)]))
    if reason:
        return reason
    if shares[end] > shares[start] * 1.02 ** (end - start):
        return 'share count grew more than 2% a year'

    assets = row('Goodwill And Other Intangible Assets')
    for year in balance.attrs.get('unverified_intangibles', []):
        assets.pop(year, None)
    goodwill, other = row('Goodwill'), row('Other Intangible Assets')
    for year in goodwill.keys() & other.keys():
        assets.setdefault(year, goodwill[year] + other[year])
    if not assets or max(assets) - min(assets) < 3:
        return 'goodwill and intangibles missing or less than three years apart'
    start, end = min(assets), max(assets)
    audit['intangibles_span'] = [start, end]
    # The change between two closing balances covers the years AFTER the opening close.
    span = range(start + 1, end + 1)
    if any(y not in data['net_income'] for y in span):
        return 'missing adjusted net income in the goodwill and intangibles span'
    if assets[end] - assets[start] > .25 * math.fsum(data['net_income'][y] for y in span):
        return 'rise in goodwill and intangibles exceeds 25% of adjusted net income'

    ebitda = _annual(window.get('ebitda'), years)
    recent = years[-5:]
    if any(y not in ebitda for y in recent):
        return 'five years of EBITDA unavailable'
    audit['normal_ebitda'] = min(ebitda[recent[-1]], math.fsum(ebitda[y] for y in recent) / 5)
    return None
