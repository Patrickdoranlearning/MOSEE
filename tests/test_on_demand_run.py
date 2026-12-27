"""On-demand runs: one per ticker, never 'success' unless saved, always closed."""
import pytest
from api.analyze import authorised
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
    def go(db, result={"company_name": "X", "intelligence_report": {"verdict": "SELL"}}):
        calls = []
        def engine(*a, **k):
            calls.append(k)
            if isinstance(result, Exception):
                raise result
            return result
        monkeypatch.setattr("MOSEE.db_client.MOSEEDatabaseClient", db if callable(db) else lambda: db)
        monkeypatch.setattr("MOSEE.analysis_runner.run_single_analysis", engine)
        monkeypatch.setattr("MOSEE.data_retrieval.market_data.get_ticker_info", lambda t: {})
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


def test_unreachable_database_still_runs_engine_but_reports_unsaved(run):
    out, calls = run(FakeDB(claim=RuntimeError("down")))
    assert calls[0]["db_client"] is None and out["status"] == "error"


def test_database_back_in_time_for_the_save_is_still_closed(run, monkeypatch):
    first, second = FakeDB(claim=RuntimeError("down")), FakeDB(saved=False)
    second.start_analysis_run = lambda **kw: "run-2"
    clients = iter([first, second])
    monkeypatch.setattr(mod, "log", lambda m: None)
    out, _ = run(lambda: next(clients))
    assert out["status"] == "error" and first.closed and second.closed
    assert second.completed == [("run-2", 0, "Could not save the analysis")]


def test_service_key(monkeypatch):
    monkeypatch.delenv("ANALYSIS_SERVICE_KEY", raising=False)
    assert not authorised("Bearer ") and not authorised(None)
    monkeypatch.setenv("ANALYSIS_SERVICE_KEY", "k")
    assert authorised("Bearer k") and not authorised("Bearer x") and not authorised(None)
