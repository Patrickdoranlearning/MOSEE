#!/usr/bin/env python3
"""
MOSEE Stock Screener

Filters the latest analysis per ticker on the implied annual return metric and
prints an aligned text table sorted by implied return (descending).

The default filters form the "Doubler" preset: stocks whose implied annual
return clears ~14.87%/yr (a ~2x over 5 years), with a confidence floor, a
margin-of-safety ceiling, and a freshness window.

Usage:
    python scripts/screen_stocks.py
    python scripts/screen_stocks.py --min-implied-return 0.20 --verdicts "BUY,STRONG BUY"
    python scripts/screen_stocks.py --all          # list everything, no filters

Environment Variables Required:
    POSTGRES_URL - PostgreSQL connection URL (same env as db_client.py)
"""

import os
import sys
import argparse
from pathlib import Path
from datetime import datetime

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

# Load environment variables from .env file if present
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # dotenv is optional


# The "Doubler" preset: ~2x over 5 years => (2 ** (1/5)) - 1 ≈ 0.1487/yr.
DEFAULT_MIN_IMPLIED_RETURN = 0.1487
DEFAULT_MIN_CONFIDENCE = 50.0      # vs confidence_score (0-100)
DEFAULT_MAX_MOS = 1.0              # vs margin_of_safety (price/conservative, LOWER is better)
DEFAULT_MAX_AGE_DAYS = 60         # vs analysis_date
DEFAULT_MIN_QUALITY = 65.0         # vs quality_score (0-100) — quality floor
DEFAULT_LIMIT = 50

# Buy-side verdicts kept by default (the Doubler preset). A cheap implied return
# on a SELL/AVOID/HOLD is usually a value trap, so the default screen also
# requires MOSEE to actually like the business. These strings match the DB
# verdict CHECK constraint in db_client.py. Overridable via --verdicts.
DEFAULT_BUY_VERDICTS = {"STRONG BUY", "BUY", "ACCUMULATE", "WATCHLIST"}

