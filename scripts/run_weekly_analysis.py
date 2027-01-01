#!/usr/bin/env python3
"""
MOSEE Market Analysis Runner

Runs the MOSEE stock analysis and saves results to Postgres.

Two modes:
  - Rolling (MOSEE_ROLLING=1) — what .github/workflows/market-refresh.yml runs every
    day. Takes the stocks that are due a refresh, longest-waiting first, and stops
    cleanly when its time budget is spent. Tomorrow's run carries on from there, so
    the full 8,392-stock universe never has to fit in one 6h GitHub job and a crash
    costs nothing but that day's remainder.
  - Batch (default) — one pass over a filtered list, for manual/local use.

Usage:
    python scripts/run_weekly_analysis.py
    
Environment Variables Required:
    POSTGRES_URL - PostgreSQL connection URL (Vercel Postgres)
    
Optional:
    MOSEE_DEBUG - Set to "1" to analyze fewer stocks for testing
    MOSEE_ROLLING - Set to "1" for rolling mode
    MOSEE_REFRESH_DAYS - Rolling: days before an analysed stock is due again (28)
    MOSEE_TIME_BUDGET_MINUTES - Rolling: stop starting new stocks after this (300)
    MOSEE_DB_LIMIT_MB - Stop before the database reaches its plan's size limit
"""

import os
import sys
import time
import hashlib
from collections import Counter
from pathlib import Path
from datetime import datetime, timedelta, timezone
from typing import Collection, Dict, Any, Optional, List, Tuple

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

import pandas as pd

# Load environment variables from .env file if present
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # dotenv is optional

from MOSEE.db_client import MOSEEDatabaseClient, init_database
# Single source of truth for per-ticker analysis (shared with run_on_demand.py
# and run_local_report.py). Re-exported here so existing callers that import
# `run_single_analysis` from this module (e.g. scripts/run_test_analysis.py)
# keep working.
from MOSEE.analysis_runner import run_single_analysis
from MOSEE.constants import METHODOLOGY_VERSION, price_history_start_date
from MOSEE.data_retrieval import rate_limiter
from MOSEE.sources import SourceUnavailable, forget, require_all_sources
from MOSEE.splits import SplitPending
from MOSEE.data_retrieval.market_data import (
    SUPPORTED_CURRENCIES,
    get_exchange_rate_to_usd,
    normalize_currency_code,
)

# Circuit breaker: abort the run if this many tickers in a row return no data.
# A long unbroken run of empty responses almost always means we have been
# IP-blocked / silently rate-limited, at which point every remaining ticker
# would burn as "no data" and pollute the run. Failing loudly is better than
# silently producing a mostly-empty run that looks green.
MAX_CONSECUTIVE_FAILURES = 25

# Above this per-run failure fraction the run is marked failed and exits non-zero
# even if the circuit breaker never tripped (e.g. widespread but non-consecutive
# failures).
MAX_FAILURE_RATE = 0.5

# A database that rejects this many saves in a row is full or unreachable. The
# no-data breaker cannot see this: the downloads themselves are succeeding.
MAX_CONSECUTIVE_SAVE_FAILURES = 5

# Stop when the database passes this share of MOSEE_DB_LIMIT_MB. A full
# database rejects ALL writes, which would also break the website's own tables.
DB_STOP_FRACTION = 0.9
SAVE_FAILED = 'database save failed'
DB_SIZE_CHECK_EVERY = 25

# ~10% of the universe file is delisted. Each failure in a row pushes the next
# attempt further out, but never to "never": symbols do get relisted. The first
# retry is next-day, so a passing network fault costs a live stock one day.
FAILURE_RETRY_DAYS = (1, 7, 28, 90)

# Largest first, so the stocks that matter most fill in first on a cold start.
CAP_ORDER = {
    cap: rank for rank, cap in enumerate(
        ["mega", "extra_large", "large", "medium", "small", "extra_small"])
}

# Legacy production defaults — the 7-country × mega/large universe (1,037 tickers)
# that every run selected before full-market semantics existed. `run_analysis`
# falls back to these when countries/cap_sizes are unset, so an unset + not-full
# invocation keeps today's behavior byte-for-byte.
DEFAULT_COUNTRIES = [
    "United States", "United Kingdom", "Canada", "Germany", "France",
    "Japan", "Australia",
]
DEFAULT_CAP_SIZES = ["mega", "large"]

# Sentinel meaning "no country/cap filter" — every row (Russia still excluded
# unconditionally as a guard). MOSEE_COUNTRIES=all / MOSEE_CAPS=all and a bare
# MOSEE_FULL=1 all resolve to this.
FILTER_ALL = "all"


