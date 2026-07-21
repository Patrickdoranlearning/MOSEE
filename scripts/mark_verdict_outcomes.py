#!/usr/bin/env python3
"""
MOSEE Verdict-Outcome Marker

Monthly job for the prospective validation ledger (mosee_verdict_outcomes).
For every OPEN outcome it fetches a dividend/split-adjusted native price series
from entry→today, converts to EUR total return with the composed native→EUR
cross rate (D3), applies daily-close triple-barrier first-touch logic (D4), and
either labels the row terminally (PT_HIT / STOP_HIT / EXPIRED) or records
marked-to-date progress. Every failure is recorded as a reasoned block — a row
is never silently stale and a label is never fabricated (D8).

Design: plans/PLAN-verdict-outcomes.md §3.

Usage:
    python scripts/mark_verdict_outcomes.py

Environment Variables Required:
    POSTGRES_URL - PostgreSQL connection URL (Vercel Postgres)

ALL yfinance access is routed through the shared rate limiter.
"""

import os
import sys
from pathlib import Path
from datetime import date, datetime, timedelta
from typing import Dict, Any, List, Optional, Tuple

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

import pandas as pd
import yfinance as yf

# Load environment variables from .env file if present
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # dotenv is optional

from MOSEE.db_client import MOSEEDatabaseClient, init_database
from MOSEE.data_retrieval import rate_limiter
from MOSEE.data_retrieval.rate_limiter import with_rate_limit
from MOSEE.data_retrieval.market_data import normalize_currency_code

# First touch is detected retrospectively at daily-close resolution (D4). Batch
# price fetches use ~50-ticker chunks (cheap-on-API mandate); tickers missing
# from a batch fall back to single rate-limited fetches.
BATCH_CHUNK = 50

# Silent-failure guard (review finding I7): if more than this fraction of OPEN
# rows end up blocked, exit non-zero so the workflow surfaces the problem.
MAX_BLOCKED_RATE = 0.20

# D8: at or above this many consecutive monthly blocks, a row joins the loud
# review list (ambiguous no-data — never auto-inferred as DELISTED/ACQUIRED).
REVIEW_BLOCK_THRESHOLD = 2


# ============================================================================
# Rate-limited yfinance access (ALL network fetches go through here)
# ============================================================================

@with_rate_limit
def _download_adjusted(tickers, start: str, end: str):
    """Dividend/split-adjusted daily closes (auto_adjust=True). group_by='ticker'
    so a multi-ticker response is keyed by ticker at column level 0."""
    return yf.download(
        tickers, start=start, end=end,
        auto_adjust=True, progress=False, group_by='ticker',
    )


@with_rate_limit
def _download_fx(pair: str, start: str, end: str):
    """FX pair daily closes. FX has no splits/dividends → auto_adjust=False."""
    return yf.download(pair, start=start, end=end, auto_adjust=False, progress=False)


# ============================================================================
# Series helpers
# ============================================================================

def _naive_index(idx) -> pd.DatetimeIndex:
    """Normalize any DatetimeIndex to tz-naive, midnight-stamped dates so equity
    and FX series align by calendar date."""
    idx = pd.DatetimeIndex(idx)
    if idx.tz is not None:
        idx = idx.tz_localize(None)
    return idx.normalize()


def _extract_close_single(df) -> Optional[pd.Series]:
    """Pull the 'Close' series out of a single-ticker download (handles both flat
    and MultiIndex column shapes)."""
    if df is None or getattr(df, 'empty', True):
        return None
    cols = df.columns
    if isinstance(cols, pd.MultiIndex):
        if 'Close' in cols.get_level_values(0):
            s = df.xs('Close', axis=1, level=0).iloc[:, 0]
        elif 'Close' in cols.get_level_values(-1):
            s = df.xs('Close', axis=1, level=-1).iloc[:, 0]
        else:
            return None
    else:
        if 'Close' not in cols:
            return None
        s = df['Close']
    s = s.dropna()
    if s.empty:
        return None
    s.index = _naive_index(s.index)
    return s[~s.index.duplicated(keep='last')].sort_index()


