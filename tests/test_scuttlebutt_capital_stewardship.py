"""
Phase 1.5 — scuttlebutt capital stewardship: a None/non-finite D/E (negative
equity) must score 0 debt points, never the full "low debt" path. Kills the
35/35-for-negative-equity inversion.
"""
from MOSEE.scoring.scuttlebutt import _score_capital_stewardship


def _base_metrics(**overrides):
    m = {
        'free_cash_flow': 0.0,
        'net_income_latest': 0.0,   # fcf_conversion 0 → fcf points 0, isolates debt
        'debt_to_equity': 0.2,      # good leverage by default
        'interest_coverage': None,  # isolate the debt dimension
    }
    m.update(overrides)
    return m


def test_none_debt_scores_zero_debt_points():
    dim = _score_capital_stewardship(_base_metrics(debt_to_equity=None))
    # fcf 0 + debt 0 + ic 0 == 0
    assert dim.score == 0
    assert "negative equity" in dim.detail.lower()


def test_inf_debt_scores_zero_debt_points():
    # calculate_debt_to_equity no longer returns inf, but a stray inf must also
    # degrade to unknown (via _safe_float's finiteness check), not full points.
    dim = _score_capital_stewardship(_base_metrics(debt_to_equity=float('inf')))
    assert dim.score == 0
    assert "negative equity" in dim.detail.lower()


def test_low_debt_still_scores_full_debt_points():
    # Regression: the good path must survive the fix.
    dim = _score_capital_stewardship(_base_metrics(debt_to_equity=0.2))
    assert dim.score == 35  # (1.5-0.2)/1.2*35 clamped to 35; fcf/ic zero


def test_negative_equity_scores_below_low_debt():
    none_dim = _score_capital_stewardship(_base_metrics(debt_to_equity=None))
    good_dim = _score_capital_stewardship(_base_metrics(debt_to_equity=0.2))
    assert none_dim.score < good_dim.score


def test_none_interest_coverage_scores_zero_ic_points():
    # D/E excellent (35), IC None → 0; total 35 proves IC contributed nothing.
    dim = _score_capital_stewardship(_base_metrics(debt_to_equity=0.2, interest_coverage=None))
    assert dim.score == 35
    assert "ic n/a" in dim.detail.lower()