def _parse_filter_env(raw: Optional[str]) -> Optional[List[str]]:
    """
    Parse a MOSEE_COUNTRIES / MOSEE_CAPS env value into a filter argument.

    Returns:
        None          — env unset/blank: caller decides (full → all, else legacy).
        FILTER_ALL    — the literal 'all' (case-insensitive): lift the filter.
        list[str]     — a comma-separated allow-list (trimmed, blanks dropped).
    """
    if raw is None:
        return None
    raw = raw.strip()
    if not raw:
        return None
    if raw.lower() == FILTER_ALL:
        return FILTER_ALL
    values = [part.strip() for part in raw.split(",")]
    values = [v for v in values if v]
    return values or None


def resolve_filters(
    full_market: bool,
    countries_env: Optional[str],
    caps_env: Optional[str],
) -> Tuple[Optional[List[str]], Optional[List[str]], str, str]:
    """
    Resolve the effective country / cap-size filters from env + full-market flag.

    Precedence (per PLAN-universe-coverage Phase 1):
      1. An explicit MOSEE_COUNTRIES / MOSEE_CAPS value always wins (comma list
         or 'all'), whether or not MOSEE_FULL is set.
      2. Otherwise MOSEE_FULL=1 implies 'all' / 'all' (real full-market mode).
      3. Otherwise (unset + not full) → today's legacy defaults, byte-for-byte.

    Returns (countries, cap_sizes, countries_label, caps_label) where each filter
    is None to mean "lift the filter" (all rows, Russia still excluded downstream)
    and a list to mean an allow-list. The labels are human-readable for logging.
    """
    parsed_countries = _parse_filter_env(countries_env)
    parsed_caps = _parse_filter_env(caps_env)

    if parsed_countries == FILTER_ALL:
        countries: Optional[List[str]] = None
        countries_label = "ALL"
    elif isinstance(parsed_countries, list):
        countries = parsed_countries
        countries_label = ", ".join(parsed_countries)
    elif full_market:
        countries = None
        countries_label = "ALL (full-market)"
    else:
        countries = list(DEFAULT_COUNTRIES)  # copy: callers must never mutate the module constant
        countries_label = ", ".join(DEFAULT_COUNTRIES) + " (legacy default)"

    if parsed_caps == FILTER_ALL:
        cap_sizes: Optional[List[str]] = None
        caps_label = "ALL"
    elif isinstance(parsed_caps, list):
        cap_sizes = parsed_caps
        caps_label = ", ".join(parsed_caps)
    elif full_market:
        cap_sizes = None
        caps_label = "ALL (full-market)"
    else:
        cap_sizes = list(DEFAULT_CAP_SIZES)  # copy: callers must never mutate the module constant
        caps_label = ", ".join(DEFAULT_CAP_SIZES) + " (legacy default)"

    return countries, cap_sizes, countries_label, caps_label


def apply_universe_filters(
    df: pd.DataFrame,
    countries: Optional[List[str]],
    cap_sizes: Optional[List[str]],
) -> pd.DataFrame:
    """
    Russia guard + optional country/cap allow-lists (None = filter lifted).

    The single filter implementation shared by run_analysis and the
    universe-filter tests — never duplicate this block (mirror drift makes the
    exact-count proofs stop proving).
    """
    out = df[~df['country'].isin(['Russia'])]
    if countries:
        out = out[out['country'].isin(countries)]
    if cap_sizes and 'cap' in out.columns:
        out = out[out['cap'].isin(cap_sizes)]
    return out


def select_due_tickers(
    df: pd.DataFrame,
    statuses: Dict[str, Dict[str, Any]],
    refresh_days: int,
    now: datetime,
    outdated: Collection[str] = (),
) -> pd.DataFrame:
    """
    The rolling run's work list: rows due a refresh, longest-waiting first.

    Never-attempted tickers come first (largest companies first among them), then
    the oldest attempt. Ordering purely by age is what guarantees no ticker is
    starved, however little a single day gets through.

    `outdated` tickers were last rated under other rules, so they do not wait out
    refresh_days and go before the rest: until they are rated again the site shows two
    sets of rules at once.
    """
    never = datetime.min.replace(tzinfo=timezone.utc)

    def last_attempt(ticker: str) -> datetime:
        status = statuses.get(ticker)
        return status['last_attempt_at'] if status else never

    def is_due(ticker: str) -> bool:
        status = statuses.get(ticker)
        if not status:
            return True
        failures = status['consecutive_failures']
        wait = refresh_days
        if failures:
            wait = FAILURE_RETRY_DAYS[min(failures, len(FAILURE_RETRY_DAYS)) - 1]
        elif ticker in outdated:
            return True
        return now - status['last_attempt_at'] >= timedelta(days=wait)

    due = df[df['ticker'].map(is_due).astype(bool)]
    order = sorted(
        range(len(due)),
        key=lambda i: (
            due['ticker'].iloc[i] in statuses and due['ticker'].iloc[i] not in outdated,
            last_attempt(due['ticker'].iloc[i]),
            CAP_ORDER.get(due['cap'].iloc[i], len(CAP_ORDER)),
        ),
    )
    return due.iloc[order]


