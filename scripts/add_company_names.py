"""Fill the `name` column of data/ticker_data_enhanced.csv from Yahoo.

The universe file had no names, so every analysis stored the ticker as the company
name and searching for "Berkshire" found nothing. The refresh already reads `name`
from this file (scripts/run_weekly_analysis.py); the website reads it too.

Only rows without a name are looked up, so re-run it after adding tickers:
    python scripts/add_company_names.py
"""

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from yfinance.data import YfData

from MOSEE.data_retrieval.rate_limiter import with_rate_limit

CSV_PATH = Path(__file__).parent.parent / "data" / "ticker_data_enhanced.csv"
QUOTE_URL = "https://query1.finance.yahoo.com/v7/finance/quote"
BATCH = 150


@with_rate_limit
def fetch_quotes(symbols: str) -> dict:
    """One rate-limited request for up to BATCH comma-separated symbols."""
    return YfData().get_raw_json(QUOTE_URL, params={"symbols": symbols, "formatted": "false"})


def fetch_names(tickers: list) -> dict:
    names = {}
    for start in range(0, len(tickers), BATCH):
        batch = tickers[start:start + BATCH]
        for quote in fetch_quotes(",".join(batch)).get("quoteResponse", {}).get("result", []):
            name = " ".join((quote.get("longName") or quote.get("shortName") or "").split())
            if name:
                names[quote["symbol"].upper()] = name
        print(f"{min(start + BATCH, len(tickers))}/{len(tickers)} looked up, {len(names)} named", flush=True)
    return names


def main() -> None:
    with open(CSV_PATH, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fields, rows = list(reader.fieldnames), list(reader)
    if "name" not in fields:
        fields.append("name")  # last, because the website reads columns by position
    missing = [r["ticker"] for r in rows if not r.get("name")]
    names = fetch_names(missing)
    for row in rows:
        row["name"] = row.get("name") or names.get(row["ticker"].upper(), "")
    with open(CSV_PATH, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"{sum(1 for r in rows if r['name'])} of {len(rows)} stocks have a name")


if __name__ == "__main__":
    main()