def _extract_close_batch(df, ticker: str) -> Optional[pd.Series]:
    """Pull one ticker's 'Close' out of a group_by='ticker' batch response."""
    if df is None or getattr(df, 'empty', True):
        return None
    cols = df.columns
    if isinstance(cols, pd.MultiIndex):
        lvl0 = cols.get_level_values(0)
        lvl_last = cols.get_level_values(-1)
        if ticker in lvl0:
            sub = df[ticker]
            if 'Close' not in sub.columns:
                return None
            s = sub['Close']
        elif ticker in lvl_last and ('Close', ticker) in cols:
            s = df[('Close', ticker)]
        else:
            return None
        s = s.dropna()
        if s.empty:
            return None
        s.index = _naive_index(s.index)
        return s[~s.index.duplicated(keep='last')].sort_index()
    # Single-ticker chunk collapses to flat columns.
    return _extract_close_single(df)


def fetch_price_series(
    tickers: List[str], start: date, end: date
) -> Dict[str, Tuple[pd.Series, str]]:
    """Adjusted native close series per ticker. Batched, with single-ticker
    rate-limited fallback for anything missing from a batch. Returns
    {ticker: (series, mark_source)}; tickers with no data are simply absent."""
    out: Dict[str, Tuple[pd.Series, str]] = {}
    start_s = str(start)
    end_s = str(end + timedelta(days=1))  # yfinance end is exclusive

    for i in range(0, len(tickers), BATCH_CHUNK):
        chunk = tickers[i:i + BATCH_CHUNK]
        try:
            df = _download_adjusted(chunk, start_s, end_s)
        except Exception as e:
            print(f"  [warn] batch price download failed ({chunk[0]}...): {e}")
            df = None
        if df is not None:
            for t in chunk:
                s = _extract_close_batch(df, t)
                if s is not None and not s.empty:
                    out[t] = (s, 'yfinance_batch')

    missing = [t for t in tickers if t not in out]
    if missing:
        print(f"  {len(missing)} ticker(s) missing from batches — single fallback...")
    for t in missing:
        try:
            df = _download_adjusted(t, start_s, end_s)
            s = _extract_close_single(df)
        except Exception as e:
            print(f"  [warn] single price download failed ({t}): {e}")
            s = None
        if s is not None and not s.empty:
            out[t] = (s, 'yfinance_single')

    return out


def fetch_fx_history(pair: str, start: date, end: date) -> Optional[pd.Series]:
    """Daily FX Close series for a pair like 'GBPUSD=X'. None on failure."""
    try:
        df = _download_fx(pair, str(start), str(end + timedelta(days=1)))
    except Exception as e:
        print(f"  [warn] FX history failed for {pair}: {e}")
        return None
    return _extract_close_single(df)


def fetch_adjusted_single(ticker: str, start: date, end: date) -> Optional[pd.Series]:
    """Adjusted close series for one ticker (used for benchmarks)."""
    try:
        df = _download_adjusted(ticker, str(start), str(end + timedelta(days=1)))
    except Exception as e:
        print(f"  [warn] adjusted download failed for {ticker}: {e}")
        return None
    return _extract_close_single(df)


def _fx_on_index(fx_close: Optional[pd.Series], target_index) -> Optional[pd.Series]:
    """Reindex an FX Close series onto a trading-day index with a 7-CALENDAR-day
    forward-fill cap (D3). Gaps wider than 7 days stay NaN → those dates are
    unmarkable, never bridged."""
    if fx_close is None or fx_close.empty:
        return None
    fx = fx_close.copy()
    fx.index = _naive_index(fx.index)
    fx = fx[~fx.index.duplicated(keep='last')].sort_index()
    daily = pd.date_range(
        min(fx.index.min(), target_index.min()), target_index.max(), freq='D'
    )
    fx_daily = fx.reindex(daily).ffill(limit=7)
    return fx_daily.reindex(target_index)