def yahoo_is_reachable() -> bool:
    """
    Probe a company that certainly exists on every endpoint the engine needs (Yahoo
    can block one and not the others). Tells a real block apart from a run
    of delisted tickers, which the rolling order naturally groups together.
    """
    # The probe must hit the network, not a response cached before the block, and must not
    # answer for the last stock's failures.
    forget()
    rate_limiter.clear_cache()
    end = datetime.now()
    try:
        prices = rate_limiter.download_stock_data(
            'AAPL',
            start=(end - timedelta(days=10)).strftime('%Y-%m-%d'),
            end=end.strftime('%Y-%m-%d'),
        )
        statements = rate_limiter.get_financial_statements('AAPL')
        quote = rate_limiter.get_fast_info('AAPL')
        require_all_sources()  # yfinance hides a lost share count
        return (not prices.empty and not statements['financials'].empty
                and quote['currency'] == 'USD')
    except Exception as e:
        print(f"  [probe] Yahoo check failed: {e}")
        return False


def _no_result_reason(row) -> Tuple[str, bool]:
    """
    Why the engine returned nothing, and whether that is the ticker's own fault.

    The engine returns None for missing data and for currency problems alike. A
    missing exchange rate is an outage that hits every stock in that currency, so
    it must not count against any one of them.
    """
    for column in ('financial_currency', 'currency'):
        code = row.get(column)
        if not isinstance(code, str):
            continue
        code = normalize_currency_code(code)
        if code not in SUPPORTED_CURRENCIES:
            return f'unsupported currency {code}', True
        if get_exchange_rate_to_usd(code) is None:
            return f'no exchange rate for {code}', False
    return 'no data', True


def print_banner():
    """Print MOSEE banner."""
    print("""
    ╔══════════════════════════════════════════════════════════════════╗
    ║   ███╗   ███╗ ██████╗ ███████╗███████╗███████╗                   ║
    ║   ████╗ ████║██╔═══██╗██╔════╝██╔════╝██╔════╝                   ║
    ║   ██╔████╔██║██║   ██║███████╗█████╗  █████╗                     ║
    ║   ██║╚██╔╝██║██║   ██║╚════██║██╔══╝  ██╔══╝                     ║
    ║   ██║ ╚═╝ ██║╚██████╔╝███████║███████╗███████╗                   ║
    ║   ╚═╝     ╚═╝ ╚═════╝ ╚══════╝╚══════╝╚══════╝                   ║
    ║                                                                  ║
    ║   Weekly Analysis Runner - Supabase Integration                  ║
    ╚══════════════════════════════════════════════════════════════════╝
    """)


def load_ticker_data() -> pd.DataFrame:
    """Load ticker data from CSV."""
    csv_path = Path(__file__).parent.parent / "data" / "ticker_data_enhanced.csv"
    
    if not csv_path.exists():
        raise FileNotFoundError(f"Ticker data file not found: {csv_path}")

    return pd.read_csv(csv_path)


def compute_universe_snapshot() -> Optional[Dict[str, Any]]:
    """
    Point-in-time integrity for the ticker universe (D7): sha256 of the CSV bytes
    + its total row count. Stored under mosee_analysis_runs.scope.universe so each
    outcome cohort is traceable to the exact universe file that produced it.
    Returns None (and never raises) if the file can't be read — a missing snapshot
    must not break the run.
    """
    try:
        csv_path = Path(__file__).parent.parent / "data" / "ticker_data_enhanced.csv"
        csv_bytes = csv_path.read_bytes()
        sha = hashlib.sha256(csv_bytes).hexdigest()
        rows_total = int(len(pd.read_csv(csv_path)))
        return {
            "file": "data/ticker_data_enhanced.csv",
            "sha256": sha,
            "rows_total": rows_total,
        }
    except Exception as e:
        print(f"  [warn] could not compute universe snapshot: {e}")
        return None


