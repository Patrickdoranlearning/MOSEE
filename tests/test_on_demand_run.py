"""On-demand runs: one per ticker, never 'success' unless saved, always closed."""
import pytest
from api.analyze import authorised
from MOSEE import sources
from MOSEE.sources import SourceUnavailable
from scripts import run_on_demand as mod


class FakeDB:
    def __init__(self, claim="run-1", saved=True):
        self.claim, self.saved, self.completed, self.closed = claim, saved, [], False
    def claim_on_demand_run(self, ticker, scope):
        if isinstance(self.claim, Exception):
            raise self.claim
        return self.claim
    def save_analysis_result(self, run_id, result): return self.saved
    def complete_analysis_run(self, run_id, n, error_message=None): self.completed.append((run_id, n, error_message))
    def start_analysis_run(self, **kw): raise RuntimeError("no database")
    def _get_conn(self): return self
    def rollback(self): pass
    def close(self): self.closed = True


@pytest.fixture
def run(monkeypatch):
    def go(db, result={"company_name": "X", "intelligence_report": {"verdict": "SELL"}}, info=lambda t: {}):
        calls = []
        def engine(*a, **k):
            calls.append(k)
            if isinstance(result, Exception):
                raise result
            return result
        monkeypatch.setattr("MOSEE.db_client.MOSEEDatabaseClient", db if callable(db) else lambda: db)
        monkeypatch.setattr("MOSEE.analysis_runner.run_single_analysis", engine)
        monkeypatch.setattr("MOSEE.data_retrieval.market_data.get_ticker_info", info)
        return mod.run_on_demand("KO"), calls
    return go


def test_saved_run_succeeds_and_is_completed(run):
    db = FakeDB()
    out, calls = run(db)
    assert out["status"] == "success" and db.completed == [("run-1", 1, None)] and db.closed
    assert calls[0]["db_client"] is db


def test_busy_ticker_is_refused_without_running(run):
    db = FakeDB(claim=None)
    out, calls = run(db)
    assert out["busy"] and calls == [] and db.closed


def test_failed_save_is_not_reported_as_success(run):
    db = FakeDB(saved=False)
    out, _ = run(db)
    assert out["status"] == "error" and db.completed[0][:2] == ("run-1", 0) and db.completed[0][2]


def test_no_data_closes_the_run_as_failed(run):
    db = FakeDB()
    out, _ = run(db, result=None)
    assert out["status"] == "error" and db.completed[0][2]


def test_crash_closes_the_run_as_failed(run):
    db = FakeDB()
    with pytest.raises(ValueError):
        run(db, result=ValueError("boom"))
    assert db.completed == [("run-1", 0, "Analysis did not finish")] and db.closed


def test_unreachable_database_stops_before_the_engine(run):
    db = FakeDB(claim=RuntimeError("could not translate host name"))
    out, calls = run(db)
    assert out["status"] == "error" and calls == [] and db.closed
    assert "host name" not in out["error"]


def test_unreachable_source_is_not_saved_and_closes_the_run(run):
    db = FakeDB()
    db.save_analysis_result = lambda *a: pytest.fail("saved a rating from partial data")
    out, _ = run(db, result=SourceUnavailable("Could not reach Yahoo"))
    assert out == {"status": "error", "ticker": "KO", "error": "Could not reach Yahoo"}
    assert db.completed == [("run-1", 0, "Could not reach Yahoo")] and db.closed


def test_lost_company_details_stop_the_run(run, monkeypatch):
    """Without the industry a bank would be valued as an ordinary company."""
    def info(ticker):
        sources.note_failure("Yahoo", "info", "dropped")
        raise ConnectionError("dropped")
    out, calls = run(FakeDB(), info=info)
    assert out["status"] == "error" and "Yahoo" in out["error"] and calls == []


def test_an_earlier_stocks_failure_does_not_stop_this_one(run):
    sources.note_failure("Yahoo", "another stock", "dropped")
    out, _ = run(FakeDB())
    assert out["status"] == "success"


def test_service_key(monkeypatch):
    monkeypatch.delenv("ANALYSIS_SERVICE_KEY", raising=False)
    assert not authorised("Bearer ") and not authorised(None)
    monkeypatch.setenv("ANALYSIS_SERVICE_KEY", "k")
    assert authorised("Bearer k") and not authorised("Bearer x") and not authorised(None)
