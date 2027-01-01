"""Rolling refresh: which tickers a run picks, and when it stops. No network, no DB."""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from MOSEE.data_retrieval.market_data import get_exchange_rate_to_usd  # noqa: E402
from scripts import run_weekly_analysis as runner  # noqa: E402

NOW = datetime(2026, 12, 21, tzinfo=timezone.utc)


def _status(days_ago, failures=0):
    return {"last_attempt_at": NOW - timedelta(days=days_ago), "consecutive_failures": failures}


def _universe(tickers, cap="large"):
    return pd.DataFrame({
        "ticker": tickers, "cap": cap, "country": "United States",
        "currency": "USD", "financial_currency": "USD",
    })


def _pick(df, statuses):
    return runner.select_due_tickers(df, statuses, 28, NOW)["ticker"].tolist()


# --- selection -------------------------------------------------------------

def test_cold_start_takes_everything_largest_first():
    df = _universe(["TINY", "HUGE", "MID"])
    df["cap"] = ["extra_small", "mega", "medium"]
    assert _pick(df, {}) == ["HUGE", "MID", "TINY"]


def test_never_tried_then_longest_waiting_and_fresh_ones_skipped():
    statuses = {"OLD": _status(40), "OLDER": _status(60), "FRESH": _status(27)}
    assert _pick(_universe(["OLD", "FRESH", "OLDER", "NEW"]), statuses) == ["NEW", "OLDER", "OLD"]


def test_a_small_overdue_stock_beats_a_large_one_that_waited_less():
    df = _universe(["BIG", "SMALL"])
    df["cap"] = ["mega", "extra_small"]
    assert _pick(df, {"BIG": _status(30), "SMALL": _status(31)}) == ["SMALL", "BIG"]


@pytest.mark.parametrize("failures,wait", [(1, 1), (2, 7), (3, 28), (4, 90), (9, 90)])
def test_failures_back_off_but_are_always_retried(failures, wait):
    df = _universe(["X"])
    assert _pick(df, {"X": _status(wait - 1, failures)}) == []
    assert _pick(df, {"X": _status(wait, failures)}) == ["X"]


def test_nothing_due_is_an_empty_list():
    assert _pick(_universe(["X"]), {"X": _status(1)}) == []


def test_a_rating_made_under_other_rules_does_not_wait_28_days():
    statuses = {"OLD_RULES": _status(4), "CURRENT": _status(4), "FAILED": _status(4, failures=2)}
    due = runner.select_due_tickers(
        _universe(["CURRENT", "OLD_RULES", "FAILED"]), statuses, 28, NOW,
        outdated={"OLD_RULES", "FAILED"})
    assert due["ticker"].tolist() == ["OLD_RULES"]  # a failing ticker keeps its longer wait


def test_old_rules_go_before_current_ratings_that_waited_longer():
    statuses = {"OLD_RULES": _status(4), "CURRENT": _status(40)}
    due = runner.select_due_tickers(
        _universe(["CURRENT", "OLD_RULES", "NEW"]), statuses, 28, NOW, outdated={"OLD_RULES"})
    assert due["ticker"].tolist() == ["NEW", "OLD_RULES", "CURRENT"]


# --- the run loop ----------------------------------------------------------

class FakeDB:
    def __init__(self, statuses=None, saves=True, size_mb=10):
        self.statuses, self.saves, self.size_mb = statuses or {}, saves, size_mb
        self.ledger = []
        self.outdated = set()

    def get_outdated_tickers(self, methodology):
        return self.outdated

    def get_ticker_statuses(self):
        return self.statuses

    def get_database_size_mb(self):
        return self.size_mb

    def save_analysis_result(self, run_id, result):
        return self.saves

    def record_ticker_attempt(self, ticker, failure_reason=None):
        self.ledger.append((ticker, failure_reason))

    def update_run_progress(self, *args, **kwargs):
        pass


@pytest.fixture
def run(monkeypatch):
    """Run the loop with a fake engine: tickers starting 'DEAD' return no data."""
    monkeypatch.setattr(runner, "get_exchange_rate_to_usd", lambda currency: 1.1)

    def _run(tickers, db, reachable=True, df=None, **kwargs):
        monkeypatch.setattr(runner, "yahoo_is_reachable", lambda: reachable)
        monkeypatch.setattr(
            runner, "run_single_analysis",
            lambda ticker, *a, **k: None if ticker.startswith("DEAD")
            else {"intelligence_report": {"verdict": "HOLD"}})
        _, saved, stats = runner.run_analysis(
            _universe(tickers) if df is None else df, countries=None, cap_sizes=None,
            db_client=db, run_id="run", refresh_days=28, **kwargs)
        return saved, stats
    return _run


DEAD = [f"DEAD{i}" for i in range(runner.MAX_CONSECUTIVE_FAILURES)]


def test_a_block_of_delisted_symbols_does_not_stop_the_run(run):
    db = FakeDB()
    saved, stats = run(DEAD + ["GOOD"], db, reachable=True)
    assert stats["abort_reason"] is None and saved == 1
    assert ("GOOD", None) in db.ledger and (DEAD[0], "no data") in db.ledger


def test_a_real_yahoo_block_aborts_and_blames_no_ticker(run):
    db = FakeDB()
    saved, stats = run(["GOOD"] + DEAD + ["NEVER_REACHED"], db, reachable=False)
    assert "Circuit breaker" in stats["abort_reason"]
    assert stats["remaining"] == 1
    assert db.ledger == [("GOOD", None)]  # the DEAD ones stay due for tomorrow


