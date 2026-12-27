"""Add companies missing from data/ticker_data_enhanced.csv, exchange by exchange.

The universe file was one fixed list. It held a quarter of Stockholm's larger companies and
none of the small ones, so MOSEE could never find them. This asks Yahoo's screener for
every listing on an exchange, then keeps one ordinary share per real company:

    python scripts/add_listings.py                 # show what would be added
    python scripts/add_listings.py --write         # add it

Left out, and counted in the summary: companies already in the file under any ticker,
second listings and share classes, funds and shells, copies of foreign shares, and
anything below MIN_CAP_EUR (too thinly traded to buy sensibly).
The nightly refresh rates never-seen stocks first, so new rows need nothing else.

Company details are kept in --cache, so a stopped run carries on where it left off.
"""

import argparse
import csv
import json
import re
import sys
import tempfile
import time
import unicodedata
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import yfinance as yf
from yfinance import EquityQuery
from yfinance.data import YfData

from MOSEE.analysis_runner import _derive_cap_size
from MOSEE.data_retrieval.rate_limiter import get_fx_pair_rate

CSV_PATH = Path(__file__).parent.parent / "data" / "ticker_data_enhanced.csv"
PROFILE_URL = "https://query2.finance.yahoo.com/v10/finance/quoteSummary/"
MIN_CAP_EUR = 20e6
SECONDS_BETWEEN_PROFILES = 0.6
PROFILE_WORKERS = 3

# Iceland is not here: Yahoo often has no krona rate for the day, so its stocks go unrated.
# Yahoo region and exchange, home exchanges first: a company listed on two keeps the first.
EXCHANGES = [("se", "STO"), ("no", "OSL"), ("fi", "HEL"), ("dk", "CPH"), ("ie", "ISE"), ("gb", "LSE"), ("de", "GER")]

# Where a company may be based. Yahoo gives the registered or head office, so shipping and
# holding companies with a home listing here appear under Bermuda, Cyprus and the like.
NORDIC = {"Sweden", "Norway", "Finland", "Denmark", "Iceland", "Faroe Islands", "Greenland", "Estonia"}
OFFSHORE = {"Bermuda", "Cyprus", "Luxembourg", "Malta", "Switzerland", "Netherlands", "United Kingdom"}
ISLES = {"United Kingdom", "Ireland", "Guernsey", "Jersey", "Isle of Man", "Gibraltar"}
BASED_IN = {
    "STO": NORDIC | OFFSHORE, "OSL": NORDIC | OFFSHORE, "HEL": NORDIC, "CPH": NORDIC,
    "ISE": ISLES, "LSE": ISLES, "GER": {"Germany", "Austria", "Luxembourg", "Switzerland"},
}

LEGAL_WORDS = set(
    "ab publ asa as oyj abp plc ag se sa nv kgaa gmbh co group holding holdings ltd limited inc "
    "corporation corp a s the and company kg aktiengesellschaft spa class series ser".split())
FUND_NAME = re.compile(r"\b(trust|vcts?|funds?|etf|etc|etp|ucits|investment co|investment company)\b", re.I)
FUND_INDUSTRIES = {"Shell Companies", "Closed-End Fund - Equity", "Closed-End Fund - Debt", "Closed-End Fund - Foreign",
                   "Exchange Traded Fund"}


# Checked by hand: Yahoo's details make these look like ordinary companies.
NOT_COMPANIES = {
    "TRIG.L": "fund or shell",  # Renewables Infrastructure Group, an investment company
    "HFEL.L": "fund or shell",  # Henderson Far East Income, an investment trust
    "SYNC.L": "fund or shell",  # Syncona, an investment company
    "NBS.L": "preference share or foreign line",  # Nationwide deferred shares; members own it
    "SNM-SDB.ST": "preference share or foreign line",  # ShaMaran, home listing in Canada
}


