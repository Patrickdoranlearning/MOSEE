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

from MOSEE.constants import METHODOLOGY_VERSION, TICKER_PATTERN, price_history_start_date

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
    """Run one ticker, always closing its run record and database connection."""
    from MOSEE.db_client import MOSEEDatabaseClient

    # Construct the DB client up front and pass it into the engine so the
    # warehouse-first read fires for on-demand runs too — otherwise a re-analyse
    # skips the warehouse and re-fetches all of a ticker's stored history.
    # A DB failure here is non-fatal: the engine still runs with db=None, and the
    # save block tries the connection once more.
    # Tagged on_demand so it is excluded from the deep-dive cooldown/active checks
    # (getLatestRun/getActiveRun in db.ts); otherwise a routine web re-analyse
    # re-arms the cooldown and the full-market refresh can be skipped.
    scope = {'on_demand': True, 'methodology': METHODOLOGY_VERSION}
    db = MOSEEDatabaseClient()
    run_id = None
    try:
        try:
            run_id = db.claim_on_demand_run(ticker, scope)
        except Exception as e:
            log(f"Warning: could not connect to database (analysis will run without warehouse): {e}")
            db.close()
            db = None
        if db is not None and run_id is None:
            return {"status": "error", "ticker": ticker, "busy": True,
                    "error": "This stock, or several others, is already being analysed. Try again in a minute."}

        error = "Analysis did not finish"
        try:
            result = _analyse_and_save(ticker, db, run_id, scope)
            error = result.get("error")
            return result
        finally:
            if error and run_id:
                try:
                    db._get_conn().rollback()
                    db.complete_analysis_run(run_id, 0, error_message=error)
                except Exception as e:
                    log(f"Warning: could not mark run as failed: {e}")
    finally:
        if db is not None:
            db.close()


def _analyse_and_save(ticker: str, db, run_id, scope: dict) -> dict:
    """
    Run MOSEE analysis on a single ticker and save to database.

    Returns a dict with status and result summary.
    """
    # Use the single shared analysis engine (same code path as the weekly
    # batch runner) so on-demand rows can never diverge from weekly-computed
    # rows in the table the site serves.
    from MOSEE.analysis_runner import run_single_analysis
    from MOSEE.splits import SplitPending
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

    # Run the analysis via the shared engine
    engine_has_warehouse = db is not None
    try:
        result = run_single_analysis(ticker, start_date, end_date, ticker_info, db_client=db)
    except SplitPending as e:
        return {"status": "error", "ticker": ticker, "error": str(e)}

    if result is None:
        return {
            "status": "error",
            "ticker": ticker,
            "error": f"No data found for {ticker}. The ticker may be invalid or have insufficient financial data."
        }

    # Save to database
    log("Saving to database...")
    saved = False
    opened_here = db is None  # the caller closes the connection it opened, not this one
    try:
        if opened_here:
            db = MOSEEDatabaseClient()
        if run_id is None:
            run_id = db.start_analysis_run(kind='on_demand', scope=scope)
        saved = db.save_analysis_result(run_id, result)
        if saved:
            db.complete_analysis_run(run_id, 1)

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

    except Exception as e:
        log(f"Warning: Database save failed: {e}")
    finally:
        if opened_here and db is not None:
            try:
                if run_id and not saved:
                    db._get_conn().rollback()
                    db.complete_analysis_run(run_id, 0, error_message="Could not save the analysis")
            except Exception as e:
                log(f"Warning: could not mark run as failed: {e}")
            db.close()

    # The page reads the database, so an unsaved result must not report success.
    if not saved:
        return {"status": "error", "ticker": ticker,
                "error": "The analysis ran but could not be saved. The page still shows the old figures."}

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
    if not re.fullmatch(TICKER_PATTERN, ticker):
        print(json.dumps({"status": "error", "ticker": ticker, "error": "Invalid ticker format"}))
        sys.exit(1)

    try:
        result = run_on_demand(ticker)
        # On a line of its own: the engine may have left one unfinished.
        print("\n" + json.dumps(result))
        sys.exit(0 if result["status"] == "success" else 1)
    except Exception as e:
        log(f"Unexpected error: {e}")
        import traceback
        traceback.print_exc(file=sys.stderr)
        print(json.dumps({"status": "error", "ticker": ticker, "error": str(e)}))
        sys.exit(1)


if __name__ == "__main__":
    main()
