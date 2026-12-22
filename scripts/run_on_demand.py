#!/usr/bin/env python3
"""
MOSEE On-Demand Analysis Script

Runs analysis on a single ticker, saves to database, and prints JSON to stdout.
Used by the web API for on-demand analysis requests.

Usage:
    python scripts/run_on_demand.py AAPL

Output (stdout):
    {"status": "success", "ticker": "AAPL", "verdict": "BUY", "company_name": "Apple Inc.", ...}
    {"status": "error", "ticker": "AAPL", "error": "No market data found"}

Exit codes:
    0 = success
    1 = error
"""

import os
import sys
import json
import re
from pathlib import Path
from datetime import datetime

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from MOSEE.constants import METHODOLOGY_VERSION, price_history_start_date

# Load environment variables from .env file if present
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


def log(msg: str):
    """Print to stderr so stdout stays clean for JSON output."""
    print(msg, file=sys.stderr)


def run_on_demand(ticker: str) -> dict:
    """
    Run MOSEE analysis on a single ticker and save to database.

    Returns a dict with status and result summary.
    """
    # Use the single shared analysis engine (same code path as the weekly
    # batch runner) so on-demand rows can never diverge from weekly-computed
    # rows in the table the site serves.
    from MOSEE.analysis_runner import run_single_analysis
    from MOSEE.financial_history import HISTORY_SOURCE
    from MOSEE.data_retrieval.market_data import get_ticker_info
    from MOSEE.db_client import MOSEEDatabaseClient

    log(f"Starting analysis for {ticker}...")

    # Price-history window: ONE shared lookback (MOSEE/constants.py), never a
    # literal. All four entry scripts must agree — a differently-windowed
    # on-demand run would upsert over the weekly row with a different drawdown.
    end_date = datetime.now().strftime("%Y-%m-%d")
    start_date = price_history_start_date(end_date)

    # Fetch company metadata (name/industry/country) for the result row. Best
    # effort — the engine tolerates an empty dict.
    ticker_info = {}
    try:
        info = get_ticker_info(ticker) or {}
        ticker_info = {
            'name': info.get('shortName') or info.get('longName') or ticker,
            'industry': info.get('industry') or info.get('sector'),
            'country': info.get('country'),
            'cap': info.get('cap'),
        }
    except Exception as e:
        log(f"Warning: could not fetch ticker info: {e}")

    # Construct the DB client up front and pass it into the engine so the
    # warehouse-first read fires for on-demand runs too — otherwise a re-analyse
    # skips the warehouse and re-fetches all of a ticker's stored history.
    # Reused for the save block below (single connection). A DB failure here is
    # non-fatal: fall back to db=None so the engine still runs (just without
    # warehouse reads/writes), matching the prior best-effort behavior.
    db = None
    try:
        db = MOSEEDatabaseClient()
    except Exception as e:
        log(f"Warning: could not connect to database (analysis will run without warehouse): {e}")

    # Run the analysis via the shared engine
    engine_has_warehouse = db is not None
    result = run_single_analysis(ticker, start_date, end_date, ticker_info, db_client=db)

    if result is None:
        return {
            "status": "error",
            "ticker": ticker,
            "error": f"No data found for {ticker}. The ticker may be invalid or have insufficient financial data."
        }

    # Save to database
    log("Saving to database...")
    try:
        if db is None:
            db = MOSEEDatabaseClient()
        # Tag this as an on-demand single-ticker run so it is excluded from the
        # deep-dive cooldown/active checks (getLatestRun/getActiveRun in db.ts).
        # Otherwise a routine web re-analyse re-arms the monthly cooldown and the
        # full-market deep dive can be perpetually skipped.
        run_id = db.start_analysis_run(kind='on_demand', scope={
            'on_demand': True, 'methodology': METHODOLOGY_VERSION})
        saved = db.save_analysis_result(run_id, result)
        db.complete_analysis_run(run_id, 1 if saved else 0)

        # Save raw data for data transparency page
        raw = result.get('raw_data')
        if raw:
            db.save_raw_data(ticker, raw)

            # The runner already stored the joined statements unless the
            # connection only became available after analysis.
            if not engine_has_warehouse:
                currency = raw['currency_info']['reporting_currency']
                for kind in ('income_statement', 'balance_sheet', 'cash_flow'):
                    if raw.get(kind):
                        db.save_financial_history(ticker, kind, raw[kind],
                                                  currency=currency, source=HISTORY_SOURCE)

        if not saved:
            log("Warning: Failed to save to database")
    except Exception as e:
        log(f"Warning: Database save failed: {e}")
        # Continue — we still have the analysis result

    # Build success response
    intel = result.get("intelligence_report", {})
    quality = intel.get("quality", {})

    return {
        "status": "success",
        "ticker": ticker,
        "company_name": result.get("company_name", ticker),
        "verdict": intel.get("verdict", "INSUFFICIENT DATA"),
        "quality_grade": quality.get("grade") if isinstance(quality, dict) else intel.get("quality_grade"),
        "current_price": result.get("Current Price"),
        "market_cap": result.get("Market Cap"),
    }


def main():
    if len(sys.argv) != 2:
        print(json.dumps({"status": "error", "ticker": "", "error": "Usage: python run_on_demand.py TICKER"}))
        sys.exit(1)

    ticker = sys.argv[1].upper().strip()

    # Validate ticker format
    if not re.match(r'^[A-Z0-9.\-]{1,10}$', ticker):
        print(json.dumps({"status": "error", "ticker": ticker, "error": "Invalid ticker format"}))
        sys.exit(1)

    try:
        result = run_on_demand(ticker)
        print(json.dumps(result))
        sys.exit(0 if result["status"] == "success" else 1)
    except Exception as e:
        log(f"Unexpected error: {e}")
        import traceback
        traceback.print_exc(file=sys.stderr)
        print(json.dumps({"status": "error", "ticker": ticker, "error": str(e)}))
        sys.exit(1)


if __name__ == "__main__":
    main()
