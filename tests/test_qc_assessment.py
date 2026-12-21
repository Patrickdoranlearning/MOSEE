"""
Tests for MOSEE/qc_assessment.py and its effect on the QC score.

The reserved 10 points exist to make the ">80 out of 100" band mean that the
investigation actually happened. So the load-bearing tests here are the ones
that REFUSE: short answers, missing answers, stale judgements, and judgements
written about a materially different situation.
"""

import os
import sys
from datetime import date

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from MOSEE.qc_assessment import (  # noqa: E402
    ASSESSMENT_QUESTIONS,
    ASSESSMENT_VALID_MONTHS,
    DRAWDOWN_DRIFT_TOLERANCE,
    MIN_ANSWER_CHARS,
    NARRATIVE_MAX_POINTS,
    NarrativeAssessment,
    assessment_from_row,
    evaluate_assessment,
    validate_assessment,
)
from MOSEE.scoring.quality_capitulation import calculate_quality_capitulation  # noqa: E402
from tests.test_quality_capitulation import _metrics  # noqa: E402


_GOOD = "x" * (MIN_ANSWER_CHARS + 10)


def _assessment(verdict="TEMPORARY", conviction="HIGH", answers=None,
                assessed_at=None, drawdown=None):
    return NarrativeAssessment(
        ticker="TEST",
        verdict=verdict,
        conviction=conviction,
        answers=answers if answers is not None else {q["key"]: _GOOD for q in ASSESSMENT_QUESTIONS},
        assessed_at=assessed_at or date.today().isoformat(),
        author="patrick",
        drawdown_at_assessment=drawdown,
    )


# --- validation: the work has to have happened ----------------------------

def test_no_assessment_is_not_an_assessment():
    assert validate_assessment(None) == ["no assessment recorded"]
    r = evaluate_assessment(None)
    assert r.points is None and r.applied is False


def test_every_question_must_be_answered():
    for q in ASSESSMENT_QUESTIONS:
        answers = {other["key"]: _GOOD for other in ASSESSMENT_QUESTIONS if other["key"] != q["key"]}
        problems = validate_assessment(_assessment(answers=answers))
        assert any(f"stage {q['stage']} unanswered" in p for p in problems), problems


def test_one_word_answers_are_rejected():
    answers = {q["key"]: "temporary" for q in ASSESSMENT_QUESTIONS}
    problems = validate_assessment(_assessment(answers=answers))
    assert len(problems) == 3
    assert all("too short" in p for p in problems)
    assert evaluate_assessment(_assessment(answers=answers)).points is None


def test_invalid_verdict_or_conviction_rejected():
    assert any("verdict must be" in p for p in validate_assessment(_assessment(verdict="MAYBE")))
    assert any("conviction must be" in p for p in validate_assessment(_assessment(conviction="SURE")))


def test_a_complete_assessment_validates():
    assert validate_assessment(_assessment()) == []


# --- scoring ---------------------------------------------------------------

def test_temporary_high_conviction_earns_the_full_ten():
    r = evaluate_assessment(_assessment("TEMPORARY", "HIGH"))
    assert r.points == NARRATIVE_MAX_POINTS
    assert r.applied is True and r.rejected is False


def test_uncertain_is_worth_less_than_half():
    r = evaluate_assessment(_assessment("UNCERTAIN", "HIGH"))
    assert r.applied is True
    assert r.points < NARRATIVE_MAX_POINTS / 2, (
        '"I do not know yet" is honest, and it should not pay like a reasoned case')


def test_permanent_scores_zero_and_rejects():
    r = evaluate_assessment(_assessment("PERMANENT", "HIGH"))
    assert r.points == 0.0
    assert r.rejected is True


def test_conviction_orders_the_points():
    hi = evaluate_assessment(_assessment("TEMPORARY", "HIGH")).points
    med = evaluate_assessment(_assessment("TEMPORARY", "MEDIUM")).points
    lo = evaluate_assessment(_assessment("TEMPORARY", "LOW")).points
    assert hi > med > lo > 0


# --- staleness: a judgement is not permanent ------------------------------

def test_expired_assessment_earns_nothing():
    old = date.today().replace(year=date.today().year - 2).isoformat()
    r = evaluate_assessment(_assessment(assessed_at=old))
    assert r.points is None
    assert r.stale is True
    assert any("months ago" in p for p in r.problems)