def _enroll_outcome(db_client, run_id: str, ticker: str, result: Dict[str, Any],
                    eur_to_usd_rate: Optional[float]) -> None:
    """
    Enroll this analysis into the prospective validation ledger.

    MUST be called BEFORE result.pop('raw_data'): entry_price (USD) and
    trading_to_usd_rate live only in result['raw_data']['market_data'], and the
    native close is recovered as usd / trading_to_usd_rate. The composed native→
    EUR cross is trading_to_usd_rate / eur_to_usd_rate (D3) — if either leg is
    missing the row enrolls with NULL FX, never a fabricated 1.0.

    The client applies the D1 change-detection + idempotence rules; this function
    only assembles inputs. Never raises into the analysis loop.
    """
    raw = result.get('raw_data') or {}
    market = raw.get('market_data') or {}
    intel = result.get('intelligence_report', {}) or {}
    verdict = intel.get('verdict')
    # INSUFFICIENT DATA (and empty verdicts) never enroll — also enforced client-side.
    if not verdict or verdict == 'INSUFFICIENT DATA':
        return

    entry_price_usd = market.get('current_price')          # USD-converted close
    stock_currency = market.get('stock_currency')
    trading_to_usd_rate = market.get('trading_to_usd_rate')

    # Native close = USD close / trading_to_usd_rate (guard the denominator).
    entry_price_native = None
    if entry_price_usd is not None and trading_to_usd_rate:
        try:
            if trading_to_usd_rate > 0:
                entry_price_native = entry_price_usd / trading_to_usd_rate
        except (TypeError, ZeroDivisionError):
            entry_price_native = None

    # Composed native→EUR = (native→USD) / (EUR→USD). Either leg missing → NULL.
    fx_native_to_eur = None
    if trading_to_usd_rate and eur_to_usd_rate:
        try:
            if trading_to_usd_rate > 0 and eur_to_usd_rate > 0:
                fx_native_to_eur = trading_to_usd_rate / eur_to_usd_rate
        except (TypeError, ZeroDivisionError):
            fx_native_to_eur = None

    # Covariate snapshot — mirror save_analysis_result's nested/flat handling.
    if "quality" in intel and isinstance(intel["quality"], dict):
        quality_grade = intel.get("quality", {}).get("grade")
        quality_score = intel.get("quality", {}).get("score")
    else:
        quality_grade = intel.get("quality_grade")
        quality_score = intel.get("quality_score")

    mos = intel.get("margin_of_safety")
    if isinstance(mos, dict):
        margin_of_safety = mos.get("ratio")
    else:
        margin_of_safety = mos

    confidence_score = (result.get("confidence") or {}).get("score")

    all_metrics = result.get("all_metrics") or {}
    sector = result.get("industry")

    common = dict(
        ticker=ticker,
        run_id=run_id,
        entry_price_native=entry_price_native,
        entry_currency=stock_currency,
        fx_native_to_eur=fx_native_to_eur,
        entry_price_usd=entry_price_usd,
        quality_grade=quality_grade,
        quality_score=quality_score,
        margin_of_safety=margin_of_safety,
        confidence_score=confidence_score,
        sector=sector,
    )

    db_client.enroll_verdict_outcome(verdict=verdict, signal_type="VERDICT", **common)

    # Enrol the QUALITY CAPITULATION band as its own signal.
    #
    # Enrolment fires on a change in the signal being tracked. A capitulation
    # candidate's defining feature is that its price collapses while its verdict
    # sits still — so tracking only verdict changes would generate exactly zero
    # observations for the population this screen exists to find, and the screen
    # could never be validated no matter how long it ran.
    qc_band = all_metrics.get("qc_band")
    if qc_band:
        norm = (all_metrics.get("quality_capitulation") or {}).get("normalisation") or {}
        db_client.enroll_verdict_outcome(
            verdict=verdict,
            signal_type="QC_BAND",
            signal_value=qc_band,
            qc_low=all_metrics.get("qc_low"),
            qc_band=qc_band,
            # Stored so the normalisation itself can be back-checked against
            # realised earnings in ~3 years — a much faster and more decisive
            # evidence loop than waiting 5 years for a price barrier.
            norm_ebit_at_entry=norm.get("normalized_ebit"),
            norm_dispersion_at_entry=norm.get("dispersion"),
            norm_years_at_entry=norm.get("years_used"),
            **common,
        )


