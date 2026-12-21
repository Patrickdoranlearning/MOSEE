#!/usr/bin/env python3
"""
Record a Quality Capitulation narrative assessment from the terminal.

The QC screen scores 90 points mechanically and reserves 10 for the judgement it
refuses to make by machine: is the company's trouble temporary operating distress,
or has its earning power been destroyed? This script is how you write that down.

    python scripts/record_qc_assessment.py DGE.L
    python scripts/record_qc_assessment.py DGE.L --show

It asks the three questions, refuses one-word answers, and stores the judgement
against the drawdown as it stands today — so a thesis written at -55% is not
silently reused when the stock is at -80%.

Environment:
    POSTGRES_URL - PostgreSQL connection URL (same env as db_client.py)
"""

import os
import sys
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from MOSEE.qc_assessment import (  # noqa: E402
    ASSESSMENT_QUESTIONS, MIN_ANSWER_CHARS, VALID_VERDICTS, CONVICTION_LEVELS,
    NarrativeAssessment, evaluate_assessment,
)


def _wrap(text, width=76, indent="  "):
    out, line = [], indent
    for word in text.split():
        if len(line) + len(word) + 1 > width:
            out.append(line)
            line = indent + word
        else:
            line = (line + " " + word) if line.strip() else indent + word
    if line.strip():
        out.append(line)
    return "\n".join(out)


def _ask_long(prompt, help_text):
    print("\n" + "=" * 78)
    print(prompt)
    print(_wrap(help_text))
    print(f"  (at least {MIN_ANSWER_CHARS} characters; blank line to finish)")
    print("=" * 78)
    lines = []
    while True:
        try:
            line = input("> " if not lines else "  ")
        except EOFError:
            break
        if line.strip() == "" and lines:
            break
        if line.strip() == "" and not lines:
            continue
        lines.append(line)
    return "\n".join(lines).strip()


def _ask_choice(prompt, options, hints=None):
    print("\n" + prompt)
    for i, o in enumerate(options, 1):
        hint = f"  — {hints[o]}" if hints and o in hints else ""
        print(f"  {i}. {o}{hint}")
    while True:
        raw = input("> ").strip()
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1]
        if raw.upper() in options:
            return raw.upper()
        print(f"  Pick 1-{len(options)}.")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Record a QC narrative assessment.")
    parser.add_argument("ticker")
    parser.add_argument("--show", action="store_true",
                        help="Show the current assessment and exit without changing it.")
    parser.add_argument("--author", default=os.environ.get("USER"),
                        help="Who is making this judgement.")
    args = parser.parse_args(argv)

    if not (os.environ.get("POSTGRES_URL") or os.environ.get("DATABASE_URL")):
        print("ERROR: POSTGRES_URL environment variable is required.")
        sys.exit(1)

    from MOSEE.db_client import MOSEEDatabaseClient
    from MOSEE.qc_assessment import assessment_from_row

    ticker = args.ticker.upper()
    client = MOSEEDatabaseClient()
    try:
        existing = assessment_from_row(client.get_qc_assessment(ticker))

        if args.show:
            if not existing:
                print(f"No assessment recorded for {ticker}.")
                return
            print(f"\n{ticker} — assessed {existing.assessed_at} by {existing.author or 'unknown'}")
            print(f"Judgement: {existing.verdict} ({existing.conviction} conviction)")
            for q in ASSESSMENT_QUESTIONS:
                print(f"\n{q['prompt']}\n{_wrap(existing.answers.get(q['key'], '—'))}")
            result = evaluate_assessment(existing)
            print(f"\nWorth: {result.points if result.points is not None else 'nothing'} points"
                  f" — {result.detail}")
            for p in result.problems:
                print(f"  ! {p}")
            return

        # Latest drawdown/score, so the judgement is frozen against the situation
        # it was actually made in.
        drawdown = qc_mech = None
        row = None
        try:
            conn = client._get_conn()
            cur = conn.cursor()
            cur.execute(
                "SELECT qc_drawdown, qc_mechanical FROM mosee_stock_analyses "
                "WHERE ticker = %s ORDER BY analysis_date DESC LIMIT 1", (ticker,))
            row = cur.fetchone()
            cur.close()
        except Exception:
            pass
        if row:
            drawdown = float(row["qc_drawdown"]) if row.get("qc_drawdown") is not None else None
            qc_mech = float(row["qc_mechanical"]) if row.get("qc_mechanical") is not None else None

        print(f"\nQuality Capitulation assessment — {ticker}")
        if drawdown is not None:
            print(f"Currently {drawdown:.0%} below its window high"
                  + (f", mechanical score {qc_mech:.1f}/90." if qc_mech is not None else "."))
        if existing:
            print(f"(Replacing the assessment written {existing.assessed_at}.)")

        answers = {}
        for q in ASSESSMENT_QUESTIONS:
            while True:
                text = _ask_long(f"Stage {q['stage']}: {q['prompt']}", q["help"])
                if len(text) >= MIN_ANSWER_CHARS:
                    answers[q["key"]] = text
                    break
                print(f"  That is {len(text)} characters. This is the judgement the whole "
                      f"strategy rests on — say more.")

        verdict = _ask_choice("Your judgement:", list(VALID_VERDICTS), {
            "TEMPORARY": "the earning power survives this",
            "UNCERTAIN": "honest — and worth few points",
            "PERMANENT": "earning power destroyed; rejects the candidate",
        })
        conviction = _ask_choice("How sure are you?", list(CONVICTION_LEVELS))

        candidate = NarrativeAssessment(
            ticker=ticker, verdict=verdict, conviction=conviction, answers=answers,
            assessed_at=None, author=args.author, drawdown_at_assessment=drawdown,
        )
        from datetime import date
        candidate.assessed_at = date.today().isoformat()
        result = evaluate_assessment(candidate, current_drawdown=drawdown)

        print("\n" + "=" * 78)
        print(f"Worth {result.points:.1f} of 10 narrative points — {result.detail}")
        if result.problems:
            for p in result.problems:
                print(f"  ! {p}")
        if input("\nSave? [y/N] ").strip().lower() != "y":
            print("Not saved.")
            return

        ok = client.save_qc_assessment(
            ticker=ticker, verdict=verdict, conviction=conviction, answers=answers,
            author=args.author, drawdown_at_assessment=drawdown,
            qc_mechanical_at_assessment=qc_mech,
        )
        print("Saved. The score updates on the next analysis run." if ok else "Save FAILED.")
    finally:
        client.close()


if __name__ == "__main__":
    main()