def plain_name(name: str) -> str:
    """'Dürr Aktiengesellschaft' and 'DUERR AG' style variants reduced to comparable words."""
    text = re.sub(r"\b(ser|series|class)\.? [a-d]\b", " ", (name or "").lower())
    for old, new in (("ø", "o"), ("æ", "ae"), ("ß", "ss"), ("&", " ")):
        text = text.replace(old, new)
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    words = re.sub(r"[^a-z0-9]+", " ", re.sub(r"[.'’]", "", text)).split()
    return " ".join(w for w in words if w not in LEGAL_WORDS)


def is_ordinary_home_line(quote: dict) -> bool:
    """False for preference shares and for London's copies of shares listed elsewhere."""
    symbol = quote["symbol"]
    if re.search(r"-(PREF|PREFB?|D)\.", symbol):
        return False
    return quote["exchange"] != "LSE" or (quote.get("currency") in ("GBp", "GBP") and not symbol.startswith("0"))


def pick_new(quotes: list, universe: list, to_eur) -> tuple:
    """One listing per company that the file does not have. Returns (listings, why others went)."""
    have = {row["ticker"].upper() for row in universe}
    names = {plain_name(row["name"]) for row in universe} - {""}
    rank = {exchange: i for i, (_, exchange) in enumerate(EXCHANGES)}
    chosen, dropped = {}, Counter()
    for quote in quotes:
        name = plain_name(quote.get("longName") or quote.get("shortName"))
        if quote["symbol"].upper() in have or name in names:
            dropped["already in the file"] += 1
        elif quote.get("quoteType") != "EQUITY" or not name:
            dropped["not a share, or no name"] += 1
        elif not is_ordinary_home_line(quote):
            dropped["preference share or foreign line"] += 1
        elif FUND_NAME.search(quote.get("longName") or quote["shortName"]):
            dropped["fund or shell"] += 1
        elif (to_eur(quote.get("marketCap"), quote.get("currency")) or 0) < MIN_CAP_EUR:
            dropped["below the size floor"] += 1
        else:
            order = (rank[quote["exchange"]], -(quote.get("averageDailyVolume3Month") or 0))
            if name in chosen:
                dropped["second listing or share class"] += 1
            if name not in chosen or order < chosen[name][0]:
                chosen[name] = (order, quote)
    return [quote for _, quote in chosen.values()], dropped


def why_not(quote: dict, profile: dict):
    """The reason a listing is not a company MOSEE should follow, or None."""
    if quote["symbol"] in NOT_COMPANIES:
        return NOT_COMPANIES[quote["symbol"]]
    industry, country = profile.get("industry"), profile.get("country")
    if not industry or not country:
        return "no industry or country at Yahoo"
    name = quote.get("longName") or quote.get("shortName") or ""
    if industry in FUND_INDUSTRIES or (industry.startswith("Asset Management") and (
            FUND_NAME.search(name) or not profile.get("fullTimeEmployees"))):
        return "fund or shell"
    if country not in BASED_IN[quote["exchange"]]:
        return "based elsewhere"
    # Xetra also trades copies of foreign giants (Roche, JBS). A neighbour whose real home it
    # is, like tonies or EDAG, keeps its accounts in euro.
    if quote["exchange"] == "GER" and country != "Germany" and quote.get("financialCurrency") != "EUR":
        return "based elsewhere"
    return None


def fetch_quotes() -> list:
    fields = ("symbol", "exchange", "longName", "shortName", "marketCap", "currency",
              "financialCurrency", "quoteType", "averageDailyVolume3Month")
    quotes = {}
    for region, exchange in EXCHANGES:
        query = EquityQuery("and", [EquityQuery("eq", ["region", region]), EquityQuery("is-in", ["exchange", exchange]),
                                    EquityQuery("gt", ["intradaymarketcap", 0])])
        offset, total = 0, 1
        while offset < total:
            for wait in (5, 20, 60, None):  # a dropped connection must not lose the whole run
                try:
                    page = yf.screen(query, size=250, offset=offset, sortField="intradaymarketcap", sortAsc=False)
                    break
                except Exception:
                    if wait is None:
                        raise
                    time.sleep(wait)
            total = page["total"]
            if not page["quotes"]:
                raise RuntimeError(f"{exchange}: Yahoo stopped at {offset} of {total}")
            quotes.update((q["symbol"], {f: q.get(f) for f in fields}) for q in page["quotes"])
            offset += len(page["quotes"])
            time.sleep(0.4)
        print(f"{exchange}: {total} listings", flush=True)
    return list(quotes.values())