def run_analysis(
    ticker_df: pd.DataFrame,
    countries: Optional[List[str]] = DEFAULT_COUNTRIES,
    cap_sizes: Optional[List[str]] = DEFAULT_CAP_SIZES,
    max_stocks: Optional[int] = None,
    skip_stocks: int = 0,
    debug: bool = False,
    db_client=None,
    run_id: Optional[str] = None,
    refresh_days: Optional[int] = None,
    time_budget_minutes: Optional[float] = None,
    db_limit_mb: Optional[float] = None,
) -> Tuple[List[Dict[str, Any]], int, Dict[str, Any]]:
    """
    Run MOSEE analysis on filtered stocks.

    Args:
        ticker_df: DataFrame with ticker data
        countries: Country allow-list, or None to LIFT the filter (full market).
            Defaults to the legacy 7-country production set.
        cap_sizes: Cap-size allow-list, or None to LIFT the filter.
            Defaults to the legacy mega+large production set.
        max_stocks: Maximum number of stocks to analyze
        skip_stocks: Number of stocks to skip (for batch processing, e.g., skip=100 to start at 101)
        debug: If True, analyze fewer stocks for testing
        refresh_days: Rolling mode when set (needs db_client): only stocks due a
            refresh, longest-waiting first. See select_due_tickers.
        time_budget_minutes: Stop cleanly, not as a failure, after this long
        db_limit_mb: Stop as the database nears this size

    Returns:
        (results, saved_count, run_stats) where run_stats is a dict with
        'attempted', 'failed_count', 'failure_reasons' (reason -> count),
        'known_bad' (failures among tickers that had already failed last time),
        'remaining' (selected but not reached) and 'abort_reason' (None unless the
        run had to be cut short by a fault).
    """
    run_started = time.monotonic()
    # Apply filters. None means "filter lifted" (full market) — legacy defaults
    # live in the signature (DEFAULT_COUNTRIES/DEFAULT_CAP_SIZES), and main()
    # resolves env/full-market semantics via resolve_filters().
    filtered_df = ticker_df.copy()

    filtered_df = apply_universe_filters(filtered_df, countries, cap_sizes)

    # Analyzable-universe size AFTER country/cap filters but BEFORE debug/skip/
    # limit windowing — this is the D7 "which universe produced this cohort"
    # figure, independent of how a run is batched.
    rows_after_filter = int(len(filtered_df))

    statuses: Dict[str, Dict[str, Any]] = {}
    if refresh_days is not None:
        statuses = db_client.get_ticker_statuses()
        filtered_df = select_due_tickers(
            filtered_df, statuses, refresh_days, datetime.now(timezone.utc),
            outdated=db_client.get_outdated_tickers(METHODOLOGY_VERSION))
        print(f"  {len(filtered_df)} of {rows_after_filter} stocks are due a refresh")

    # Limit for debug mode
    if debug:
        filtered_df = filtered_df.head(5)
        print(f"  [DEBUG MODE] Limiting to {len(filtered_df)} stocks")
    else:
        # Apply skip and limit for batch processing
        if skip_stocks > 0:
            filtered_df = filtered_df.iloc[skip_stocks:]
            print(f"  Skipping first {skip_stocks} stocks")
        if max_stocks:
            filtered_df = filtered_df.head(max_stocks)
    
    print(f"  Analyzing {len(filtered_df)} stocks...")

    # Date range
    # Price-history window: ONE shared lookback (MOSEE/constants.py), never a
    # literal. All four entry scripts must agree — a differently-windowed
    # on-demand run would upsert over the weekly row with a different drawdown.
    end_date = datetime.now().strftime("%Y-%m-%d")
    start_date = price_history_start_date(end_date)

    results = []
    saved_count = 0
    attempted = 0
    failed_count = 0
    consecutive_failures = 0
    # Reason tally for the end-of-run ledger. Note: the shared engine returns
    # None for both genuinely absent data AND FX/unsupported-currency skips (it
    # never raises for those), so both fold into 'no data' here — they cannot be
    # distinguished at this layer without changing the single-engine return
    # contract. Exceptions are tallied by their class name.
    failure_reasons: Counter = Counter()
    known_bad = 0
    consecutive_save_failures = 0
    abort_reason: Optional[str] = None
    # Failures not yet written to the ledger. If they turn out to be a Yahoo block
    # they say nothing about the tickers, so they are dropped, not recorded.
    unconfirmed_failures: List[Tuple[str, str]] = []
    total = len(filtered_df)

    def confirm_failures():
        if db_client:
            for failed_ticker, reason in unconfirmed_failures:
                db_client.record_ticker_attempt(failed_ticker, reason)
        unconfirmed_failures.clear()

    # EUR→USD once per run (cached in market_data's per-process FX cache). Used to
    # compose each enrollment's native→EUR cross rate. None → outcomes enroll with
    # NULL FX (never a fabricated 1.0); the marker backfills it later (D3).
    eur_to_usd_rate = get_exchange_rate_to_usd('EUR')
    if eur_to_usd_rate is None:
        print("  [warn] EUR→USD rate unavailable this run — outcomes will enroll "
              "with NULL FX (backfilled later by the marker).")

    # Seed total_stocks so the UI can show a denominator immediately.
    if run_id and db_client and total:
        db_client.update_run_progress(run_id, current_index=0, total_stocks=total, current_ticker=None)

    for idx, (_, row) in enumerate(filtered_df.iterrows()):
        ticker = row['ticker']

        if time_budget_minutes and time.monotonic() - run_started >= time_budget_minutes * 60:
            print(f"  Time budget of {time_budget_minutes:g} min reached; "
                  f"{total - attempted} stocks carry over to the next run.")
            break
        if db_limit_mb and db_client and idx % DB_SIZE_CHECK_EVERY == 0:
            try:
                size_mb = db_client.get_database_size_mb()
            except Exception as e:
                # A dropped connection; the next query reconnects.
                print(f"  [warn] could not check database size: {e}")
                size_mb = 0
            if size_mb >= db_limit_mb * DB_STOP_FRACTION:
                abort_reason = (f"Database nearly full: {size_mb:.0f} MB of {db_limit_mb:.0f} MB. "
                                f"Add Supabase disk space and raise MOSEE_DB_LIMIT_MB.")
                break

        attempted += 1
        failure: Optional[str] = None
        tickers_fault = True

        ticker_info = {
            # A blank cell reads as NaN, which would be saved as the company's name.
            'name': row['name'] if pd.notna(row.get('name')) else None,
            'country': row.get('country'),
            'industry': row.get('industry'),
            'cap': row.get('cap'),
            'currency': row.get('currency'),
        }

        print(f"  [{idx + 1}/{total}] Analyzing {ticker}...", end=" ")

        if run_id and db_client:
            db_client.update_run_progress(
                run_id,
                current_index=idx + 1,
                total_stocks=total,
                current_ticker=ticker,
            )

        try:
            result = run_single_analysis(ticker, start_date, end_date, ticker_info, db_client=db_client)

            if result:
                verdict = result.get('intelligence_report', {}).get('verdict', 'N/A')

                # Persist immediately so a crash mid-run (these runs span hours)
                # doesn't lose everything. The (ticker, analysis_date) upsert is
                # idempotent. raw_data is large — save it, then drop it from the
                # retained dict so the in-memory list can't OOM a long run.
                if db_client and run_id:
                    if db_client.save_analysis_result(run_id, result):
                        saved_count += 1
                        consecutive_save_failures = 0
                    else:
                        failure = SAVE_FAILED
                        consecutive_save_failures += 1
                    # Enroll into the prospective validation ledger BEFORE raw_data
                    # is popped — entry price + trading FX live only in market_data.
                    # Enrollment failures never break the analysis loop.
                    try:
                        _enroll_outcome(db_client, run_id, ticker, result, eur_to_usd_rate)
                    except Exception as enroll_err:
                        print(f"    [warn] outcome enrollment failed for {ticker}: {enroll_err}")
                    raw = result.pop('raw_data', None)
                    if raw:
                        db_client.save_raw_data(ticker, raw)

                if failure is None:
                    results.append(result)
                    print(f"✓ {verdict}")
                else:
                    print(f"✗ {failure}")
            else:
                print("✗ No data")
                failure, tickers_fault = _no_result_reason(row)
        except SplitPending:
            # Not a failure: Yahoo answered, and the stock did nothing wrong. It gets no
            # strike, so it is still due tomorrow.
            failure_reasons['share split pending'] += 1
            consecutive_failures = 0
            confirm_failures()
            continue
        except SourceUnavailable:
            # The engine has printed which one. The connection's fault, not the stock's:
            # no strike, still due next run, but it counts towards the circuit breaker.
            print("")
            failure, tickers_fault = 'data source not reached', False
        except Exception as e:
            print(f"✗ Error: {e}")
            failure = type(e).__name__

        if failure is None:
            consecutive_failures = 0
            confirm_failures()
            if db_client:
                db_client.record_ticker_attempt(ticker)
            continue

        failed_count += 1
        failure_reasons[failure] += 1
        if statuses.get(ticker, {}).get('consecutive_failures'):
            known_bad += 1

        if failure == SAVE_FAILED:
            # Recorded so that a stock whose row can never be saved moves off the front
            # of the queue instead of aborting every future run. If the database
            # itself is down this write fails too and the stock stays due.
            db_client.record_ticker_attempt(ticker, failure)
            if consecutive_save_failures >= MAX_CONSECUTIVE_SAVE_FAILURES:
                abort_reason = (f"Database rejected {consecutive_save_failures} saves in a row "
                                f"(full or unreachable).")
                break
            continue

        consecutive_failures += 1
        if tickers_fault:
            unconfirmed_failures.append((ticker, failure))

        # Circuit breaker: a long unbroken run of failures usually means the
        # network path is dead (IP block / silent rate limit). Confirm with a probe,
        # then abort loudly rather than burning every remaining ticker as "no
        # data". Per-ticker upserts above have already checkpointed completed work.
        if consecutive_failures >= MAX_CONSECUTIVE_FAILURES:
            if yahoo_is_reachable():
                print(f"  {consecutive_failures} failures in a row, but Yahoo is answering: "
                      f"these symbols are dead. Carrying on.")
                consecutive_failures = 0
                confirm_failures()
                continue
            abort_reason = (f"Circuit breaker tripped: {consecutive_failures} consecutive "
                            f"no-data tickers and Yahoo is not answering (IP block / rate limiting).")
            break

    # The tail of a finished run: too short to trip the breaker, so take it at face
    # value. After an abort it is evidence about the fault, not about the tickers.
    if abort_reason is None:
        confirm_failures()
    else:
        print("")
        print(f"  ✗✗✗ RUN ABORTED: {abort_reason}")

    run_stats = {
        'attempted': attempted,
        'failed_count': failed_count,
        'failure_reasons': dict(failure_reasons),
        'known_bad': known_bad,
        'remaining': total - attempted,
        'abort_reason': abort_reason,
        'rows_after_filter': rows_after_filter,
    }
    return results, saved_count, run_stats


