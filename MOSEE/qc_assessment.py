"""
MOSEE Quality Capitulation — the narrative assessment.

THE POINT OF THIS MODULE
    The Quality Capitulation screen scores 90 points mechanically and reserves
    10: whether the company's trouble is TEMPORARY operating distress or the
    PERMANENT destruction of its earning power. That distinction is the whole
    strategy, not a tenth of it, and it is the one part a model cannot do better
    than a patient owner — the edge comes from being able to wait five years,
    having no client to explain a drawdown to, and not being marked to market in
    December.

    So the reserved points are not computed. They are EARNED by a person writing
    down what they believe and why. This module validates that the work actually
    happened and converts it into the final 10 points.

WHAT MAKES AN ASSESSMENT REAL
    Three questions, all of which must be answered substantively:

      1. "The shares collapsed because ___"           (Stage 3)
         If the reason cannot be named, there is nothing to evaluate yet.
      2. Is the problem temporary or permanent, and what is the evidence?
         (Stage 4 — the judgment itself)
      3. "How do I lose 50% permanently from here?"   (Stage 7)
         The inversion. If the paths to permanent loss are plausible, the
         margin of safety is smaller than the price suggests.

    A verdict of PERMANENT scores zero points AND rejects the candidate — the
    owner has concluded the earning power is gone, which is a stronger statement
    than any mechanical leg can make.

WHY ASSESSMENTS EXPIRE
    A judgment written 18 months ago about a situation that has since moved is
    not evidence, it is a memory. Two staleness rules, both of which return
    qc_total to None until the assessment is refreshed:

      TIME       — older than ASSESSMENT_VALID_MONTHS.
      SITUATION  — the drawdown has moved materially since it was written. A
                   thesis formed at -55% is not a thesis about the same company
                   at -80%; something happened in between and it deserves a
                   fresh look.

    This is the same honesty rule the rest of the engine follows: stale inputs
    read as unknown, never as still-true.
"""

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Dict, List, Optional
import math


# The three questions, in the order they must be answered.
ASSESSMENT_QUESTIONS = (
    {
        "key": "collapse_reason",
        "stage": 3,
        "prompt": "The shares collapsed because…",
        "help": ("Name the specific thing investors are afraid of. If you cannot state it in "
                 "one sentence, you are not ready to judge whether it is temporary."),
    },
    {
        "key": "temporary_case",
        "stage": 4,
        "prompt": "Is that problem temporary or permanent — and what is your evidence?",
        "help": ("Regulation that lowers profit in one market is temporary; regulation that "
                 "destroys the economic model is not. AI that reduces some labour is "
                 "temporary; AI that removes demand for the product is not."),
    },
    {
        "key": "permanent_loss_paths",
        "stage": 7,
        "prompt": "How do I lose 50% permanently from here?",
        "help": ("List the scenarios. If permanent loss needs bankruptcy, huge dilution or "
                 "the brand being destroyed — and those look improbable — the margin of "
                 "safety is real. If the paths are easy to write, it is not."),
    },
)

# An answer shorter than this is not an answer. The bar is deliberately low in
# characters and absolute in intent: it exists to stop "n/a", "temporary", "ok"
# from unlocking a 100-point score.
MIN_ANSWER_CHARS = 40

VERDICT_TEMPORARY = "TEMPORARY"
VERDICT_UNCERTAIN = "UNCERTAIN"
VERDICT_PERMANENT = "PERMANENT"
VALID_VERDICTS = (VERDICT_TEMPORARY, VERDICT_UNCERTAIN, VERDICT_PERMANENT)

CONVICTION_LEVELS = ("HIGH", "MEDIUM", "LOW")

NARRATIVE_MAX_POINTS = 10.0

# Points by (verdict, conviction). UNCERTAIN deliberately tops out below half:
# "I do not know yet" is an honest answer, and it should not be worth nearly as
# much as a reasoned case. PERMANENT is zero and also rejects.
_POINTS = {
    (VERDICT_TEMPORARY, "HIGH"): 10.0,
    (VERDICT_TEMPORARY, "MEDIUM"): 7.5,
    (VERDICT_TEMPORARY, "LOW"): 5.0,
    (VERDICT_UNCERTAIN, "HIGH"): 4.0,
    (VERDICT_UNCERTAIN, "MEDIUM"): 3.0,
    (VERDICT_UNCERTAIN, "LOW"): 2.0,
    (VERDICT_PERMANENT, "HIGH"): 0.0,
    (VERDICT_PERMANENT, "MEDIUM"): 0.0,
    (VERDICT_PERMANENT, "LOW"): 0.0,
}

# Staleness.
ASSESSMENT_VALID_MONTHS = 12
# How far the drawdown may move before the situation is judged to have changed.
DRAWDOWN_DRIFT_TOLERANCE = 0.15


@dataclass
class NarrativeAssessment:
    """A dated, human-written judgment on temporary vs permanent impairment."""
    ticker: str
    verdict: str
    conviction: str
    answers: Dict[str, str] = field(default_factory=dict)
    assessed_at: Optional[str] = None          # ISO date
    author: Optional[str] = None
    drawdown_at_assessment: Optional[float] = None
    qc_mechanical_at_assessment: Optional[float] = None
    notes: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "ticker": self.ticker,
            "verdict": self.verdict,
            "conviction": self.conviction,
            "answers": dict(self.answers),
            "assessed_at": self.assessed_at,
            "author": self.author,
            "drawdown_at_assessment": self.drawdown_at_assessment,
            "qc_mechanical_at_assessment": self.qc_mechanical_at_assessment,
            "notes": self.notes,
        }