# --- Quality Capitulation preset -------------------------------------------
# A separate screen, not a loosened Doubler. It hunts price-fundamentals
# divergence: businesses whose share price has fallen much further than their
# through-cycle earning power. It deliberately ADMITS currently loss-making
# companies (the Doubler preset cannot see them, because implied_annual_return is
# built on projected earnings) and it does NOT gate on verdict — the engine values
# on current earnings, so it disagrees with this screen on nearly every candidate
# it is meant to find.
#
# Sorts on qc_low, the CONSERVATIVE end of the normalisation interval: for an owner
# who never sells, rank by the branch you cannot exit from.
QC_DEFAULT_MIN_SCORE = 45.0        # qc_low; "Watch" band and above
QC_DEFAULT_MIN_DRAWDOWN = 0.30
QC_DEFAULT_MAX_DRAWDOWN = 0.85     # beyond this the market is usually telling you something
QC_DEFAULT_MAX_LEVERAGE = 5.0      # net debt / EBITDA, worse of current and normalised
QC_DEFAULT_MIN_STATEMENT_YEARS = 6


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Screen MOSEE analyses by implied annual return (Doubler preset by default).",
    )
    parser.add_argument(
        "--min-implied-return", type=float, default=DEFAULT_MIN_IMPLIED_RETURN,
        help=f"Minimum implied annual return as a decimal fraction (default {DEFAULT_MIN_IMPLIED_RETURN} ≈ 14.87%%/yr).",
    )
    parser.add_argument(
        "--min-confidence", type=float, default=DEFAULT_MIN_CONFIDENCE,
        help=f"Minimum confidence_score, 0-100 (default {DEFAULT_MIN_CONFIDENCE:.0f}).",
    )
    parser.add_argument(
        "--max-mos", type=float, default=DEFAULT_MAX_MOS,
        help=f"Maximum margin_of_safety = price/conservative; LOWER is better (default {DEFAULT_MAX_MOS}).",
    )
    parser.add_argument(
        "--max-age-days", type=int, default=DEFAULT_MAX_AGE_DAYS,
        help=f"Maximum age of the analysis in days (default {DEFAULT_MAX_AGE_DAYS}).",
    )
    parser.add_argument(
        "--min-quality", type=float, default=DEFAULT_MIN_QUALITY,
        help=f"Minimum quality_score, 0-100 (default {DEFAULT_MIN_QUALITY:.0f}). Ignored with --no-quality-gate.",
    )
    parser.add_argument(
        "--no-quality-gate", action="store_true",
        help="Disable the quality_score floor entirely (escape hatch).",
    )
    parser.add_argument(
        "--verdicts", type=str, default=None,
        help=(
            "CSV of verdicts to keep, e.g. \"BUY,STRONG BUY,ACCUMULATE\". "
            "Defaults to the buy-side set (STRONG BUY, BUY, ACCUMULATE, WATCHLIST)."
        ),
    )
    parser.add_argument(
        "--limit", type=int, default=DEFAULT_LIMIT,
        help=f"Maximum rows to print (default {DEFAULT_LIMIT}).",
    )
    parser.add_argument(
        "--all", action="store_true",
        help="Drop all filters and list every ticker (including NULL implied return).",
    )
    parser.add_argument(
        "--preset", type=str, default="doubler",
        choices=["doubler", "quality-capitulation"],
        help=(
            "Which screen to run. 'doubler' (default) is unchanged. "
            "'quality-capitulation' hunts price-fundamentals divergence and ignores "
            "the implied-return/verdict/quality gates entirely."
        ),
    )
    parser.add_argument(
        "--qc-min-score", type=float, default=QC_DEFAULT_MIN_SCORE,
        help=f"Quality Capitulation: minimum qc_low, 0-90 (default {QC_DEFAULT_MIN_SCORE:.0f}).",
    )
    parser.add_argument(
        "--qc-min-drawdown", type=float, default=QC_DEFAULT_MIN_DRAWDOWN,
        help=f"Quality Capitulation: minimum drawdown from the window high (default {QC_DEFAULT_MIN_DRAWDOWN}).",
    )
    parser.add_argument(
        "--qc-max-drawdown", type=float, default=QC_DEFAULT_MAX_DRAWDOWN,
        help=f"Quality Capitulation: maximum drawdown (default {QC_DEFAULT_MAX_DRAWDOWN}).",
    )
    parser.add_argument(
        "--qc-include-excluded", action="store_true",
        help="Quality Capitulation: also show rows the screen excluded, with the reason.",
    )
    return parser.parse_args(argv)