def native_eur_series(
    ccy: str,
    ccy_usd: Optional[pd.Series],
    eur_usd: Optional[pd.Series],
    target_index,
) -> Optional[pd.Series]:
    """Daily native→EUR rate aligned to target_index.
    EUR per native = (USD per native) / (USD per EUR) = ccy_usd / eur_usd.
    EUR ticker → 1.0; USD ticker → 1/eur_usd. None if a required leg is missing
    (never fabricate a rate)."""
    eur_usd_d = _fx_on_index(eur_usd, target_index)
    if eur_usd_d is None:
        return None
    if ccy == 'EUR':
        return pd.Series(1.0, index=target_index)
    if ccy == 'USD':
        return 1.0 / eur_usd_d
    native_usd_d = _fx_on_index(ccy_usd, target_index)
    if native_usd_d is None:
        return None
    return native_usd_d / eur_usd_d


def max_drawdown(prices: pd.Series) -> Optional[float]:
    """Worst peak-to-trough of an EUR price series (fraction ≤ 0)."""
    p = prices.dropna()
    if p.empty:
        return None
    running_max = p.cummax()
    dd = p / running_max - 1.0
    return float(dd.min())


def series_return(
    s: Optional[pd.Series], start_ts: pd.Timestamp, end_ts: pd.Timestamp
) -> Optional[float]:
    """Total return of a series from its first valid point ≥ start to its last
    valid point ≤ end. None if the window can't be established."""
    if s is None or s.empty:
        return None
    sv = s.dropna()
    a = sv[sv.index >= start_ts]
    b = sv[sv.index <= end_ts]
    if a.empty or b.empty:
        return None
    base = float(a.iloc[0])
    last = float(b.iloc[-1])
    if base > 0:
        return last / base - 1.0
    return None


# ============================================================================
# Per-row marking
# ============================================================================