@dataclass
class AssessmentResult:
    """What the assessment is worth, and why it might be worth nothing."""
    points: Optional[float] = None       # None => qc_total stays None
    applied: bool = False
    rejected: bool = False               # verdict PERMANENT
    stale: bool = False
    problems: List[str] = field(default_factory=list)
    detail: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "points": self.points,
            "applied": self.applied,
            "rejected": self.rejected,
            "stale": self.stale,
            "problems": list(self.problems),
            "detail": self.detail,
        }


def _finite(v) -> bool:
    if v is None or isinstance(v, bool):
        return False
    try:
        return math.isfinite(float(v))
    except (TypeError, ValueError):
        return False


def _months_since(iso_date: Optional[str], today: Optional[date] = None) -> Optional[int]:
    if not iso_date:
        return None
    try:
        d = datetime.strptime(str(iso_date)[:10], "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None
    t = today or date.today()
    return (t.year - d.year) * 12 + (t.month - d.month)


def validate_assessment(assessment: Optional[NarrativeAssessment]) -> List[str]:
    """
    Return the reasons this assessment cannot be accepted. Empty list == valid.

    Validation is not bureaucracy here: it is the mechanism that stops the
    ">80 out of 100" band being reached without the investigation happening.
    """
    problems: List[str] = []
    if assessment is None:
        return ["no assessment recorded"]

    if assessment.verdict not in VALID_VERDICTS:
        problems.append(
            f"verdict must be one of {', '.join(VALID_VERDICTS)} (got {assessment.verdict!r})")
    if assessment.conviction not in CONVICTION_LEVELS:
        problems.append(
            f"conviction must be one of {', '.join(CONVICTION_LEVELS)} (got {assessment.conviction!r})")

    answers = assessment.answers or {}
    for q in ASSESSMENT_QUESTIONS:
        text = (answers.get(q["key"]) or "").strip()
        if not text:
            problems.append(f"stage {q['stage']} unanswered: “{q['prompt']}”")
        elif len(text) < MIN_ANSWER_CHARS:
            problems.append(
                f"stage {q['stage']} answer is too short to be a judgment "
                f"({len(text)} characters; at least {MIN_ANSWER_CHARS} expected)")
    return problems


def evaluate_assessment(
    assessment: Optional[NarrativeAssessment],
    current_drawdown: Optional[float] = None,
    today: Optional[date] = None,
) -> AssessmentResult:
    """
    Decide what a recorded assessment is worth against the CURRENT situation.

    Returns points in [0, 10] when the assessment is valid and still current;
    otherwise points is None and qc_total must stay None.
    """
    result = AssessmentResult()
    problems = validate_assessment(assessment)
    if problems:
        result.problems = problems
        result.detail = "no valid assessment — the reserved points stay unearned"
        return result

    assert assessment is not None  # validated above

    # --- staleness: time ---
    age_months = _months_since(assessment.assessed_at, today)
    if age_months is None:
        result.problems.append("assessment has no date, so its currency cannot be judged")
        result.detail = "undated assessment"
        return result
    if age_months >= ASSESSMENT_VALID_MONTHS:
        result.stale = True
        result.problems.append(
            f"written {age_months} months ago (valid for {ASSESSMENT_VALID_MONTHS}) — "
            f"a judgment this old is a memory, not evidence")
        result.detail = "assessment expired"
        return result

    # --- staleness: situation ---
    # A thesis formed at -55% is not a thesis about the same company at -80%.
    if _finite(current_drawdown) and _finite(assessment.drawdown_at_assessment):
        drift = abs(float(current_drawdown) - float(assessment.drawdown_at_assessment))
        if drift > DRAWDOWN_DRIFT_TOLERANCE:
            result.stale = True
            result.problems.append(
                f"the drawdown has moved {drift:.0%} since this was written "
                f"({float(assessment.drawdown_at_assessment):.0%} → {float(current_drawdown):.0%}) — "
                f"something happened in between and it deserves a fresh look")
            result.detail = "situation has moved since the assessment"
            return result

    points = _POINTS.get((assessment.verdict, assessment.conviction))
    if points is None:
        result.problems.append("unscoreable verdict/conviction combination")
        return result

    result.points = points
    result.applied = True
    if assessment.verdict == VERDICT_PERMANENT:
        result.rejected = True
        result.detail = (
            "assessed as PERMANENT impairment — the owner has concluded the earning power "
            "is gone, which outranks any mechanical leg")
    else:
        result.detail = (
            f"{assessment.verdict.lower()} impairment, {assessment.conviction.lower()} conviction "
            f"— {points:.1f} of {NARRATIVE_MAX_POINTS:.0f} narrative points, "
            f"assessed {age_months} month(s) ago")
    return result


def assessment_from_row(row: Optional[Dict[str, Any]]) -> Optional[NarrativeAssessment]:
    """Build a NarrativeAssessment from a DB row (or any dict-like). None-safe."""
    if not isinstance(row, dict) or not row.get("ticker"):
        return None
    answers = row.get("answers")
    if not isinstance(answers, dict):
        answers = {}
    assessed = row.get("assessed_at")
    if hasattr(assessed, "isoformat"):
        assessed = assessed.isoformat()
    return NarrativeAssessment(
        ticker=str(row.get("ticker")),
        verdict=str(row.get("verdict") or ""),
        conviction=str(row.get("conviction") or ""),
        answers={str(k): str(v) for k, v in answers.items()},
        assessed_at=str(assessed)[:10] if assessed else None,
        author=row.get("author"),
        drawdown_at_assessment=row.get("drawdown_at_assessment"),
        qc_mechanical_at_assessment=row.get("qc_mechanical_at_assessment"),
        notes=row.get("notes"),
    )