def fetch_latest_rows(client):
    """Fetch the latest analysis row per ticker (DISTINCT ON), newest first."""
    conn = client._get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT DISTINCT ON (ticker)
            ticker, company_name, current_price, valuation_base,
            implied_annual_return, margin_of_safety, confidence_score,
            quality_score, verdict, analysis_date,
            qc_mechanical, qc_low, qc_total, qc_status, qc_band,
            qc_drawdown, qc_net_debt_ebitda, qc_statement_years
        FROM mosee_stock_analyses
        ORDER BY ticker, analysis_date DESC
        """
    )
    rows = cur.fetchall()
    cur.close()
    # RealDictCursor rows are dict-like; normalise to plain dicts.
    return [dict(r) for r in rows]


def _apply_filters(rows, args):
    """Apply the active filter set, returning (kept_rows, filter_header)."""
    if args.all:
        return rows, "Filters: NONE (--all: listing everything, including NULL implied return)"

    # Verdict gate: an explicit --verdicts overrides; otherwise default to the
    # buy-side set so a cheap implied return on a SELL/AVOID is not surfaced.
    if args.verdicts:
        verdict_set = {v.strip().upper() for v in args.verdicts.split(",") if v.strip()}
    else:
        verdict_set = set(DEFAULT_BUY_VERDICTS)

    # Quality gate: on unless explicitly disabled.
    quality_gate = None if args.no_quality_gate else args.min_quality

    today = datetime.now().date()
    kept = []
    for r in rows:
        iar = r.get("implied_annual_return")
        if iar is None:
            continue  # NULL implied return excluded unless --all
        if float(iar) < args.min_implied_return:
            continue

        conf = r.get("confidence_score")
        if conf is None or float(conf) < args.min_confidence:
            continue

        mos = r.get("margin_of_safety")
        if mos is None or float(mos) > args.max_mos:
            continue

        if quality_gate is not None:
            qs = r.get("quality_score")
            # Missing quality is not "good enough" — exclude when the gate is on.
            if qs is None or float(qs) < quality_gate:
                continue

        adate = r.get("analysis_date")
        if adate is not None:
            age_days = (today - adate).days
            if age_days > args.max_age_days:
                continue

        if verdict_set is not None:
            v = (r.get("verdict") or "").upper()
            if v not in verdict_set:
                continue

        kept.append(r)

    header = (
        "Filters: "
        f"min_implied_return>={args.min_implied_return:.4f} ({args.min_implied_return * 100:.2f}%/yr), "
        f"min_confidence>={args.min_confidence:.0f}, "
        f"max_mos<={args.max_mos:.2f}, "
        f"max_age_days<={args.max_age_days}"
    )
    if quality_gate is not None:
        header += f", min_quality>={quality_gate:.0f}"
    else:
        header += ", quality_gate=OFF"
    if verdict_set is not None:
        header += f", verdicts={sorted(verdict_set)}"
    return kept, header


def _apply_qc_filters(rows, args):
    """The Quality Capitulation screen. Independent of the Doubler gates."""
    today = datetime.now().date()
    kept = []
    for r in rows:
        status = (r.get("qc_status") or "").lower()
        if status in ("", "not_assessed"):
            continue  # analysed before this screen existed
        if status == "insufficient_data":
            continue  # refused on purpose; not a low score
        if status == "excluded" and not args.qc_include_excluded:
            continue

        adate = r.get("analysis_date")
        if adate is not None and (today - adate).days > args.max_age_days:
            continue

        if status != "excluded":
            score = r.get("qc_low")
            if score is None or float(score) < args.qc_min_score:
                continue
            dd = r.get("qc_drawdown")
            if dd is None:
                continue
            dd = float(dd)
            if dd < args.qc_min_drawdown or dd > args.qc_max_drawdown:
                continue
            yrs = r.get("qc_statement_years")
            if yrs is not None and int(yrs) < QC_DEFAULT_MIN_STATEMENT_YEARS:
                continue
            lev = r.get("qc_net_debt_ebitda")
            if lev is not None and float(lev) > QC_DEFAULT_MAX_LEVERAGE:
                continue

        kept.append(r)

    header = (
        "Screen: QUALITY CAPITULATION (price-fundamentals divergence)\n"
        f"Filters: qc_low>={args.qc_min_score:.0f}, "
        f"drawdown in [{args.qc_min_drawdown:.0%}, {args.qc_max_drawdown:.0%}], "
        f"statement_years>={QC_DEFAULT_MIN_STATEMENT_YEARS}, "
        f"net_debt/EBITDA<={QC_DEFAULT_MAX_LEVERAGE:.1f}, "
        f"max_age_days<={args.max_age_days}"
        + (", including excluded rows" if args.qc_include_excluded else "")
        + "\nNOTE: qc_total is NULL for every row until the temporary-vs-permanent"
        " judgment is made by hand. These are CANDIDATES, not conclusions."
    )
    return kept, header


def print_qc_table(rows, limit):
    """Sorted by qc_low descending — the conservative end of the interval."""
    def sort_key(r):
        v = r.get("qc_low")
        return float(v) if v is not None else float("-inf")

    rows = sorted(rows, key=sort_key, reverse=True)[:limit]
    headers = ["TICKER", "COMPANY", "QC_LOW", "QC_MID", "TOTAL", "BAND",
               "DRAWDOWN", "ND/EBITDA", "YRS", "STATUS"]
    table = [headers]
    for r in rows:
        # TOTAL is out of 100 and only exists once the temporary-vs-permanent
        # judgement has been written down; "-" means the work is outstanding.
        table.append([
            str(r.get("ticker") or "-"),
            (r.get("company_name") or "")[:26],
            _fmt_num(r.get("qc_low"), 1),
            _fmt_num(r.get("qc_mechanical"), 1),
            _fmt_num(r.get("qc_total"), 1),
            str(r.get("qc_band") or "-"),
            _fmt_pct(r.get("qc_drawdown")),
            _fmt_num(r.get("qc_net_debt_ebitda"), 1),
            str(r.get("qc_statement_years") or "-"),
            str(r.get("qc_status") or "-"),
        ])
    widths = [max(len(row[i]) for row in table) for i in range(len(headers))]

    def render(row):
        return "  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row))

    print(render(table[0]))
    print("  ".join("-" * w for w in widths))
    for row in table[1:]:
        print(render(row))
    print("")
    print(f"{len(rows)} row(s) shown. Sorted by qc_low (conservative normalisation).")
    print("TOTAL is out of 100 and appears only where the temporary-vs-permanent judgement")
    print("has been recorded — see: python scripts/record_qc_assessment.py TICKER")


def _fmt_num(value, places=2):
    if value is None:
        return "-"
    try:
        return f"{float(value):.{places}f}"
    except (TypeError, ValueError):
        return "-"


def _fmt_pct(value):
    if value is None:
        return "-"
    try:
        return f"{float(value) * 100:.2f}%"
    except (TypeError, ValueError):
        return "-"


def print_table(rows, limit):
    """Print an aligned text table sorted by implied_annual_return desc."""
    def sort_key(r):
        iar = r.get("implied_annual_return")
        # NULLs (only present under --all) sort to the bottom.
        return float(iar) if iar is not None else float("-inf")

    rows = sorted(rows, key=sort_key, reverse=True)[:limit]

    headers = [
        "TICKER", "COMPANY", "PRICE", "VAL_BASE",
        "IMPL_RET", "MOS", "CONF", "VERDICT", "DATE",
    ]
    table = [headers]
    for r in rows:
        company = (r.get("company_name") or "")[:28]
        table.append([
            str(r.get("ticker") or "-"),
            company,
            _fmt_num(r.get("current_price")),
            _fmt_num(r.get("valuation_base")),
            _fmt_pct(r.get("implied_annual_return")),
            _fmt_num(r.get("margin_of_safety")),
            _fmt_num(r.get("confidence_score"), 0),
            str(r.get("verdict") or "-"),
            str(r.get("analysis_date") or "-"),
        ])

    # Compute column widths.
    widths = [max(len(row[i]) for row in table) for i in range(len(headers))]

    def render(row):
        return "  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row))

    print(render(table[0]))
    print("  ".join("-" * w for w in widths))
    for row in table[1:]:
        print(render(row))

    print("")
    print(f"{len(rows)} row(s) shown.")


def main(argv=None):
    args = parse_args(argv)

    postgres_url = os.environ.get("POSTGRES_URL") or os.environ.get("DATABASE_URL")
    if not postgres_url:
        print("ERROR: POSTGRES_URL environment variable is required.")
        print('  export POSTGRES_URL="postgres://user:pass@host:5432/db"')
        sys.exit(1)

    from MOSEE.db_client import MOSEEDatabaseClient

    client = MOSEEDatabaseClient()
    try:
        rows = fetch_latest_rows(client)
    finally:
        client.close()

    if args.preset == "quality-capitulation":
        kept, header = _apply_qc_filters(rows, args)
        print(header)
        print("")
        print_qc_table(kept, args.limit)
    else:
        kept, header = _apply_filters(rows, args)
        print(header)
        print("")
        print_table(kept, args.limit)


if __name__ == "__main__":
    main()
