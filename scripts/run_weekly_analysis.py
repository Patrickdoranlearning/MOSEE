#!/usr/bin/env python3
"""
MOSEE Weekly Analysis Runner

This script runs the full MOSEE stock analysis and pushes results to Supabase.
Designed to be run weekly via GitHub Actions or manually.

Usage:
    python scripts/run_weekly_analysis.py
    
Environment Variables Required:
    POSTGRES_URL - PostgreSQL connection URL (Vercel Postgres)
    
Optional:
    MOSEE_DEBUG - Set to "1" to analyze fewer stocks for testing
"""

import os
import sys
import hashlib
from collections import Counter
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, Optional, List, Tuple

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
from MOSEE.data_retrieval import rate_limiter
from MOSEE.data_retrieval.market_data import get_exchange_rate_to_usd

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

# Methodology-version stamp (PLAN-bagger-methodology, task 1.8). Merged into
# mosee_analysis_runs.scope at run start so PLAN-verdict-outcomes' enrollment can
# segment cohorts pre/post overhaul (the Phase-2 verdict-flip burst and the
# quality_score semantic change must not pollute LdP's outcome statistics). Each
# later phase bumps this constant: bagger-p1 -> bagger-p2 -> ... -> bagger-p4.
METHODOLOGY_VERSION = "bagger-p1"

# Legacy production defaults — the 7-country × mega/large universe (1,035 tickers)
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
    1,035/7,049 proofs stop proving).
    """
    out = df[~df['country'].isin(['Russia'])]
    if countries:
        out = out[out['country'].isin(countries)]
    if cap_sizes and 'cap' in out.columns:
        out = out[out['cap'].isin(cap_sizes)]
    return out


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

    db_client.enroll_verdict_outcome(
        ticker=ticker,
        run_id=run_id,
        verdict=verdict,
        entry_price_native=entry_price_native,
        entry_currency=stock_currency,
        fx_native_to_eur=fx_native_to_eur,
        entry_price_usd=entry_price_usd,
        quality_grade=quality_grade,
        quality_score=quality_score,
        margin_of_safety=margin_of_safety,
        confidence_score=confidence_score,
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

    Returns:
        (results, saved_count, run_stats) where run_stats is a dict with
        'attempted', 'failed_count', 'failure_reasons' (reason -> count) and
        'circuit_broken' (bool).
    """
    # Apply filters. None means "filter lifted" (full market) — legacy defaults
    # live in the signature (DEFAULT_COUNTRIES/DEFAULT_CAP_SIZES), and main()
    # resolves env/full-market semantics via resolve_filters().
    filtered_df = ticker_df.copy()

    filtered_df = apply_universe_filters(filtered_df, countries, cap_sizes)

    # Analyzable-universe size AFTER country/cap filters but BEFORE debug/skip/
    # limit windowing — this is the D7 "which universe produced this cohort"
    # figure, independent of how a run is batched.
    rows_after_filter = int(len(filtered_df))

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
    start_date = "2020-01-01"
    end_date = datetime.now().strftime("%Y-%m-%d")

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
    circuit_broken = False
    total = len(filtered_df)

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
        attempted += 1

        ticker_info = {
            'name': row.get('name'),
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

                results.append(result)
                print(f"✓ {verdict}")
                consecutive_failures = 0
            else:
                print("✗ No data")
                failed_count += 1
                consecutive_failures += 1
                failure_reasons['no data'] += 1
        except Exception as e:
            print(f"✗ Error: {e}")
            failed_count += 1
            consecutive_failures += 1
            failure_reasons[type(e).__name__] += 1

        # Circuit breaker: a long unbroken run of failures means the network
        # path is dead (IP block / silent rate limit). Abort loudly rather than
        # burning every remaining ticker as "no data". Per-ticker upserts above
        # have already checkpointed all completed work.
        if consecutive_failures >= MAX_CONSECUTIVE_FAILURES:
            circuit_broken = True
            print("")
            print(f"  ✗✗✗ CIRCUIT BREAKER TRIPPED: {consecutive_failures} consecutive "
                  f"tickers returned no data.")
            print(f"      This signals an IP block or silent rate limiting. "
                  f"Aborting the run.")
            break

    run_stats = {
        'attempted': attempted,
        'failed_count': failed_count,
        'failure_reasons': dict(failure_reasons),
        'circuit_broken': circuit_broken,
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

    # Run-id + trigger metadata supplied by the API route (or the cron job).
    preassigned_run_id = os.environ.get("MOSEE_RUN_ID") or None
    run_kind = os.environ.get("MOSEE_RUN_KIND", "scheduled")  # 'manual' | 'scheduled'
    triggered_by = os.environ.get("MOSEE_TRIGGERED_BY") or None

    print(f"Starting MOSEE Weekly Analysis - {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"  Debug mode: {'ON' if debug_mode else 'OFF'}")
    print(f"  Full market: {'ON' if full_market else 'OFF'}")
    print(f"  Countries: {countries_label}")
    print(f"  Cap sizes: {caps_label}")
    print(f"  Clear data: {'YES' if clear_data else 'NO'}")
    if full_market:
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
        circuit_broken = run_stats['circuit_broken']
        failure_rate = (failed_count / attempted) if attempted else 0.0
        fetch_stats = rate_limiter.get_fetch_stats()
        top_reasons = sorted(failure_reasons.items(), key=lambda kv: kv[1], reverse=True)[:5]

        print("")
        print("=" * 64)
        print("RUN SUMMARY")
        print("=" * 64)
        print(f"  Tickers attempted:           {attempted}")
        print(f"  Saved (incremental):         {saved_count}")
        print(f"  Failed:                      {failed_count} ({failure_rate:.0%})")
        if top_reasons:
            print("  Top failure reasons:")
            for reason, count in top_reasons:
                print(f"    - {reason}: {count}")
        print(f"  yfinance requests made:      {fetch_stats.get('requests', 0)}")
        print(f"  Served from in-memory cache: {fetch_stats.get('cache_hits', 0)}")
        if circuit_broken:
            print(f"  Circuit breaker:             TRIPPED (>= {MAX_CONSECUTIVE_FAILURES} consecutive no-data)")
        print("=" * 64)

        # Circuit breaker trip => fail the run loudly and exit non-zero.
        if circuit_broken:
            msg = (f"Circuit breaker tripped: {MAX_CONSECUTIVE_FAILURES}+ consecutive "
                   f"no-data tickers (likely IP block / rate limiting). "
                   f"Saved {saved_count}, failed {failed_count} of {attempted} attempted.")
            client.complete_analysis_run(run_id, saved_count, msg)
            print("")
            print(f"✗ Analysis run ABORTED: {msg}")
            sys.exit(1)

        # High failure rate => fail the run even without a consecutive streak.
        if attempted > 0 and failure_rate > MAX_FAILURE_RATE:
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