def process_row(
    client: MOSEEDatabaseClient,
    row: Dict[str, Any],
    native_close: Optional[pd.Series],
    mark_source: str,
    ccy_usd: Optional[pd.Series],
    eur_usd: Optional[pd.Series],
    benchmark_eur: Optional[pd.Series],
    today: date,
    counters: Dict[str, Any],
    review: List[Tuple[str, str, str, int]],
) -> None:
    """Mark or label a single OPEN outcome. Any gap/failure → reasoned block."""
    oid = str(row['id'])
    ticker = row['ticker']
    entry_date = row['entry_analysis_date']
    expiry_date = row['expiry_date']
    barrier_up = float(row['barrier_up'])
    barrier_down = float(row['barrier_down'])
    ccy = normalize_currency_code(row['entry_currency']) if row.get('entry_currency') else None
    prev_blocked = int(row.get('consecutive_blocked_marks') or 0)

    def block(reason: str) -> None:
        client.mark_outcome_blocked(oid, reason)
        counters['blocked'][reason] = counters['blocked'].get(reason, 0) + 1
        counters['blocked_total'] += 1
        # D8: ambiguous no-data — surface for manual review, never auto-resolve.
        if prev_blocked + 1 >= REVIEW_BLOCK_THRESHOLD:
            review.append((ticker, oid, reason, prev_blocked + 1))

    # Empty price response is ambiguous (throttle vs. delist) — block, never guess.
    if native_close is None or native_close.empty:
        block('no_price_data')
        return
    if ccy is None:
        block('missing_entry_currency')
        return

    entry_ts = pd.Timestamp(entry_date)
    expiry_ts = pd.Timestamp(expiry_date)
    today_ts = pd.Timestamp(today)

    native_eur = native_eur_series(ccy, ccy_usd, eur_usd, native_close.index)
    if native_eur is None:
        block(f'missing_fx:{ccy}')
        return

    eur_price = (native_close * native_eur).dropna()
    eur_from_entry = eur_price[eur_price.index >= entry_ts]
    if eur_from_entry.empty:
        block(f'missing_fx:{ccy}')
        return
    eur_price_0 = float(eur_from_entry.iloc[0])
    if not (eur_price_0 > 0):
        block('missing_entry_fx')
        return

    # Opportunistic entry-FX backfill: a historical lookup at the entry date, not
    # fabrication. Guarded client-side to rows still carrying NULL entry FX.
    if row.get('fx_native_to_eur') is None:
        try:
            fx_at_entry = float(native_eur.reindex([eur_from_entry.index[0]]).iloc[0])
        except (TypeError, ValueError):
            fx_at_entry = None
        if fx_at_entry is not None and fx_at_entry == fx_at_entry and fx_at_entry > 0:
            if client.backfill_entry_fx(oid, fx_native_to_eur=fx_at_entry):
                counters['backfilled'] += 1

    # EUR total-return series from the entry basis (D2: single-series ratio, so
    # the trading-currency minor-unit factor cancels out).
    window_end = min(today_ts, expiry_ts)
    r = ((eur_from_entry / eur_price_0) - 1.0)
    r = r[r.index <= window_end].dropna()
    if r.empty:
        block(f'missing_fx:{ccy}')
        return

    # First touch at daily-close granularity (D4): earliest touch wins.
    pt = r[r >= barrier_up]
    stop = r[r <= barrier_down]
    pt_date = pt.index.min() if not pt.empty else None
    stop_date = stop.index.min() if not stop.empty else None

    label: Optional[str] = None
    label_ts: Optional[pd.Timestamp] = None
    if pt_date is not None and (stop_date is None or pt_date <= stop_date):
        label, label_ts = 'PT_HIT', pt_date
    elif stop_date is not None:
        label, label_ts = 'STOP_HIT', stop_date
    elif today_ts >= expiry_ts:
        # Neither barrier by expiry → EXPIRED at the last trading day ≤ expiry.
        label, label_ts = 'EXPIRED', r.index.max()

    if label is not None:
        terminal_return = float(r.loc[label_ts])
        mdd = max_drawdown(eur_from_entry[eur_from_entry.index <= label_ts])
        bench_ret = series_return(benchmark_eur, entry_ts, label_ts)
        client.label_outcome(
            oid,
            status=label,
            label_date=label_ts.date(),
            time_to_barrier_days=int((label_ts.date() - entry_date).days),
            terminal_return=terminal_return,
            max_drawdown=mdd,
            benchmark_return=bench_ret,
            mark_source=mark_source,
        )
        counters['labeled'][label] = counters['labeled'].get(label, 0) + 1
    else:
        last_ts = r.index.max()
        mdd = max_drawdown(eur_from_entry[eur_from_entry.index <= last_ts])
        client.mark_outcome_progress(
            oid,
            last_mark_date=last_ts.date(),
            last_return=float(r.loc[last_ts]),
            max_drawdown=mdd,
            mark_source=mark_source,
        )
        counters['marked'] += 1


# ============================================================================
# Main
# ============================================================================