def test_the_run_takes_ratings_made_under_other_rules(run):
    yesterday = {"last_attempt_at": datetime.now(timezone.utc) - timedelta(days=1),
                 "consecutive_failures": 0}
    db = FakeDB({"A": yesterday, "B": yesterday})
    db.outdated = {"B"}
    run(["A", "B"], db)
    assert db.ledger == [("B", None)]


def test_a_short_tail_of_failures_is_recorded(run):
    db = FakeDB()
    run(["GOOD", "DEAD1"], db)
    assert db.ledger == [("GOOD", None), ("DEAD1", "no data")]


def test_known_dead_tickers_are_counted_separately(run):
    # Real clock here: run_analysis picks tickers against now().
    old = {"last_attempt_at": datetime.now(timezone.utc) - timedelta(days=99),
           "consecutive_failures": 2}
    _, stats = run(["DEAD1", "DEAD2"], FakeDB({"DEAD1": old}))
    assert (stats["failed_count"], stats["known_bad"]) == (2, 1)


def test_rejected_saves_abort_and_move_off_the_front_of_the_queue(run):
    db = FakeDB(saves=False)
    saved, stats = run([f"T{i}" for i in range(20)], db)
    assert "Database rejected" in stats["abort_reason"]
    assert saved == 0 and db.ledger[0] == ("T0", "database save failed")
    assert stats["attempted"] == runner.MAX_CONSECUTIVE_SAVE_FAILURES


def test_no_data_after_a_failed_save_is_still_a_ticker_failure(run):
    db = FakeDB(saves=False)
    run(["T1", "DEAD1"], db)
    assert db.ledger == [("T1", "database save failed"), ("DEAD1", "no data")]


def test_a_missing_exchange_rate_is_never_held_against_the_ticker(run, monkeypatch):
    df = _universe(["DEAD.T", "GOOD"])
    df["currency"] = ["JPY", "USD"]
    db = FakeDB()
    monkeypatch.setattr(runner, "get_exchange_rate_to_usd",
                        lambda currency: None if currency == "JPY" else 1.0)
    _, stats = run(None, db, df=df)
    assert stats["failure_reasons"] == {"no exchange rate for JPY": 1}
    assert db.ledger == [("GOOD", None)]


def test_a_stock_held_for_a_split_stays_due_every_night(run, monkeypatch):
    from MOSEE.splits import SplitPending

    def engine(ticker, *args, **kwargs):
        if ticker == "SPLIT":
            raise SplitPending("Share split on 23 Dec 2026")
        return {"intelligence_report": {"verdict": "HOLD"}}

    real = runner.run_analysis
    monkeypatch.setattr(runner, "run_analysis",
                        lambda *a, **k: monkeypatch.setattr(runner, "run_single_analysis", engine) or real(*a, **k))
    db = FakeDB()
    many = ["SPLIT"] * (runner.MAX_CONSECUTIVE_FAILURES + 1)
    saved, stats = run(many + ["GOOD"], db, reachable=False)
    assert saved == 1 and stats["abort_reason"] is None and stats["failed_count"] == 0
    assert stats["failure_reasons"] == {"share split pending": len(many)}
    assert db.ledger == [("GOOD", None)]


def test_a_failed_size_check_does_not_kill_the_run(run):
    db = FakeDB()
    db.get_database_size_mb = lambda: 1 / 0
    saved, stats = run(["T1"], db, db_limit_mb=512)
    assert saved == 1 and stats["abort_reason"] is None


def test_stops_before_the_database_is_full(run):
    _, stats = run(["T1"], FakeDB(size_mb=470), db_limit_mb=512)
    assert "nearly full" in stats["abort_reason"] and stats["attempted"] == 0


def test_time_budget_is_a_clean_stop(run, monkeypatch):
    clock = iter(range(0, 10_000, 60))  # each look at the clock is a minute later
    monkeypatch.setattr(runner.time, "monotonic", lambda: next(clock))
    _, stats = run([f"T{i}" for i in range(10)], FakeDB(), time_budget_minutes=4)
    assert stats["abort_reason"] is None
    assert (stats["attempted"], stats["remaining"]) == (3, 7)


def test_unsupported_currency_is_named_in_the_ledger(run):
    df = _universe(["DEAD.IS"])
    df["currency"] = df["financial_currency"] = "TRY"
    db = FakeDB()
    run(None, db, df=df)
    assert db.ledger == [("DEAD.IS", "unsupported currency TRY")]


# --- currencies ------------------------------------------------------------

def test_hyperinflation_and_sanctioned_currencies_are_never_converted():
    for currency in ("TRY", "ARS", "RUB"):
        assert get_exchange_rate_to_usd(currency) is None


def test_an_unreachable_source_is_never_held_against_the_ticker(run, monkeypatch):
    from MOSEE.sources import SourceUnavailable

    def engine(ticker, *args, **kwargs):
        if ticker.startswith("LOST"):
            raise SourceUnavailable("Could not reach Yahoo")
        return {"intelligence_report": {"verdict": "HOLD"}}

    real = runner.run_analysis
    monkeypatch.setattr(runner, "run_analysis",
                        lambda *a, **k: monkeypatch.setattr(runner, "run_single_analysis", engine) or real(*a, **k))
    db = FakeDB()
    _, stats = run(["LOST1", "GOOD"], db)
    assert stats["failure_reasons"] == {"data source not reached": 1}
    assert db.ledger == [("GOOD", None)]
    # A dead connection still stops the run instead of skipping the whole market.
    _, stats = run([f"LOST{i}" for i in range(runner.MAX_CONSECUTIVE_FAILURES + 5)], FakeDB(), reachable=False)
    assert "Circuit breaker" in stats["abort_reason"]
