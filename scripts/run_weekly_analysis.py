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
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, Optional, List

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


def run_analysis(
    ticker_df: pd.DataFrame,
    countries: Optional[List[str]] = None,
    cap_sizes: Optional[List[str]] = None,
    max_stocks: Optional[int] = None,
    skip_stocks: int = 0,
    debug: bool = False,
    db_client=None,
    run_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Run MOSEE analysis on filtered stocks.

    Args:
        ticker_df: DataFrame with ticker data
        countries: Filter to specific countries
        cap_sizes: Filter to specific cap sizes
        max_stocks: Maximum number of stocks to analyze
        skip_stocks: Number of stocks to skip (for batch processing, e.g., skip=100 to start at 101)
        debug: If True, analyze fewer stocks for testing

    Returns:
        List of analysis result dictionaries
    """
    # Apply filters
    filtered_df = ticker_df.copy()

    # Default filters for quality analysis
    if countries is None:
        countries = ["United States", "United Kingdom", "Canada", "Germany", "France", "Japan", "Australia"]

    if cap_sizes is None:
        cap_sizes = ["mega", "large"]

    # Exclude Russia
    filtered_df = filtered_df[~filtered_df['country'].isin(['Russia'])]

    # Apply country filter
    if countries:
        filtered_df = filtered_df[filtered_df['country'].isin(countries)]

    # Apply cap size filter
    if cap_sizes and 'cap' in filtered_df.columns:
        filtered_df = filtered_df[filtered_df['cap'].isin(cap_sizes)]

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
    total = len(filtered_df)

    # Seed total_stocks so the UI can show a denominator immediately.
    if run_id and db_client and total:
        db_client.update_run_progress(run_id, current_index=0, total_stocks=total, current_ticker=None)

    for idx, (_, row) in enumerate(filtered_df.iterrows()):
        ticker = row['ticker']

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
                    raw = result.pop('raw_data', None)
                    if raw:
                        db_client.save_raw_data(ticker, raw)

                results.append(result)
                print(f"✓ {verdict}")
            else:
                print("✗ No data")
        except Exception as e:
            print(f"✗ Error: {e}")

    return results, saved_count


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

    # Start analysis run (claim a pre-assigned id if the API handed us one).
    print("")
    print("Starting analysis run...")
    run_id = client.start_analysis_run(
        run_id=preassigned_run_id,
        kind=run_kind,
        triggered_by=triggered_by,
        scope={
            "full_market": full_market,
            "debug": debug_mode,
            "skip": skip_stocks,
            "limit": max_stocks,
        },
    )
    print(f"  ✓ Run id: {run_id}")

    try:
        # Load ticker data
        print("")
        print("Loading ticker data...")
        ticker_df = load_ticker_data()
        print(f"  ✓ Loaded {len(ticker_df)} tickers")

        # Run analysis. Each ticker is now persisted incrementally inside the
        # loop (analysis + raw data) so a crash during these multi-hour runs
        # doesn't lose completed work. saved_count is the count of successful
        # incremental saves; raw_data has already been written and dropped.
        print("")
        print("Running analysis...")
        results, saved_count = run_analysis(
            ticker_df,
            debug=debug_mode,
            max_stocks=max_stocks if not debug_mode else None,
            skip_stocks=skip_stocks if not debug_mode else 0,
            db_client=client,
            run_id=run_id,
        )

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