def main() -> None:
    postgres_url = os.environ.get("POSTGRES_URL") or os.environ.get("DATABASE_URL")
    if not postgres_url:
        print("ERROR: POSTGRES_URL environment variable is required.")
        sys.exit(1)

    print(f"MOSEE Verdict-Outcome Marker — {datetime.now().strftime('%Y-%m-%d %H:%M')}")

    print("Initializing database...")
    try:
        init_database()
    except Exception as e:
        print(f"  ✗ Failed to initialize database: {e}")
        sys.exit(1)

    client = MOSEEDatabaseClient()
    open_rows = client.get_open_outcomes()
    total = len(open_rows)
    if total == 0:
        print("No OPEN outcomes to mark. Done.")
        return
    print(f"  {total} OPEN outcome(s) across "
          f"{len({r['ticker'] for r in open_rows})} ticker(s)")

    rate_limiter.reset_fetch_stats()
    today = date.today()
    tickers = sorted({r['ticker'] for r in open_rows})
    min_entry = min(r['entry_analysis_date'] for r in open_rows)

    # ── Price series (batched + single fallback) ──
    print("Fetching adjusted price series...")
    price = fetch_price_series(tickers, min_entry, today)

    # ── FX histories (one per distinct currency + EURUSD) ──
    print("Fetching FX histories...")
    eur_usd = fetch_fx_history('EURUSD=X', min_entry, today)
    currencies = sorted(
        {normalize_currency_code(r['entry_currency'])
         for r in open_rows if r.get('entry_currency')}
        - {'USD', 'EUR'}
    )
    ccy_usd_map: Dict[str, Optional[pd.Series]] = {}
    for c in currencies:
        ccy_usd_map[c] = fetch_fx_history(f'{c}USD=X', min_entry, today)

    # ── Benchmarks (per distinct benchmark_ticker; ACWI is USD-quoted) ──
    print("Fetching benchmark series...")
    benchmarks = sorted({r.get('benchmark_ticker') or 'ACWI' for r in open_rows})
    bench_eur: Dict[str, Optional[pd.Series]] = {}
    for b in benchmarks:
        bser = fetch_adjusted_single(b, min_entry, today)
        if bser is not None:
            ne = native_eur_series('USD', None, eur_usd, bser.index)
            bench_eur[b] = (bser * ne) if ne is not None else None
        else:
            bench_eur[b] = None

    # ── Mark each row ──
    print("Marking outcomes...")
    counters: Dict[str, Any] = {
        'marked': 0, 'labeled': {}, 'blocked': {}, 'blocked_total': 0, 'backfilled': 0,
    }
    review: List[Tuple[str, str, str, int]] = []

    for r in open_rows:
        ccy = normalize_currency_code(r['entry_currency']) if r.get('entry_currency') else None
        series, src = price.get(r['ticker'], (None, 'yfinance_batch'))
        ccy_usd = ccy_usd_map.get(ccy)
        b_eur = bench_eur.get(r.get('benchmark_ticker') or 'ACWI')
        process_row(client, r, series, src, ccy_usd, eur_usd, b_eur,
                    today, counters, review)

    # ── Summary ──
    labeled_total = sum(counters['labeled'].values())
    blocked_total = counters['blocked_total']
    blocked_rate = blocked_total / total if total else 0.0
    fetch_stats = rate_limiter.get_fetch_stats()

    print("")
    print("=" * 64)
    print("MARKING SUMMARY")
    print("=" * 64)
    print(f"  OPEN rows processed:     {total}")
    print(f"  Progressed (still OPEN): {counters['marked']}")
    print(f"  Labeled (terminal):      {labeled_total}")
    for status, count in sorted(counters['labeled'].items()):
        print(f"    - {status}: {count}")
    print(f"  Entry-FX backfilled:     {counters['backfilled']}")
    print(f"  Blocked:                 {blocked_total} ({blocked_rate:.0%})")
    for reason, count in sorted(counters['blocked'].items(), key=lambda kv: kv[1], reverse=True):
        print(f"    - {reason}: {count}")
    print(f"  yfinance requests made:  {fetch_stats.get('requests', 0)}")
    print(f"  Served from cache:       {fetch_stats.get('cache_hits', 0)}")
    print("=" * 64)

    if review:
        print("")
        print(f"⚠  REVIEW LIST — {len(review)} row(s) blocked ≥{REVIEW_BLOCK_THRESHOLD} "
              f"consecutive marks (possible delisting/acquisition — resolve manually,")
        print("   never auto-inferred from silence):")
        for ticker, oid, reason, count in review:
            print(f"    - {ticker} [{oid}] {reason} (x{count})")

    # Silent-failure guard (I7): a high blocked-rate fails the job loudly.
    if blocked_rate > MAX_BLOCKED_RATE:
        print("")
        print(f"✗ Blocked rate {blocked_rate:.0%} exceeds {MAX_BLOCKED_RATE:.0%} "
              f"threshold — failing the run for review.")
        sys.exit(1)

    print("")
    print("✓ Marking run complete.")


if __name__ == "__main__":
    main()
