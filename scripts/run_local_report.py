#!/usr/bin/env python3
"""
MOSEE Local Report Generator

Run MOSEE analysis on stock(s) and generate PDF reports locally.
No database or web integration required.

Usage:
    # Single stock
    python scripts/run_local_report.py AAPL

    # Multiple stocks
    python scripts/run_local_report.py AAPL MSFT GOOGL

    # From file (one ticker per line)
    python scripts/run_local_report.py --file tickers.txt

    # Output to specific directory
    python scripts/run_local_report.py AAPL --output ./my_reports

    # Simple one-page report (faster)
    python scripts/run_local_report.py AAPL --simple

Options:
    --output, -o    Output directory for PDF reports (default: ./outputs/reports)
    --file, -f      Read tickers from file (one per line)
    --simple        Generate simple one-page report instead of comprehensive
    --no-charts     Skip charts in report (faster generation)
    --json          Also output JSON data alongside PDF
    --csv           Also output CSV summary
    --debug         Show detailed debug output
"""

import os
import sys
import argparse
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any, Optional

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from MOSEE.constants import price_history_start_date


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
    ║   Local Report Generator - PDF Export                           ║
    ╚══════════════════════════════════════════════════════════════════╝
    """)


def run_single_analysis(
    ticker: str,
    start_date: str,
    end_date: str,
    debug: bool = False
) -> Optional[Dict[str, Any]]:
    """
    Run MOSEE analysis on a single ticker for local report generation.

    Thin wrapper over the shared analysis engine (MOSEE.analysis_runner) — the
    single source of truth also used by the weekly and on-demand runners. This
    script no longer forks the per-ticker analysis logic; it only fetches
    company metadata and derives a cap-size bucket for the report profile.
    """
    from MOSEE.analysis_runner import run_single_analysis as _shared_run_single_analysis
    from MOSEE.sources import SourceUnavailable, forget, require_all_sources
    from MOSEE.splits import SplitPending
    from MOSEE.data_retrieval.market_data import get_ticker_info

    if debug:
        print(f"    Fetching company info...")

    ticker_info = {}
    forget()
    try:
        info = get_ticker_info(ticker) or {}
        ticker_info = {
            'name': info.get('shortName') or info.get('longName') or ticker,
            'industry': info.get('industry') or info.get('sector'),
            'country': info.get('country'),
            'cap': info.get('cap'),
        }
    except Exception as e:
        if debug:
            print(f"    Could not fetch company info: {e}")

    try:
        require_all_sources()  # the engine only looks at its own requests
        result = _shared_run_single_analysis(ticker, start_date, end_date, ticker_info)
    except (SplitPending, SourceUnavailable):
        return None  # the engine has printed why
    if result is None:
        return None

    # Derive a cap-size bucket from market cap for the report profile (the
    # shared engine leaves cap_size as whatever ticker_info supplied, which is
    # None for the local path).
    if not result.get('cap_size'):
        stock_cap = result.get('Market Cap') or 0
        if stock_cap >= 200e9:
            result['cap_size'] = 'mega'
        elif stock_cap >= 10e9:
            result['cap_size'] = 'large'
        elif stock_cap >= 2e9:
            result['cap_size'] = 'mid'
        elif stock_cap >= 300e6:
            result['cap_size'] = 'small'
        else:
            result['cap_size'] = 'micro'

    return result


def generate_reports(
    tickers: List[str],
    output_dir: str,
    simple: bool = False,
    include_charts: bool = True,
    include_json: bool = False,
    include_csv: bool = False,
    debug: bool = False
) -> List[str]:
    """
    Generate PDF reports for the given tickers.

    Returns list of generated file paths.
    """
    from MOSEE.profile import build_profile, rank_profiles
    from MOSEE.outputs.pdf_report import (
        generate_pdf_report,
        generate_comprehensive_pdf_report
    )
    import json
    import csv

    # Create output directory
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    # Date range for analysis
    # Price-history window: ONE shared lookback (MOSEE/constants.py), never a
    # literal. All four entry scripts must agree — a differently-windowed
    # on-demand run would upsert over the weekly row with a different drawdown.
    end_date = datetime.now().strftime("%Y-%m-%d")
    start_date = price_history_start_date(end_date)

    results = []
    profiles = []
    generated_files = []

    print(f"\nAnalyzing {len(tickers)} stock(s)...")
    print("-" * 50)

    for i, ticker in enumerate(tickers):
        ticker = ticker.upper().strip()
        print(f"\n[{i + 1}/{len(tickers)}] {ticker}")
        print(f"    Analyzing...", end=" ")

        result = run_single_analysis(ticker, start_date, end_date, debug)

        if result:
            results.append(result)

            # Build profile
            profile = build_profile(
                ticker=ticker,
                analysis_data=result,
                ticker_info={
                    'name': result.get('company_name'),
                    'industry': result.get('industry'),
                    'country': result.get('country'),
                    'cap': result.get('cap_size'),
                },
                confidence_info=result.get('confidence', {})
            )
            profiles.append(profile)

            verdict = result.get('intelligence_report', {}).get('verdict', 'N/A')
            print(f"✓ {verdict}")
        else:
            print("✗ Failed")

    if not profiles:
        print("\nNo successful analyses to report on.")
        return []

    # Rank profiles
    ranked_profiles = rank_profiles(profiles)

    print(f"\n" + "-" * 50)
    print(f"Generating PDF reports...")

    for profile in ranked_profiles:
        ticker = profile.company.ticker
        print(f"  Generating {ticker}...", end=" ")

        try:
            if simple:
                pdf_path = str(output_path / f"{ticker}.pdf")
                generate_pdf_report(profile, pdf_path)
            else:
                pdf_path = str(output_path / f"{ticker}_comprehensive.pdf")
                generate_comprehensive_pdf_report(
                    profile,
                    pdf_path,
                    include_charts=include_charts,
                    include_price_history=include_charts
                )

            generated_files.append(pdf_path)
            print(f"✓")

            # Generate JSON if requested
            if include_json:
                json_path = str(output_path / f"{ticker}.json")
                with open(json_path, 'w') as f:
                    json.dump(profile.to_dict(), f, indent=2)
                generated_files.append(json_path)

        except Exception as e:
            print(f"✗ Error: {e}")
            if debug:
                import traceback
                traceback.print_exc()

    # Generate CSV summary if requested
    if include_csv and profiles:
        csv_path = str(output_path / "summary.csv")
        try:
            with open(csv_path, 'w', newline='') as f:
                writer = csv.writer(f)
                writer.writerow([
                    'Rank', 'Ticker', 'Verdict', 'Quality Grade', 'Quality Score',
                    'MoS Ratio', 'Buy Below', 'Current Price', 'Confidence'
                ])
                for profile in ranked_profiles:
                    intel = profile.intelligence
                    writer.writerow([
                        profile.rank,
                        profile.company.ticker,
                        intel.verdict if intel else profile.recommendation,
                        intel.quality_grade if intel else 'N/A',
                        f"{intel.quality_score:.0f}" if intel else 'N/A',
                        f"{intel.margin_of_safety:.2f}" if intel else 'N/A',
                        f"${intel.buy_below_price:.2f}" if intel and intel.buy_below_price else 'N/A',
                        f"${profile.market_data.current_price:.2f}" if profile.market_data.current_price else 'N/A',
                        profile.confidence.level
                    ])
            generated_files.append(csv_path)
            print(f"\n  Summary CSV: {csv_path}")
        except Exception as e:
            print(f"\n  Failed to create CSV: {e}")

    return generated_files


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="MOSEE Local Report Generator - Generate PDF stock analysis reports",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    python scripts/run_local_report.py AAPL
    python scripts/run_local_report.py AAPL MSFT GOOGL
    python scripts/run_local_report.py AAPL --output ./my_reports
    python scripts/run_local_report.py --file tickers.txt --csv
        """
    )

    parser.add_argument(
        'tickers',
        nargs='*',
        help='Stock ticker symbol(s) to analyze'
    )
    parser.add_argument(
        '--file', '-f',
        type=str,
        help='Read tickers from file (one per line)'
    )
    parser.add_argument(
        '--output', '-o',
        type=str,
        default='./outputs/reports',
        help='Output directory for reports (default: ./outputs/reports)'
    )
    parser.add_argument(
        '--simple',
        action='store_true',
        help='Generate simple one-page report instead of comprehensive'
    )
    parser.add_argument(
        '--no-charts',
        action='store_true',
        help='Skip charts in report (faster generation)'
    )
    parser.add_argument(
        '--json',
        action='store_true',
        help='Also output JSON data alongside PDF'
    )
    parser.add_argument(
        '--csv',
        action='store_true',
        help='Also output CSV summary of all analyzed stocks'
    )
    parser.add_argument(
        '--debug',
        action='store_true',
        help='Show detailed debug output'
    )

    args = parser.parse_args()

    # Collect tickers
    tickers = list(args.tickers) if args.tickers else []

    # Read from file if specified
    if args.file:
        try:
            with open(args.file, 'r') as f:
                file_tickers = [line.strip() for line in f if line.strip() and not line.startswith('#')]
                tickers.extend(file_tickers)
        except FileNotFoundError:
            print(f"Error: File not found: {args.file}")
            sys.exit(1)

    # Validate we have tickers
    if not tickers:
        print("Error: No tickers provided. Use positional arguments or --file option.")
        print("\nUsage examples:")
        print("  python scripts/run_local_report.py AAPL")
        print("  python scripts/run_local_report.py AAPL MSFT GOOGL")
        print("  python scripts/run_local_report.py --file tickers.txt")
        sys.exit(1)

    # Remove duplicates while preserving order
    seen = set()
    unique_tickers = []
    for t in tickers:
        t_upper = t.upper().strip()
        if t_upper not in seen:
            seen.add(t_upper)
            unique_tickers.append(t_upper)
    tickers = unique_tickers

    print_banner()
    print(f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"Tickers: {', '.join(tickers)}")
    print(f"Output: {args.output}")
    print(f"Report type: {'Simple' if args.simple else 'Comprehensive'}")

    # Generate reports
    generated_files = generate_reports(
        tickers=tickers,
        output_dir=args.output,
        simple=args.simple,
        include_charts=not args.no_charts,
        include_json=args.json,
        include_csv=args.csv,
        debug=args.debug
    )

    if generated_files:
        print(f"\n" + "=" * 50)
        print(f"✓ Generated {len(generated_files)} file(s):")
        for f in generated_files:
            print(f"  - {f}")
        print(f"\nReports saved to: {args.output}")
    else:
        print("\n✗ No reports generated.")
        sys.exit(1)


if __name__ == "__main__":
    main()