def clear_all_data(client: MOSEEDatabaseClient):
    """Clear all existing analysis data from the database."""
    conn = client._get_conn()
    cur = conn.cursor()
    try:
        cur.execute("DELETE FROM mosee_stock_analyses")
        cur.execute("DELETE FROM mosee_analysis_runs")
        conn.commit()
        print("  ✓ Cleared all existing data")
    except Exception as e:
        print(f"  ✗ Error clearing data: {e}")
        conn.rollback()
    finally:
        cur.close()


def main():
    """Main entry point for the weekly analysis."""
    print_banner()

    # Check for required environment variable
    postgres_url = os.environ.get("POSTGRES_URL") or os.environ.get("DATABASE_URL")
    if not postgres_url:
        print("ERROR: POSTGRES_URL environment variable is required.")
        print("Set it to your Vercel Postgres connection URL.")
        print("")
        print("Example:")
        print('  export POSTGRES_URL="postgres://user:pass@host:5432/db"')
        print('  python scripts/run_weekly_analysis.py')
        sys.exit(1)

    # Check for debug mode and clear flag
    debug_mode = os.environ.get("MOSEE_DEBUG", "0") == "1"
    clear_data = "--clear" in sys.argv

    # Full-market deep-dive: MOSEE_FULL=1 disables the per-batch cap.
    full_market = os.environ.get("MOSEE_FULL", "0") == "1"

    # Universe filters (PLAN-universe-coverage Phase 1): explicit env wins,
    # else MOSEE_FULL=1 implies all/all, else legacy 7-country mega+large.
    # Production workflow paths pin MOSEE_COUNTRIES/MOSEE_CAPS explicitly until
    # the Stage D rollout flips the defaults.
    countries, cap_sizes, countries_label, caps_label = resolve_filters(
        full_market,
        os.environ.get("MOSEE_COUNTRIES"),
        os.environ.get("MOSEE_CAPS"),
    )

    # Batch processing: MOSEE_SKIP=100 MOSEE_LIMIT=100 runs stocks 101-200
    skip_stocks = int(os.environ.get("MOSEE_SKIP", "0"))
    max_stocks: Optional[int] = None if full_market else int(os.environ.get("MOSEE_LIMIT", "100"))

    # Rolling mode: no batch cap, bounded by the time budget instead.
    rolling = os.environ.get("MOSEE_ROLLING", "0") == "1"
    refresh_days = int(os.environ.get("MOSEE_REFRESH_DAYS") or 28) if rolling else None
    time_budget = float(os.environ.get("MOSEE_TIME_BUDGET_MINUTES") or 300) if rolling else None
    if rolling:
        max_stocks = None
    db_limit_mb = float(os.environ.get("MOSEE_DB_LIMIT_MB") or 0) or None

    # Run-id + trigger metadata supplied by the API route (or the cron job).
    preassigned_run_id = os.environ.get("MOSEE_RUN_ID") or None
    run_kind = os.environ.get("MOSEE_RUN_KIND", "scheduled")  # 'manual' | 'scheduled'
    triggered_by = os.environ.get("MOSEE_TRIGGERED_BY") or None

    print(f"Starting MOSEE Analysis - {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"  Debug mode: {'ON' if debug_mode else 'OFF'}")
    print(f"  Full market: {'ON' if full_market else 'OFF'}")
    print(f"  Countries: {countries_label}")
    print(f"  Cap sizes: {caps_label}")
    print(f"  Clear data: {'YES' if clear_data else 'NO'}")
    if rolling:
        print(f"  Rolling: refresh every {refresh_days} days, {time_budget:g} min budget")
    elif full_market:
        print(f"  Skip: {skip_stocks}, Limit: ALL (full-market deep-dive)")
    else:
        print(f"  Skip: {skip_stocks}, Limit: {max_stocks} (stocks {skip_stocks + 1}-{skip_stocks + max_stocks})")
    if preassigned_run_id:
        print(f"  Claiming pre-assigned run: {preassigned_run_id} ({run_kind})")
    print("")

    # Initialize database tables
    print("Initializing database...")
    try:
        init_database()
        print("  ✓ Database initialized")
    except Exception as e:
        print(f"  ✗ Failed to initialize database: {e}")
        sys.exit(1)
    
    # Create database client
    print("Connecting to database...")
    try:
        client = MOSEEDatabaseClient()
        print("  ✓ Connected to database")
    except Exception as e:
        print(f"  ✗ Failed to connect: {e}")
        sys.exit(1)

    # Clear existing data if requested
    if clear_data:
        print("")
        print("Clearing existing data...")
        clear_all_data(client)

    # Universe snapshot (D7): sha256 + row count of the ticker file, recorded in
    # scope so every enrolled outcome cohort is traceable to its exact universe.
    universe_snapshot = compute_universe_snapshot()

    # Start analysis run (claim a pre-assigned id if the API handed us one).
    print("")
    print("Starting analysis run...")
    run_scope: Dict[str, Any] = {
        "full_market": full_market,
        "debug": debug_mode,
        "skip": skip_stocks,
        "limit": max_stocks,
        "rolling": rolling,
        # Effective universe filters this run resolved to (Phase 1 semantics).
        "countries": countries_label,
        "cap_sizes": caps_label,
        # Methodology-version stamp (task 1.8) — additively merged into scope.
        "methodology": METHODOLOGY_VERSION,
    }
    if universe_snapshot:
        run_scope["universe"] = universe_snapshot
    run_id = client.start_analysis_run(
        run_id=preassigned_run_id,
        kind=run_kind,
        triggered_by=triggered_by,
        scope=run_scope,
    )
    print(f"  ✓ Run id: {run_id}")

    try:
        # Load ticker data
        print("")
        print("Loading ticker data...")
        ticker_df = load_ticker_data()
        print(f"  ✓ Loaded {len(ticker_df)} tickers")

        # Reset the per-run fetch counter so the summary reflects THIS run only.
        rate_limiter.reset_fetch_stats()

        # Run analysis. Each ticker is now persisted incrementally inside the
        # loop (analysis + raw data) so a crash during these multi-hour runs
        # doesn't lose completed work. saved_count is the count of successful
        # incremental saves; raw_data has already been written and dropped.
        print("")
        print("Running analysis...")
        results, saved_count, run_stats = run_analysis(
            ticker_df,
            countries=countries,
            cap_sizes=cap_sizes,
            debug=debug_mode,
            max_stocks=max_stocks if not debug_mode else None,
            skip_stocks=skip_stocks if not debug_mode else 0,
            db_client=client,
            run_id=run_id,
            refresh_days=refresh_days,
            time_budget_minutes=time_budget,
            db_limit_mb=db_limit_mb,
        )

        # Fold the post-filter universe count into scope.universe (D7). The `||`
        # merge replaces the whole universe object with the complete one.
        if universe_snapshot and run_stats.get('rows_after_filter') is not None:
            universe_full = dict(universe_snapshot)
            universe_full["rows_after_filter"] = int(run_stats['rows_after_filter'])
            client.update_run_scope(run_id, {"universe": universe_full})

        # ===== End-of-run summary (failure ledger + fetch counter) =====
        attempted = run_stats['attempted']
        failed_count = run_stats['failed_count']
        failure_reasons = run_stats['failure_reasons']
        abort_reason = run_stats['abort_reason']
        # Tickers that already failed last time are expected to fail again; a day
        # that happens to retry a batch of delisted symbols is not a broken run.
        fresh_attempts = attempted - run_stats['known_bad']
        failure_rate = (
            (failed_count - run_stats['known_bad']) / fresh_attempts if fresh_attempts else 0.0)
        fetch_stats = rate_limiter.get_fetch_stats()
        top_reasons = sorted(failure_reasons.items(), key=lambda kv: kv[1], reverse=True)[:5]

        print("")
        print("=" * 64)
        print("RUN SUMMARY")
        print("=" * 64)
        print(f"  Tickers attempted:           {attempted}")
        print(f"  Saved (incremental):         {saved_count}")
        print(f"  Failed:                      {failed_count} "
              f"({run_stats['known_bad']} already known dead; {failure_rate:.0%} of the rest)")
        print(f"  Left for the next run:       {run_stats['remaining']}")
        if top_reasons:
            print("  Top failure reasons:")
            for reason, count in top_reasons:
                print(f"    - {reason}: {count}")
        print(f"  yfinance requests made:      {fetch_stats.get('requests', 0)}")
        print(f"  Served from in-memory cache: {fetch_stats.get('cache_hits', 0)}")
        print("=" * 64)

        # A fault cut the run short => fail it loudly and exit non-zero.
        if abort_reason:
            msg = (f"{abort_reason} Saved {saved_count}, "
                   f"failed {failed_count} of {attempted} attempted.")
            client.complete_analysis_run(run_id, saved_count, msg)
            print("")
            print(f"✗ Analysis run ABORTED: {msg}")
            sys.exit(1)

        # High failure rate => fail the run even without a consecutive streak.
        # Under one breaker's worth of tickers the rate is noise, except in a batch
        # run, where a short list is the whole job.
        enough = fresh_attempts >= (MAX_CONSECUTIVE_FAILURES if rolling else 1)
        if enough and failure_rate > MAX_FAILURE_RATE:
            reasons_str = ", ".join(f"{r}={c}" for r, c in top_reasons)
            msg = (f"Failure rate {failure_rate:.0%} exceeds {MAX_FAILURE_RATE:.0%} "
                   f"({failed_count}/{attempted}). Top reasons: {reasons_str}")
            client.complete_analysis_run(run_id, saved_count, msg)
            print("")
            print(f"✗ Analysis run marked FAILED: {msg}")
            sys.exit(1)

        print("")
        print(f"Analysis complete: {len(results)} stocks analyzed successfully")
        print(f"  ✓ Saved {saved_count} results to Supabase (incremental)")

        # Complete the run
        client.complete_analysis_run(run_id, saved_count)
        print("")
        print(f"✓ Analysis run completed successfully!")
        print(f"  Run ID: {run_id}")
        print(f"  Stocks analyzed: {saved_count}")
        print(f"  Date: {datetime.now().strftime('%Y-%m-%d %H:%M')}")

    except Exception as e:
        # Mark run as failed
        client.complete_analysis_run(run_id, 0, str(e))
        print(f"")
        print(f"✗ Analysis run failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
