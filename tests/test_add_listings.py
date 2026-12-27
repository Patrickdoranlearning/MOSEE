"""Which of an exchange's listings become companies in the universe file. No network."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from scripts import add_listings  # noqa: E402
from scripts.add_listings import pick_new, plain_name, why_not  # noqa: E402


def listing(symbol, name, exchange="STO", cap=100e6, volume=1000, currency="SEK", kind="EQUITY"):
    return {"symbol": symbol, "longName": name, "exchange": exchange, "marketCap": cap,
            "averageDailyVolume3Month": volume, "currency": currency, "quoteType": kind}


def picked(*quotes, universe=()):
    chosen, dropped = pick_new(list(quotes), list(universe), lambda cap, currency: cap)
    return [q["symbol"] for q in chosen], dropped


def test_one_line_per_company_the_most_traded_on_its_first_exchange():
    symbols, dropped = picked(
        listing("RATO-A.ST", "Ratos AB (publ)", volume=10),
        listing("RATO-B.ST", "Ratos AB (publ)", volume=9000),
        listing("RAT.DE", "Ratos AB", exchange="GER", volume=99999, currency="EUR"),
    )
    assert symbols == ["RATO-B.ST"]
    assert dropped["second listing or share class"] == 2


def test_a_company_already_held_under_another_ticker_is_not_added_twice():
    held = [{"ticker": "DUE.F", "name": "Dürr Aktiengesellschaft"}]
    assert picked(listing("DUE.DE", "Dürr AG", exchange="GER", currency="EUR"), universe=held)[0] == []


def test_an_unnamed_row_in_the_file_does_not_swallow_new_companies():
    assert picked(listing("SUS.ST", "Surgical Science"), universe=[{"ticker": "X", "name": ""}])[0] == ["SUS.ST"]


def test_preference_shares_foreign_lines_funds_and_tiny_companies_are_left_out():
    symbols, _ = picked(
        listing("VOLO-PREF.ST", "Volati AB"),
        listing("SBB-D.ST", "Samhällsbyggnadsbolaget"),
        listing("0RKK.L", "Some Foreign plc", exchange="LSE", currency="GBp"),
        listing("ABC.L", "Dollar Line plc", exchange="LSE", currency="USD"),
        listing("SMT.L", "Scottish Mortgage Investment Trust PLC", exchange="LSE", currency="GBp"),
        listing("TINY.ST", "Tiny AB", cap=19e6),
        listing("ABDP.L", "AB Dynamics plc", exchange="LSE", currency="GBp"),
    )
    assert symbols == ["ABDP.L"]


def test_names_match_across_accents_legal_words_and_punctuation():
    assert plain_name("Dürr Aktiengesellschaft") == plain_name("Durr AG")
    assert plain_name("H. Lundbeck A/S") == plain_name("H Lundbeck")
    assert plain_name("Ørsted A/S") == "orsted"


def test_only_real_businesses_based_in_the_region_are_kept():
    quote = listing("X.L", "X plc", exchange="LSE")
    real = {"industry": "Software - Application", "country": "United Kingdom", "fullTimeEmployees": 40}
    assert why_not(quote, real) is None
    assert why_not(quote, {**real, "country": "China"}) == "based elsewhere"
    assert why_not(quote, {**real, "industry": "Shell Companies"}) == "fund or shell"
    assert why_not(quote, {**real, "industry": "Asset Management", "fullTimeEmployees": None}) == "fund or shell"
    assert why_not(quote, {**real, "industry": "Asset Management"}) is None
    assert why_not(quote, {**real, "country": None}) == "no industry or country at Yahoo"


def test_the_german_exchange_keeps_euro_neighbours_but_not_copies_of_foreign_giants():
    swiss = {"industry": "Auto Parts", "country": "Switzerland", "fullTimeEmployees": 8000}
    assert why_not({**listing("ED4.DE", "EDAG", exchange="GER"), "financialCurrency": "EUR"}, swiss) is None
    assert why_not({**listing("RHO.DE", "Roche", exchange="GER"), "financialCurrency": "CHF"}, swiss) == "based elsewhere"


def test_details_yahoo_does_not_hold_are_remembered_but_a_lost_connection_is_not(monkeypatch):
    monkeypatch.setattr(add_listings, "SECONDS_BETWEEN_PROFILES", 0)
    for message, expected in (("HTTP Error 404: ", {}), ("Could not resolve host", None)):
        def fail(*args, **kwargs):
            raise RuntimeError(message)
        monkeypatch.setattr(add_listings, "YfData", lambda: type("Y", (), {"get_raw_json": staticmethod(fail)}))
        assert add_listings.fetch_profile("X.L") == expected


def test_share_classes_named_in_words_are_one_company():
    assert picked(
        listing("SKFVER-A.ST", "SKF Vertevo AB ser. A", volume=5),
        listing("SKFVER-B.ST", "SKF Vertevo AB ser. B", volume=900),
    )[0] == ["SKFVER-B.ST"]


def test_london_companies_may_start_with_a_digit_other_than_nought():
    assert picked(listing("4BB.L", "4basebio PLC", exchange="LSE", currency="GBp"))[0] == ["4BB.L"]


def test_known_impostors_are_refused_whatever_yahoo_says():
    bank = {"industry": "Banks - Regional", "country": "United Kingdom", "fullTimeEmployees": 26890}
    assert why_not(listing("NBS.L", "Nationwide Building Society", exchange="LSE"), bank)
