"""
MOSEE Quality Capitulation — price–fundamentals divergence screen.

Find established businesses whose SHARE PRICE has fallen far more than their
THROUGH-CYCLE EARNING POWER has. Not "cheap stocks"; not "high yielders". The
target is the gap between what the market is pricing and what the business can
normally earn.

WHAT THIS IS NOT
    It is not a verdict. `_determine_verdict` is untouched and QC never enters it.
    A screen produces candidates for investigation; a verdict is a decision. This
    score has never been validated against a single realised outcome and must not
    be allowed to move one.

SCORE SHAPE
    qc_mechanical  0-90, always computable when the data allows.
    qc_total       0-100, ONLY once a human has supplied the temporary-vs-permanent
                   judgment. Until then it is None.

    The reserved 10 points are the whole strategy, not a tenth of it: distinguishing
    temporary operating distress from destruction of earning power. Manufacturing
    that from margin slopes would fabricate exactly the judgment the edge consists
    of, so the screen refuses. A ">80/100 warrants serious investigation" band is
    therefore reachable only after the investigation has actually happened.

    Legs are reported as an INTERVAL [qc_low, qc_mid, qc_high], recomputed at the
    conservative / median normalisation. The screen SORTS ON qc_low, which is the
    correct ranking for an owner who never sells: rank by the branch you cannot
    exit from. This also means a wide-dispersion estimate sorts itself down without
    any hand-tuned confidence threshold.

SOLVENCY IS A MULTIPLIER, NOT A LEG
    An additive score asserts its legs are substitutes — that business quality can
    compensate for solvency risk. It cannot: if the company recapitalises, the
    quality accrues to the new shareholders. So the additive total is multiplied by
    a `survival_factor` in [0, 1] that is 1.0 in the safe region and falls to 0 in
    the dangerous one. Smooth penalty where it should be smooth, hard exclusion
    where it should be hard, no cliff at an arbitrary threshold.

THE QUALITY LEG READS AN HONESTY FLAG, NOT JUST A SCORE
    business_quality.py is price-free but NOT distress-free: several of its
    dimensions read the trough itself (margin trend, growth durability, earnings
    CV), and three of them fall back to a neutral 50 with has_data=False when
    history is short — which is this screen's own target population. Scoring the
    raw total would hand ~12 of 25 points to a company on the strength of absent
    data. QC therefore scores over the dimensions that actually HAVE data and
    publishes the denominator. business_quality.py itself is not touched: its
    price-free contract is registry-protected and this module only reads it.

CURRENCY
    Every ratio here is formed from same-space quantities. Price-derived inputs
    arrive pre-computed from MOSEE/capitulation.py, which owns the currency
    contract. Nothing in this module performs an FX conversion.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
import math

from MOSEE.capitulation import calculate_capitulation_metrics
from MOSEE.constants import LOW_INFLATION_CURRENCIES
from MOSEE.sectors import outside_model
from MOSEE.qc_assessment import (
    NarrativeAssessment,
    evaluate_assessment,
)
from MOSEE.fundamental_analysis.normalized_earnings import (
    calculate_normalized_earnings,
)


# ---------------------------------------------------------------------------
# Constants. EVERY value here is either a council provenance line or an explicit
# planner's prior. None of them was tuned toward the motivating examples — a
# parameter chosen because it flatters Edenred/Diageo/Teleperformance/Pernod is
# fitted to four survivors whose lookalike failures were never recorded.
# ---------------------------------------------------------------------------

# Leg weights, summing to exactly 90. The remaining 10 are the narrative reserve.
LEG_WEIGHTS: Dict[str, float] = {
    "business_quality": 25.0,       # unchanged — genuinely independent, decently measured
    "valuation": 18.0,              # was 25: correlated with capitulation, and denominated
                                    # in the least precisely measured quantity in the system
    "price_capitulation": 12.0,     # was 15: a fallen price is an entry ticket, not a virtue
    "fundamental_resilience": 15.0, # unchanged — the actual signal
    "balance_sheet": 20.0,          # was 10: highest-precision input, and the mechanism by
                                    # which a temporary problem becomes a permanent loss
}
assert abs(sum(LEG_WEIGHTS.values()) - 90.0) < 1e-9, "QC leg weights must sum to 90"

NARRATIVE_RESERVE_POINTS = 10.0

# --- drawdown band (a plateau, not a peak) ---------------------------------
# No evidence justifies a maximum at any particular depth, so a peak would assert
# precision we do not have; a flat band asserts only "somewhere in here". Beyond
# ~75% a public market containing analysts, creditors and a board has spent months
# failing to find anyone willing to own the shares, and the prior that they
# collectively know something shifts hard.
_DRAWDOWN_ENTRY = 0.30      # below this there is no discount to pay for being wrong
_DRAWDOWN_PLATEAU_START = 0.50
_DRAWDOWN_PLATEAU_END = 0.70
_DRAWDOWN_ZERO_AT = 0.85    # decays to zero here — information, not opportunity

# Time since peak. A 60% fall three months old is a panic; one flat for three
# years is a consensus, and consensus is usually right about the boring things.
_MONTHS_SINCE_PEAK_IDEAL_MIN = 6
_MONTHS_SINCE_PEAK_IDEAL_MAX = 24
_MONTHS_SINCE_PEAK_STALE = 60

# --- solvency (hard exclusions) --------------------------------------------
# Interest is contractual and paid in cash THIS year; through-cycle earnings do
# not pay this quarter's coupon. This test is NEVER computed on normalised
# earnings.
_MIN_INTEREST_COVERAGE = 1.5
_MIN_EBIT_TO_DEBT = 0.25
# Dual gate. A creditor writes covenants on current EBITDA, so testing leverage
# only on the normalised figure means an optimistic normalisation makes a company
# look cheaper AND safer from the same error in the same direction.
_MAX_NET_DEBT_TO_CURRENT_EBITDA = 5.0
_MAX_NET_DEBT_TO_NORMALISED_EBITDA = 3.5
# Full marks at or below this; degrading above it.
_COMFORTABLE_LEVERAGE = 3.0
# Cash runway, in quarters, when free cash flow is negative.
_MIN_CASH_RUNWAY_QUARTERS = 6

# --- red flags --------------------------------------------------------------
# A 7x P/E is expensive if profits are temporarily double their normal level.
_PEAK_EARNINGS_RATIO = 1.5
_CHRONIC_DILUTION_YEARS = 3

# Minimum assessable points before a score earns a band and a place in the screen.
# The published denominator is not enough on its own: a ticker evidenced on only a
# third of the legs can ace that third, be rescaled to 90, and sort ABOVE a fully
# evidenced candidate. Coverage has to gate the band, not merely annotate it.
_MIN_POINTS_POSSIBLE_FOR_BAND = 60.0

# --- valuation attractiveness anchors (planner's priors, unvalidated) -------
_ATTRACTIVE_NORMALISED_PE = 10.0
_ATTRACTIVE_FCF_YIELD = 0.06
_ATTRACTIVE_EV_EBIT = 12.0
_ATTRACTIVE_HISTORIC_DISCOUNT = 0.30

QC_METHODOLOGY_VERSION = "qc-v1"


@dataclass
class QCLeg:
    """One scored leg. `points_possible` is what was actually assessable."""
    name: str
    points: float
    points_possible: float
    detail: str
    sub_legs: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "points": round(self.points, 2),
            "points_possible": round(self.points_possible, 2),
            "detail": self.detail,
            "sub_legs": self.sub_legs,
        }


@dataclass
class QualityCapitulationScore:
    """The complete QC read. None means unknown — never a zero standing in for one."""
    qc_mechanical: Optional[float] = None      # 0-90, at the median normalisation
    qc_low: Optional[float] = None             # at the conservative normalisation
    qc_high: Optional[float] = None
    qc_total: Optional[float] = None           # 0-100, only with the narrative leg
    qc_status: str = "not_assessed"            # scored | excluded | insufficient_data
    qc_band: Optional[str] = None              # Candidate | Watch | Reject

    legs: List[QCLeg] = field(default_factory=list)
    points_assessed: float = 0.0
    points_possible: float = 0.0

    survival_factor: float = 1.0
    red_flags: List[str] = field(default_factory=list)
    exclusions: List[str] = field(default_factory=list)
    structural_decline_evidence: List[str] = field(default_factory=list)

    normalisation: Dict[str, Any] = field(default_factory=dict)
    capitulation: Dict[str, Any] = field(default_factory=dict)
    narrative: Dict[str, Any] = field(default_factory=dict)
    reason: Optional[str] = None
    methodology_version: str = QC_METHODOLOGY_VERSION
    notes: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "qc_mechanical": round(self.qc_mechanical, 1) if self.qc_mechanical is not None else None,
            "qc_low": round(self.qc_low, 1) if self.qc_low is not None else None,
            "qc_high": round(self.qc_high, 1) if self.qc_high is not None else None,
            "qc_total": self.qc_total,
            "qc_status": self.qc_status,
            "qc_band": self.qc_band,
            "legs": [leg.to_dict() for leg in self.legs],
            "points_assessed": round(self.points_assessed, 2),
            "points_possible": round(self.points_possible, 2),
            "survival_factor": round(self.survival_factor, 3),
            "red_flags": list(self.red_flags),
            "exclusions": list(self.exclusions),
            "structural_decline_evidence": list(self.structural_decline_evidence),
            "normalisation": self.normalisation,
            "capitulation": self.capitulation,
            "reason": self.reason,
            "methodology_version": self.methodology_version,
            "narrative_leg": {
                "points_reserved": NARRATIVE_RESERVE_POINTS,
                "points_awarded": self.narrative.get("points"),
                "assessed": bool(self.narrative.get("applied")),
                "stale": bool(self.narrative.get("stale")),
                "problems": self.narrative.get("problems", []),
                "detail": self.narrative.get("detail", ""),
                "note": ("Temporary vs permanent impairment is the judgment this "
                         "strategy consists of. It is never scored mechanically; "
                         "qc_total stays null until a person writes it down."),
            },
            "notes": list(self.notes),
        }


# --- helpers ----------------------------------------------------------------

def _finite(v) -> bool:
    if v is None or isinstance(v, bool):
        return False
    try:
        f = float(v)
    except (TypeError, ValueError):
        return False
    return math.isfinite(f)


def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


def _ramp(value: float, zero_at: float, full_at: float) -> float:
    """Linear 0->1 between two anchors, in either direction."""
    if zero_at == full_at:
        return 0.0
    return _clamp((value - zero_at) / (full_at - zero_at))


def _current_history(statement, field, flags=None):
    """Do not label the last observed year as current after a gap."""
    rows = statement.get(field)
    year = statement.get("latest_year")
    if year is not None and not any(isinstance(r, dict) and r.get("year") == year
                                    and _finite(r.get("value")) for r in (rows or [])):
        if flags is not None:
            flags.append(f"{field.replace('_', ' ')} not tested: current figure missing")
        return []
    return _yearly_values(rows)


def _yearly_values(rows) -> List[float]:
    """
    Ascending-by-year values. The sort is defensive, not decorative: every caller
    here indexes positionally (rev[0] vs rev[-1], gm[-2:], shares[-5:]), so an
    unsorted input would INVERT the structural-decline test rather than fail it.
    """
    pairs = []
    if isinstance(rows, (list, tuple)):
        for r in rows:
            if isinstance(r, dict) and _finite(r.get("value")) and r.get("year") is not None:
                try:
                    pairs.append((int(r["year"]), float(r["value"])))
                except (TypeError, ValueError):
                    continue
    pairs.sort(key=lambda p: p[0])
    return [v for _, v in pairs]


# --- the drawdown shape -----------------------------------------------------

def drawdown_score(drawdown: Optional[float]) -> Optional[float]:
    """
    Plateau in [0, 1]. Rises from the entry threshold to the plateau, flat across
    the band where a de-rating of an intact business plausibly lives, then decays
    to zero at the depth where the market is more likely telling you something
    than offering you something.
    """
    if not _finite(drawdown):
        return None
    d = float(drawdown)
    if d < _DRAWDOWN_ENTRY:
        return 0.0
    if d < _DRAWDOWN_PLATEAU_START:
        return _ramp(d, _DRAWDOWN_ENTRY, _DRAWDOWN_PLATEAU_START)
    if d <= _DRAWDOWN_PLATEAU_END:
        return 1.0
    return 1.0 - _ramp(d, _DRAWDOWN_PLATEAU_END, _DRAWDOWN_ZERO_AT)


def _inferred_cover(inputs: Dict[str, Any], total_debt: Optional[float]) -> Dict[str, Any]:
    """Verdict only. An explicit missing expense is distinct from an absent input."""
    year = inputs.get("income_year")
    ebit = inputs.get("ebit")
    gains = inputs.get("ebit_gains_latest")
    if ("interest_expense" not in inputs or inputs["interest_expense"] is not None
            or not _finite(total_debt) or float(total_debt) <= 0
            or not _finite(year) or float(year) <= 0 or year != inputs.get("balance_year")
            or inputs.get("original_reporting_currency") not in LOW_INFLATION_CURRENCIES
            or outside_model(inputs) or not _finite(ebit) or not _finite(gains) or float(gains) < 0):
        return {}

    operating = inputs.get("operating_income")
    cautious = min(float(ebit), float(operating)) if _finite(operating) else float(ebit)
    cautious -= float(gains)
    prior = inputs.get("prior_debt")
    debt = max(float(total_debt), float(prior)) if _finite(prior) else float(total_debt)
    if cautious <= 0 or cautious < _MIN_EBIT_TO_DEBT * debt:
        return {}
    # The stress rate is the 25% boundary divided by 1.5, never a reported coupon.
    return dict(interest_cover_basis="inferred", interest_cover_ebit=cautious,
                interest_cover_debt=debt, interest_cover_prior_debt_missing=not _finite(prior),
                interest_cover_rate=_MIN_EBIT_TO_DEBT / _MIN_INTEREST_COVERAGE)


def survival_checks(*, net_debt=None, cash_latest=None, liquid_assets=None, prepaid=None,
                    prepaid_ceiling=None, **inputs):
    """Report each constraint independently. Only the consumer decides how to handle unknowns.

    Money customers paid in advance is not the company's own cash. A check that passes with
    that cash and not without it reads "unknown", which blocks a buy. It never reads "fail",
    because a failed check can be a reason to sell and nothing got worse. `prepaid` is a
    reported figure, `prepaid_ceiling` the most it could be. The figures saved beside the
    results are as reported, with all the cash in.
    """
    def result(debt, cash=cash_latest):
        return _survival_checks(net_debt=debt, cash_latest=cash, **inputs)

    amount = prepaid if prepaid is not None else prepaid_ceiling
    if not (_finite(amount) and amount > 0 and _finite(liquid_assets) and liquid_assets > 0):
        return result(net_debt)
    taken = min(float(amount), float(liquid_assets))
    own = net_debt + taken if _finite(net_debt) else net_debt
    if _finite(own) and abs(own) < 1e-9 * liquid_assets:
        own = 0.  # currency conversion leaves crumbs, and a crumb of debt is not debt
    without = result(own,
                     min(cash_latest, liquid_assets - taken) if _finite(cash_latest) else cash_latest)
    reported = result(net_debt)
    doubtful = [name for name, status in reported["checks"].items()
                if status == "pass" and without["checks"][name] != "pass"]
    for name in doubtful:
        reported["checks"][name] = "unknown"
    if "normal leverage" in doubtful:
        reported.pop("normal_leverage_basis", None)
    reported["overall"] = next(s for s in ("fail", "unknown", "pass") if s in reported["checks"].values())
    reported["customers_money"] = dict(amount=taken, basis="reported" if prepaid is not None else "ceiling",
                                       doubtful=doubtful)
    return reported


def _survival_checks(*, interest_coverage=None, total_debt=None, net_debt=None,
                     current_ebitda=None, normal_ebitda=None, fcf_latest=None, cash_latest=None,
                     interest_inputs=None, is_unmodeled_financial=False):
    def test(value, condition):
        if not _finite(value):
            return "unknown"
        return "pass" if condition(float(value)) else "fail"

    def leverage(ebitda):
        if _finite(net_debt) and _finite(ebitda) and ebitda > 0:
            return float(net_debt / ebitda)

    current = leverage(current_ebitda)
    normal = leverage(normal_ebitda)
    runway = None
    if _finite(fcf_latest) and fcf_latest < 0 and _finite(cash_latest):
        runway = float(cash_latest) / (abs(float(fcf_latest)) / 4)
    checks = {
        "interest cover": "pass" if _finite(total_debt) and total_debt == 0 else
        test(interest_coverage, lambda x: x >= _MIN_INTEREST_COVERAGE),
        "current leverage": test(current, lambda x: x <= _MAX_NET_DEBT_TO_CURRENT_EBITDA),
        "normal leverage": test(normal, lambda x: x <= _MAX_NET_DEBT_TO_NORMALISED_EBITDA),
        "cash runway": "pass" if _finite(fcf_latest) and fcf_latest >= 0 else
        test(runway, lambda x: x >= _MIN_CASH_RUNWAY_QUARTERS),
    }
    # With no net debt, not knowing the average profit is no reason to fail the limit. That
    # includes an average the engine refused to publish, even because it was not positive.
    # A non-positive number passed in stays unknown. A bank's cash is its customers' deposits.
    net_cash = bool(not is_unmodeled_financial and checks["normal leverage"] == "unknown"
                    and not _finite(normal_ebitda) and _finite(net_debt) and float(net_debt) <= 0)
    if net_cash:
        checks["normal leverage"] = "pass"
    inferred = {}
    if interest_inputs and interest_coverage is None and checks["interest cover"] == "unknown":
        inferred = _inferred_cover(interest_inputs, total_debt)
        if inferred:
            checks["interest cover"] = "pass"
    overall = next(s for s in ("fail", "unknown", "pass") if s in checks.values())
    return dict(overall=overall, checks=checks, interest_coverage=interest_coverage,
                total_debt=total_debt, net_debt=net_debt, current_ebitda=current_ebitda,
                normal_ebitda=normal_ebitda, current_leverage=current, normal_leverage=normal,
                fcf_latest=fcf_latest, cash_latest=cash_latest, runway_quarters=runway,
                **({"normal_leverage_basis": "net cash"} if net_cash else {}), **inferred)


def _survival_factor(norm, total_debt, interest_coverage,
                     fcf_latest, cash_latest, exclusions, flags) -> float:
    # Capitulation excludes only observed failures, and retains its continuous penalties.
    result = survival_checks(interest_coverage=interest_coverage, total_debt=total_debt,
                             net_debt=norm.net_debt, current_ebitda=norm.current_ebitda,
                             normal_ebitda=norm.normalized_ebitda, fcf_latest=fcf_latest,
                             cash_latest=cash_latest)
    checks = result["checks"]
    cur_lev, nrm_lev = result["current_leverage"], result["normal_leverage"]
    runway = result["runway_quarters"]
    if checks["interest cover"] == "fail":
        exclusions.append(
            f"interest coverage {float(interest_coverage):.2f}x on CURRENT EBIT is below "
            f"{_MIN_INTEREST_COVERAGE}x — the coupon is contractual and paid in cash now")
        return 0.0
    if checks["current leverage"] == "fail":
        exclusions.append(
            f"net debt / CURRENT EBITDA {cur_lev:.1f}x exceeds "
            f"{_MAX_NET_DEBT_TO_CURRENT_EBITDA}x — covenants are written on current earnings")
        return 0.0
    if checks["normal leverage"] == "fail":
        exclusions.append(
            f"net debt / NORMALISED EBITDA {nrm_lev:.1f}x exceeds "
            f"{_MAX_NET_DEBT_TO_NORMALISED_EBITDA}x — leverage is not serviceable even on recovery")
        return 0.0
    if checks["cash runway"] == "fail":
        exclusions.append(
            f"cash runway {runway:.1f} quarters at the current burn is below "
            f"{_MIN_CASH_RUNWAY_QUARTERS} — an equity raise at the bottom is the "
            f"likely outcome and it lands on existing holders")
        return 0.0

    factor = 1.0
    if runway is not None and runway < _MIN_CASH_RUNWAY_QUARTERS * 2:
        factor *= 0.75
        flags.append(f"cash runway {runway:.1f} quarters — thin")

    # Smooth degradation approaching the gate.
    worst = max([v for v in (cur_lev, nrm_lev) if _finite(v)], default=None)
    if worst is not None and worst > _COMFORTABLE_LEVERAGE:
        headroom = _ramp(worst, _MAX_NET_DEBT_TO_CURRENT_EBITDA, _COMFORTABLE_LEVERAGE)
        factor *= _clamp(0.4 + 0.6 * headroom)

    return _clamp(factor)


# --- the legs ---------------------------------------------------------------

def _leg_business_quality(bq: Optional[Dict[str, Any]]) -> QCLeg:
    """
    25 points from the PRICE-FREE business-quality score, scored over the
    dimensions that actually have data.
    """
    w = LEG_WEIGHTS["business_quality"]
    if not isinstance(bq, dict) or not bq.get("dimensions"):
        return QCLeg("Business quality", 0.0, 0.0,
                     "no price-free business-quality breakdown on this row")

    dims = [d for d in bq["dimensions"] if isinstance(d, dict)]
    evidenced = [d for d in dims if d.get("has_data")]
    if not evidenced:
        return QCLeg("Business quality", 0.0, 0.0,
                     "every business-quality dimension is neutral-50 for lack of data")

    weight_sum = sum(float(d.get("weight", 0)) for d in evidenced)
    if weight_sum <= 0:
        return QCLeg("Business quality", 0.0, 0.0, "dimension weights unusable")

    # Re-normalise over evidenced dimensions only: a company must not collect
    # points for dimensions that scored 50 because the data was absent.
    score = sum(float(d.get("score", 0)) * float(d.get("weight", 0))
                for d in evidenced) / weight_sum
    coverage = weight_sum
    possible = w * coverage
    points = (score / 100.0) * possible
    return QCLeg(
        "Business quality", points, possible,
        f"{score:.0f}/100 across {len(evidenced)} of {len(dims)} dimensions "
        f"({coverage:.0%} of the quality weight evidenced)",
        {"evidenced_dimensions": len(evidenced), "total_dimensions": len(dims),
         "weight_covered": round(coverage, 3), "score_on_evidenced": round(score, 1)},
    )


def _leg_valuation(norm, cap, market_cap, use_conservative: bool) -> QCLeg:
    """
    18 points across four sub-legs. Each scores None when its input is unknown and
    the leg's denominator shrinks accordingly, so a thin ticker cannot collect
    points it never earned.

    EV/EBIT is weighted above P/E: normalised net income compounds the EBIT error
    with an estimated tax rate and an estimated interest charge, so on a levered
    balance sheet the equity multiple is materially more error-prone than the
    enterprise one. Derived from first principles, not fitted.
    """
    w = LEG_WEIGHTS["valuation"]
    sub_weights = {"normalised_pe": 0.25, "fcf_yield": 0.25,
                   "ev_ebit": 0.30, "historic_discount": 0.20}
    scores: Dict[str, Optional[float]] = {}
    values: Dict[str, Any] = {}

    ebit = norm.normalized_ebit_conservative if use_conservative else norm.normalized_ebit
    ni = norm.normalized_net_income
    if use_conservative and _finite(ni) and _finite(norm.normalized_ebit) and norm.normalized_ebit:
        ni = float(ni) * (float(ebit) / float(norm.normalized_ebit)) if _finite(ebit) else None

    # P / normalised earnings
    if _finite(market_cap) and _finite(ni) and float(ni) > 0:
        pe = float(market_cap) / float(ni)
        values["normalised_pe"] = round(pe, 2)
        scores["normalised_pe"] = _clamp(1.0 - _ramp(pe, _ATTRACTIVE_NORMALISED_PE, 25.0))

    # FCF yield on normalised FCF
    fcf = norm.normalized_fcf
    if use_conservative and _finite(fcf) and _finite(norm.normalized_ebit) and norm.normalized_ebit:
        fcf = float(fcf) * (float(ebit) / float(norm.normalized_ebit)) if _finite(ebit) else None
    if _finite(market_cap) and float(market_cap) > 0 and _finite(fcf):
        y = float(fcf) / float(market_cap)
        values["fcf_yield"] = round(y, 4)
        scores["fcf_yield"] = _ramp(y, 0.0, _ATTRACTIVE_FCF_YIELD * 2)

    # EV / normalised EBIT
    if _finite(market_cap) and _finite(ebit) and float(ebit) > 0 and norm.net_debt is not None:
        ev = float(market_cap) + float(norm.net_debt)
        if ev > 0:
            ev_ebit = ev / float(ebit)
            values["ev_ebit"] = round(ev_ebit, 2)
            scores["ev_ebit"] = _clamp(1.0 - _ramp(ev_ebit, _ATTRACTIVE_EV_EBIT, 25.0))

    # Discount to the company's OWN historic multiple
    disc = [d for d in (cap.historic_pe_discount, cap.historic_ev_ebit_discount) if _finite(d)]
    if disc:
        best = max(disc)
        values["historic_discount"] = round(best, 3)
        scores["historic_discount"] = _ramp(best, 0.0, _ATTRACTIVE_HISTORIC_DISCOUNT * 2)

    assessed_weight = sum(sub_weights[k] for k in scores)
    if assessed_weight <= 0:
        return QCLeg("Valuation", 0.0, 0.0,
                     "no valuation sub-leg computable — normalised earnings unavailable",
                     {"values": values})
    possible = w * assessed_weight
    points = sum(scores[k] * sub_weights[k] for k in scores) / assessed_weight * possible
    return QCLeg(
        "Valuation", points, possible,
        f"{len(scores)} of 4 sub-legs assessable ({assessed_weight:.0%} of the leg)",
        {"values": values, "sub_scores": {k: round(v, 3) for k, v in scores.items()}},
    )


def _leg_capitulation(cap, norm) -> QCLeg:
    """
    12 points. Depth is scored on a plateau, and the deep end is policed by the
    EQUITY-VS-ENTERPRISE gap rather than by price alone: if enterprise value fell
    25% while the equity fell 75%, that is the capital structure doing the work,
    not the market repricing the business.
    """
    w = LEG_WEIGHTS["price_capitulation"]
    d_score = drawdown_score(cap.drawdown_from_high)
    if d_score is None:
        return QCLeg("Price capitulation", 0.0, 0.0, "no usable price history")

    parts = {"depth": (d_score, 0.6)}
    values: Dict[str, Any] = {
        "drawdown": round(cap.drawdown_from_high, 3),
        "window_years": cap.window_years,
        "months_since_peak": cap.months_since_peak,
    }

    # Freshness. A stale wreck is a consensus, and there is vastly more of it about
    # than there is fresh dislocation.
    # Freshness only means something once there IS a fall to be fresh about.
    # Without this gate a stock at its all-time high collects freshness points in a
    # leg named "price capitulation", which is the opposite of what it measures.
    m = cap.months_since_peak
    if _finite(m) and d_score > 0:
        m = float(m)
        if m < _MONTHS_SINCE_PEAK_IDEAL_MIN:
            fresh = 0.5                       # still falling; no evidence of a floor
        elif m <= _MONTHS_SINCE_PEAK_IDEAL_MAX:
            fresh = 1.0
        else:
            fresh = 1.0 - _ramp(m, _MONTHS_SINCE_PEAK_IDEAL_MAX, _MONTHS_SINCE_PEAK_STALE)
        parts["freshness"] = (fresh, 0.4)

    weight_sum = sum(wt for _, wt in parts.values())
    raw = sum(sc * wt for sc, wt in parts.values()) / weight_sum
    points = raw * w

    detail = (f"{cap.drawdown_from_high:.0%} below the {cap.window_years}y high"
              if _finite(cap.window_years) else f"{cap.drawdown_from_high:.0%} below the window high")
    return QCLeg("Price capitulation", points, w, detail,
                 {"values": values, "depth_score": round(d_score, 3)})


def _leg_resilience(norm, cap, fs) -> QCLeg:
    """
    15 points: has the BUSINESS held up better than the SHARE PRICE?

    Includes the Earnings Recovery Gap — the strategy's defining metric — and
    capex-to-D&A, which is the only line in the accounts that records management's
    own belief about whether the problem is temporary. A board that thinks this is
    two bad years keeps spending at or above depreciation; a board that knows the
    model is dying harvests, quietly, years before the consensus catches up.
    """
    w = LEG_WEIGHTS["fundamental_resilience"]
    sub_weights = {"recovery_gap": 0.35, "earnings_retention": 0.25,
                   "capex_to_da": 0.20, "gross_margin_retention": 0.20}
    scores: Dict[str, Optional[float]] = {}
    values: Dict[str, Any] = {}

    fs = fs if isinstance(fs, dict) else {}
    inc = fs.get("income_statement") if isinstance(fs.get("income_statement"), dict) else {}
    cf = fs.get("cash_flow") if isinstance(fs.get("cash_flow"), dict) else {}

    # Earnings retention: current EBIT vs normalised EBIT.
    if _finite(norm.current_ebit) and _finite(norm.normalized_ebit) and norm.normalized_ebit > 0:
        retention = float(norm.current_ebit) / float(norm.normalized_ebit)
        values["ebit_retention"] = round(retention, 3)
        scores["earnings_retention"] = _clamp(retention)

        # THE EARNINGS RECOVERY GAP. Equity value has fallen X%, earning power Y%.
        # A large positive gap is the thesis; a negative gap is the reverse and
        # scores zero, never negative points.
        if _finite(cap.equity_value_decline):
            earnings_decline = _clamp(1.0 - retention)
            gap = float(cap.equity_value_decline) - earnings_decline
            values["earnings_recovery_gap"] = round(gap, 3)
            values["equity_value_decline"] = round(float(cap.equity_value_decline), 3)
            values["earning_power_decline"] = round(earnings_decline, 3)
            scores["recovery_gap"] = _ramp(gap, 0.0, 0.50)

    # Capex / D&A — management's revealed belief.
    capex = _current_history(cf, "capex")
    dep = _current_history(cf, "depreciation")
    if capex and dep:
        recent_capex = sum(capex[-2:]) / len(capex[-2:])
        recent_dep = sum(dep[-2:]) / len(dep[-2:])
        if recent_dep > 0:
            ratio = recent_capex / recent_dep
            values["capex_to_da"] = round(ratio, 2)
            scores["capex_to_da"] = _ramp(ratio, 0.5, 1.1)
            if ratio < 1.0:
                values["capex_note"] = (
                    "capex below depreciation — the board is harvesting, not investing")

    # Gross-margin retention: pricing power, which does not come back.
    gm = _current_history(inc, "gross_margin")
    if len(gm) >= 4:
        recent = sum(gm[-2:]) / 2
        earlier = sum(gm[:-2]) / len(gm[:-2])
        if earlier > 0:
            ret = recent / earlier
            values["gross_margin_retention"] = round(ret, 3)
            scores["gross_margin_retention"] = _clamp(_ramp(ret, 0.80, 1.0))

    assessed = sum(sub_weights[k] for k in scores)
    if assessed <= 0:
        return QCLeg("Fundamental resilience", 0.0, 0.0,
                     "no resilience sub-leg computable", {"values": values})
    possible = w * assessed
    points = sum(scores[k] * sub_weights[k] for k in scores) / assessed * possible
    gap_txt = (f"recovery gap {values['earnings_recovery_gap']:+.0%}"
               if "earnings_recovery_gap" in values else "recovery gap unavailable")
    return QCLeg("Fundamental resilience", points, possible, gap_txt,
                 {"values": values, "sub_scores": {k: round(v, 3) for k, v in scores.items()}})


def _leg_balance_sheet(norm) -> QCLeg:
    """
    20 points. The highest-precision input in the system (a reported level, not an
    estimate) and the mechanism by which a temporary problem becomes a permanent
    loss for an owner who cannot sell.

    Leverage is scored on the WORSE of current and normalised, because a creditor
    does not lend against a through-cycle estimate.
    """
    w = LEG_WEIGHTS["balance_sheet"]
    if norm.debt_unknown:
        return QCLeg("Balance sheet", 0.0, 0.0,
                     "debt row absent — leverage UNKNOWN, which is not the same as safe")

    levs = [v for v in (norm.net_debt_to_ebitda, norm.net_debt_to_normalized_ebitda) if _finite(v)]
    if not levs:
        return QCLeg("Balance sheet", 0.0, 0.0,
                     "no EBITDA basis available to measure leverage against")

    worst = max(levs)
    score = 1.0 - _ramp(worst, 0.0, _MAX_NET_DEBT_TO_CURRENT_EBITDA)
    if worst <= 0:
        score = 1.0   # net cash
    detail = f"net debt / EBITDA {worst:.1f}x (worse of current and normalised)"
    if len(levs) == 2:
        detail = (f"net debt / EBITDA {norm.net_debt_to_ebitda:.1f}x current, "
                  f"{norm.net_debt_to_normalized_ebitda:.1f}x normalised — scored on the worse")
    return QCLeg("Balance sheet", score * w, w, detail,
                 {"net_debt": norm.net_debt, "worst_leverage": round(worst, 2),
                  "ebitda_is_proxy": norm.ebitda_is_proxy})


# --- red flags and structural decline ---------------------------------------

def _collect_red_flags(norm, cap, fs, metrics, flags, evidence) -> None:
    fs = fs if isinstance(fs, dict) else {}
    inc = fs.get("income_statement") if isinstance(fs.get("income_statement"), dict) else {}
    cf = fs.get("cash_flow") if isinstance(fs.get("cash_flow"), dict) else {}

    # Peak-earnings inversion: a 7x P/E is expensive if profits are twice normal.
    if (_finite(norm.current_ebit) and _finite(norm.normalized_ebit)
            and norm.normalized_ebit > 0
            and float(norm.current_ebit) > _PEAK_EARNINGS_RATIO * float(norm.normalized_ebit)):
        flags.append(
            f"PEAK EARNINGS: current EBIT is {float(norm.current_ebit)/float(norm.normalized_ebit):.1f}x "
            f"normal — the cheap multiple is a cycle-top artefact, not a discount"
        )

    # Chronic dilution.
    shares = _yearly_values(metrics.get("historical_shares_outstanding"))
    if len(shares) >= 5:
        rises = sum(1 for a, b in zip(shares[-5:], shares[-4:]) if b > a * 1.001)
        if rises >= _CHRONIC_DILUTION_YEARS:
            flags.append(
                f"CHRONIC DILUTION: share count rose in {rises} of the last 4 years — "
                f"a cheap price is irrelevant if the share count is not")

    # Dividend trap: paying out more than the business generates.
    divs = _yearly_values(metrics.get("historical_dividends"))
    fcfs = _current_history(cf, "free_cash_flow", flags)
    if len(divs) >= 3 and len(fcfs) >= 3:
        d3, f3 = sum(divs[-3:]), sum(fcfs[-3:])
        if d3 > 0 and d3 > max(f3, 0.0):
            flags.append(
                f"DIVIDEND TRAP: dividends exceeded free cash flow over 3 years "
                f"({d3:,.0f} vs {f3:,.0f}) — the yield is being funded, not earned")

    # Structural decline: graded evidence, not a three-way conjunction that only
    # fires once the answer is obvious.
    rev = _current_history(inc, "revenue", flags)
    if len(rev) >= 4 and rev[0] > 0 and rev[-1] < rev[0]:
        evidence.append(f"revenue below its window start ({rev[-1]:,.0f} vs {rev[0]:,.0f})")
    gm = _current_history(inc, "gross_margin", flags)
    if len(gm) >= 4:
        if sum(gm[-2:]) / 2 < sum(gm[:2]) / 2 - 0.03:
            evidence.append("gross margin durably below its window start — pricing power eroding")
    if fcfs and fcfs[-1] <= 0:
        evidence.append("latest free cash flow is not positive")


# --- the public entry point -------------------------------------------------

def calculate_quality_capitulation(
    metrics: Optional[Dict[str, Any]],
    assessment: Optional[NarrativeAssessment] = None,
) -> QualityCapitulationScore:
    """
    Score a ticker on price–fundamentals divergence from an all_metrics dict.

    Args:
        metrics: the all_metrics dict.
        assessment: an optional human-written narrative assessment. When present,
            valid and current, it earns the reserved 10 points and unlocks
            qc_total. Absent, invalid or stale -> qc_total stays None, which is
            the honest state and the default.

    Returns a QualityCapitulationScore. Refuses (qc_mechanical=None) rather than
    guessing whenever the history, the quality breakdown or the balance sheet is
    absent. Never raises.
    """
    result = QualityCapitulationScore()
    m = metrics if isinstance(metrics, dict) else {}
    fs = m.get("financial_statements") if isinstance(m.get("financial_statements"), dict) else {}

    norm = calculate_normalized_earnings(fs, tax_rate=None)
    cap = calculate_capitulation_metrics(m)
    result.normalisation = norm.to_dict()
    result.capitulation = cap.to_dict()

    # Collect the evidence BEFORE any refusal gate. A ticker the screen declines to
    # score is exactly the one whose owner most needs to know why it looks broken —
    # returning "insufficient_data" with no explanation teaches nothing. Structural
    # decline is also graded evidence sitting in FRONT of the normaliser, not a
    # three-way conjunction behind it that only fires once the answer is obvious.
    _collect_red_flags(norm, cap, fs, m, result.red_flags, result.structural_decline_evidence)
    if len(result.structural_decline_evidence) >= 3:
        result.exclusions.append(
            "probable structural decline: " + "; ".join(result.structural_decline_evidence))

    from MOSEE.sectors import outside_model
    if outside_model(m):
        # A partial score would redistribute the missing valuation weight.
        result.qc_status = "excluded"
        result.reason = "sector not modelled"
        result.exclusions.append(result.reason)
        return result

    bq = m.get("business_quality_breakdown")
    if not isinstance(bq, dict) or not bq.get("dimensions"):
        result.qc_status = "insufficient_data"
        result.reason = "legacy_row_no_business_quality"
        result.notes.append(
            "no price-free business-quality breakdown on this row — the old composite "
            "score is a different quantity and will not be substituted for it")
        return result

    if norm.normalized_ebit is None:
        if result.exclusions:
            # Structural decline already explains it — say so rather than blaming
            # the data. "We could not normalise" and "there is nothing left to
            # normalise" are different findings.
            result.qc_status = "excluded"
            result.qc_band = "Reject"
            result.reason = result.exclusions[0]
        else:
            result.qc_status = "insufficient_data"
            result.reason = "normalisation_unavailable"
        result.notes.extend(norm.notes[:3])
        return result

    if cap.drawdown_from_high is None:
        result.qc_status = "insufficient_data"
        result.reason = "no_price_history"
        return result

    # Leverage entirely unknown is not a scoreable state for a screen whose
    # dominant failure mode is leverage.
    if norm.debt_unknown:
        result.qc_status = "insufficient_data"
        result.reason = "debt_unknown"
        result.notes.append(
            "the debt row is absent, so leverage is unknown — for this screen that is "
            "insufficient data, never a confident score with one leg missing")
        return result

    interest_coverage = m.get("interest_coverage")
    fcf_latest = m.get("free_cash_flow")
    bs = fs.get("balance_sheet") if isinstance(fs.get("balance_sheet"), dict) else {}
    cash_series = _current_history(bs, "cash_and_equivalents")
    cash_latest = cash_series[-1] if cash_series else bs.get("cash_on_hand")

    debt = _current_history(bs, "total_debt")
    result.survival_factor = _survival_factor(
        norm, debt[-1] if debt else None, interest_coverage, fcf_latest, cash_latest,
        result.exclusions, result.red_flags)

    market_cap = m.get("market_cap")

    def _score(use_conservative: bool) -> float:
        legs = [
            _leg_business_quality(bq),
            _leg_valuation(norm, cap, market_cap, use_conservative),
            _leg_capitulation(cap, norm),
            _leg_resilience(norm, cap, fs),
            _leg_balance_sheet(norm),
        ]
        assessed = sum(l.points for l in legs)
        possible = sum(l.points_possible for l in legs)
        if not use_conservative:
            result.legs = legs
            result.points_assessed = assessed
            result.points_possible = possible
        if possible <= 0:
            return 0.0
        # Scale to the full 90 so a thin ticker is not silently advantaged by a
        # small denominator; the denominator is published alongside.
        return (assessed / possible) * 90.0 * result.survival_factor

    mid = _score(False)
    low = _score(True)

    result.qc_mechanical = mid
    result.qc_low = min(low, mid)
    result.qc_high = max(low, mid)

    if result.exclusions:
        result.qc_status = "excluded"
        result.qc_band = "Reject"
        result.reason = result.exclusions[0]
    elif result.points_possible < _MIN_POINTS_POSSIBLE_FOR_BAND:
        # Scored, but on too little of the rubric to rank. Rescaling a third of the
        # legs up to 90 would put a thin ticker above a fully evidenced one.
        result.qc_status = "insufficient_data"
        result.reason = (
            f"only {result.points_possible:.0f} of 90 points were assessable "
            f"(minimum {_MIN_POINTS_POSSIBLE_FOR_BAND:.0f}) — too little of the rubric to rank")
        result.qc_band = None
        result.qc_mechanical = None
        result.qc_low = None
        result.qc_high = None
        return result
    else:
        result.qc_status = "scored"
        # Bands apply to qc_low: rank by the branch you cannot exit from.
        if result.qc_low >= 65:
            result.qc_band = "Candidate"
        elif result.qc_low >= 45:
            result.qc_band = "Watch"
        else:
            result.qc_band = "Reject"

    # ---- the reserved 10 points ----
    # Never computed. Earned, by a person answering the three questions. Absent,
    # invalid or stale, qc_total stays None — which is why the ">80 out of 100"
    # band cannot be reached without the investigation actually happening.
    narrative = evaluate_assessment(assessment, current_drawdown=cap.drawdown_from_high)
    result.narrative = narrative.to_dict()

    if narrative.rejected:
        # The owner has concluded the earning power is gone. That is a stronger
        # statement than any mechanical leg and it outranks the score.
        result.qc_status = "excluded"
        result.qc_band = "Reject"
        result.reason = "assessed as permanent impairment"
        result.exclusions.append(
            "narrative assessment: PERMANENT impairment — earning power judged destroyed")
        result.qc_total = result.qc_mechanical
    elif narrative.applied and result.qc_mechanical is not None:
        result.qc_total = result.qc_mechanical + narrative.points
        # The band now reflects the complete picture, still ranked on the
        # conservative end of the normalisation interval.
        complete_low = result.qc_low + narrative.points
        if complete_low >= 80:
            result.qc_band = "Candidate — investigated"
        elif complete_low >= 60:
            result.qc_band = "Watch"
        else:
            result.qc_band = "Reject"
    else:
        result.qc_total = None

    if norm.confidence in ("LOW", "NONE"):
        result.notes.append(
            f"normalisation confidence {norm.confidence} ({norm.years_used} years of EBIT) — "
            f"the valuation legs rest on a short window")
    if not norm.cycle_bracketed:
        result.notes.append(
            "the window does not bracket a cycle (margin peak at its edge) — estimator "
            "agreement here is agreement on a shared bias, not accuracy")
    return result