def fetch_profile(symbol: str):
    """Industry, country and staff count, or None when Yahoo did not answer."""
    time.sleep(SECONDS_BETWEEN_PROFILES)
    try:
        data = YfData().get_raw_json(PROFILE_URL + symbol, params={"modules": "assetProfile"})
    except Exception as error:
        if "404" in str(error):  # Yahoo's answer for trusts and others it holds no details on
            return {}
        # Unanswered is not "no details": leave it for the next run.
        print(f"  {symbol}: {str(error)[:100]}", flush=True)
        return None
    result = (data["quoteSummary"]["result"] or [{}])[0].get("assetProfile", {})
    return {k: result.get(k) for k in ("industry", "country", "fullTimeEmployees")}


def fetch_profiles(symbols: list, cache_path: Path) -> dict:
    profiles = json.loads(cache_path.read_text()) if cache_path.exists() else {}
    wanted = [s for s in symbols if s not in profiles]
    with ThreadPoolExecutor(PROFILE_WORKERS) as pool:
        for start in range(0, len(wanted), 60):
            batch = wanted[start:start + 60]
            found = {s: p for s, p in zip(batch, pool.map(fetch_profile, batch)) if p is not None}
            profiles.update(found)
            cache_path.write_text(json.dumps(profiles))
            print(f"  {len(profiles)} of {len(symbols)} company details", flush=True)
            if len(found) < len(batch) / 2:
                raise RuntimeError("Yahoo is not answering; run again later to carry on")
    return profiles


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--write", action="store_true", help="add the companies to the file")
    parser.add_argument("--cache", type=Path, default=Path(tempfile.gettempdir()) / "mosee-listing-profiles.json")
    args = parser.parse_args()

    with open(CSV_PATH, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fields, universe = list(reader.fieldnames), list(reader)

    quotes = fetch_quotes()
    rates = {"USD": 1.0}

    def to_usd(amount, currency):
        currency = "GBP" if currency == "GBp" else currency  # Yahoo gives market cap in pounds
        if not amount or not currency:
            return None
        if currency not in rates:
            rates[currency] = get_fx_pair_rate(f"{currency}USD=X")
        if rates[currency] is None:  # never let a lost rate pass for a tiny company
            raise RuntimeError(f"no exchange rate for {currency}; run again later")
        return amount * rates[currency]

    def to_eur(amount, currency):
        usd = to_usd(amount, currency)
        return None if usd is None else usd / to_usd(1.0, "EUR")

    listings, dropped = pick_new(quotes, universe, to_eur)
    print(f"{len(listings)} possible new companies", flush=True)
    profiles = fetch_profiles([q["symbol"] for q in listings], args.cache)

    added = []
    for quote in listings:
        profile = profiles.get(quote["symbol"])
        reason = "Yahoo did not answer" if profile is None else why_not(quote, profile)
        if reason:
            dropped[reason] += 1
            continue
        added.append({
            "ticker": quote["symbol"],
            "cap": _derive_cap_size(to_usd(quote["marketCap"], quote["currency"])),
            "country": profile["country"],
            "industry": profile["industry"],
            "financial_currency": quote.get("financialCurrency") or "",
            "currency": quote["currency"].replace("GBp", "GBP"),  # as every London row has it
            "name": " ".join((quote.get("longName") or quote["shortName"]).split()),
        })

    print("Left out:", dict(dropped.most_common()))
    print(f"New: {len(added)}", dict(Counter(r["country"] for r in added).most_common()), dict(Counter(r["cap"] for r in added)))
    if args.write:
        with open(CSV_PATH, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
            writer.writeheader()
            writer.writerows(universe + added)
        print(f"The file now holds {len(universe) + len(added)} stocks")


if __name__ == "__main__":
    main()