def test_assessment_just_inside_the_window_still_counts():
    today = date(2026, 8, 31)
    recent = date(2026, 1, 31).isoformat()   # 7 months
    r = evaluate_assessment(_assessment(assessed_at=recent), today=today)
    assert r.applied is True
    assert ASSESSMENT_VALID_MONTHS > 7


def test_undated_assessment_earns_nothing():
    a = _assessment()
    a.assessed_at = None
    assert evaluate_assessment(a).points is None


def test_situation_drift_invalidates_the_thesis():
    """A thesis written at -55% is not a thesis about the same company at -80%."""
    a = _assessment(drawdown=0.55)
    r = evaluate_assessment(a, current_drawdown=0.80)
    assert r.points is None
    assert r.stale is True
    assert any("drawdown has moved" in p for p in r.problems)


def test_small_drift_is_tolerated():
    a = _assessment(drawdown=0.55)
    r = evaluate_assessment(a, current_drawdown=0.55 + DRAWDOWN_DRIFT_TOLERANCE / 2)
    assert r.applied is True


# --- round-tripping from a DB row -----------------------------------------

def test_assessment_from_row_is_none_safe():
    assert assessment_from_row(None) is None
    assert assessment_from_row({}) is None
    assert assessment_from_row({"ticker": "X"}) is not None


def test_assessment_from_row_handles_a_date_object():
    a = assessment_from_row({
        "ticker": "X", "verdict": "TEMPORARY", "conviction": "HIGH",
        "answers": {q["key"]: _GOOD for q in ASSESSMENT_QUESTIONS},
        "assessed_at": date(2026, 5, 4),
    })
    assert a is not None and a.assessed_at == "2026-05-04"


# --- effect on the QC score ------------------------------------------------

def test_qc_total_is_none_without_an_assessment():
    r = calculate_quality_capitulation(_metrics())
    assert r.qc_total is None
    assert r.to_dict()["narrative_leg"]["assessed"] is False


def test_qc_total_unlocks_with_a_valid_assessment():
    m = _metrics()
    mech = calculate_quality_capitulation(m)
    assert mech.qc_mechanical is not None
    scored = calculate_quality_capitulation(
        m, assessment=_assessment("TEMPORARY", "HIGH",
                                  drawdown=mech.capitulation["drawdown_from_high"]))
    assert scored.qc_total == pytest.approx(scored.qc_mechanical + NARRATIVE_MAX_POINTS)
    assert scored.to_dict()["narrative_leg"]["assessed"] is True


def test_qc_mechanical_is_unchanged_by_the_assessment():
    """The narrative leg ADDS. It must never move the mechanical 90."""
    m = _metrics()
    without = calculate_quality_capitulation(m)
    with_ = calculate_quality_capitulation(
        m, assessment=_assessment(drawdown=without.capitulation["drawdown_from_high"]))
    assert with_.qc_mechanical == pytest.approx(without.qc_mechanical)
    assert with_.qc_low == pytest.approx(without.qc_low)


def test_permanent_assessment_rejects_a_good_mechanical_score():
    m = _metrics()
    base = calculate_quality_capitulation(m)
    r = calculate_quality_capitulation(
        m, assessment=_assessment("PERMANENT", "HIGH",
                                  drawdown=base.capitulation["drawdown_from_high"]))
    assert r.qc_status == "excluded"
    assert r.qc_band == "Reject"
    assert any("PERMANENT" in e for e in r.exclusions)


def test_stale_assessment_leaves_qc_total_none():
    m = _metrics()
    old = date.today().replace(year=date.today().year - 3).isoformat()
    r = calculate_quality_capitulation(m, assessment=_assessment(assessed_at=old))
    assert r.qc_total is None
    assert r.to_dict()["narrative_leg"]["stale"] is True


def test_short_answers_cannot_unlock_a_hundred_point_score():
    """The whole point of the validation: the band must mean the work happened."""
    m = _metrics()
    lazy = _assessment(answers={q["key"]: "temporary" for q in ASSESSMENT_QUESTIONS})
    r = calculate_quality_capitulation(m, assessment=lazy)
    assert r.qc_total is None
    assert r.to_dict()["narrative_leg"]["problems"]
