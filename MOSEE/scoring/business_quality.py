"""
MOSEE Business Quality Module — price-free durable-economics score.

Phase 2 of the bagger-methodology overhaul severs the circularity in which
price raised "quality" (via cheapness-laden composite lenses) which then raised
fair value which then fed the verdict. This module scores a business on its
ECONOMICS ALONE — never on its price. A cheap junk stock and an expensive one
with identical fundamentals score IDENTICALLY here.

PRICE-FREE CONTRACT (circularity severance — Phase 2 exit criterion):
    This module reads NOTHING derived from market price. It never references
    current_price, pe_ratio, peg_ratio, earnings_yield, owner_earnings_yield,
    graham_mos, market_cap, earnings_equity, or any *_mos / margin_of_safety.
    Perturbing any of those in the input dict must move business_quality_score
    by EXACTLY 0 (tests/test_business_quality.py pins this).

Dimensions (weights sum to 1.0, each 0-100, None-safe):
    returns_persistence   — multi-year ROE/ROIC above durable thresholds
    margin_power          — gross-margin level + trend (pricing power)
    growth_durability     — regression CAGR + asymmetric consistency + per-share
    capital_stewardship   — FCF conversion, debt, interest coverage
    earnings_quality      — steady-compounder classification + low CV
    dilution              — share-count trend (buybacks good, issuance bad)
    rd_operating_leverage — R&D efficiency + SGA scale advantage
    insider_employee      — insider alignment + revenue/employee (neutral-50 when
                            externally-fetched data absent; weight PRESERVED, per
                            the amended scuttlebutt registry entry #10)

The scuttlebutt statement-derived dimension scorers are REUSED here (not forked)
per Patrick's steer that "a moat can be seen by scuttlebutt". A computation
failure or missing input degrades the relevant dimension to neutral-50 (or lower
where the data genuinely says so) — it NEVER crashes a ticker and NEVER fabricates
a dimension score.
"""

from dataclasses import dataclass, field
from typing import Dict, Any, List, Optional
import math

import pandas as pd

from MOSEE.fundamental_analysis.indicators import (
    calculate_roe_history,
    calculate_roic_history,
)
from MOSEE.fundamental_analysis.growth_metrics import (
    calculate_regression_cagr,
    calculate_per_share_growth,
    calculate_sales_cagr,
)
from MOSEE.scoring.scuttlebutt import (
    _clamp,
    _score_margin_power,
    _score_capital_stewardship,
    _score_earnings_quality,
    _score_rd_efficiency,
    _score_operating_leverage,
    _score_insider_alignment,
    _score_employee_productivity,
)


# Dimension weights — MUST sum to exactly 1.0 (asserted at import and unit-tested).
DIMENSION_WEIGHTS: Dict[str, float] = {
    "returns_persistence": 0.22,   # Buffett's #1 durability marker — sustained high returns
    "margin_power": 0.15,          # pricing power / moat fingerprint (Fisher)
    "growth_durability": 0.15,     # durable, dilution-adjusted top-line compounding
    "capital_stewardship": 0.14,   # FCF conversion + balance-sheet discipline
    "earnings_quality": 0.12,      # steadiness / low CV — a compounder earns consistently
    "dilution": 0.08,              # share-count trend — chronic dilution erodes per-share value
    "rd_operating_leverage": 0.08, # reinvestment efficiency + scale advantage
    "insider_employee": 0.06,      # alignment + productivity — often absent, lowest weight
}
assert abs(sum(DIMENSION_WEIGHTS.values()) - 1.0) < 1e-9, "business quality weights must sum to 1.0"

# Persistence thresholds (durable-returns evidence).
_ROE_PERSISTENCE_THRESHOLD = 0.15   # Buffett: consistent ROE ≥ 15%
_ROIC_PERSISTENCE_THRESHOLD = 0.10  # Greenblatt/Buffett: ROIC ≥ 10%


@dataclass
class BusinessQualityDimension:
    """A single price-free business-quality dimension."""
    name: str
    score: float          # 0-100
    weight: float         # contribution weight (dimensions sum to 1.0)
    detail: str
    has_data: bool = True  # False → scored neutral-50 for lack of input

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "score": round(self.score, 1),
            "weight": self.weight,
            "weighted_score": round(self.score * self.weight, 1),
            "detail": self.detail,
            "has_data": self.has_data,
        }


@dataclass
class BusinessQualityScore:
    """Complete price-free business-quality assessment."""
    total_score: float
    dimensions: List[BusinessQualityDimension]
    strengths: List[str]
    weaknesses: List[str]
    persistence: Dict[str, Any] = field(default_factory=dict)
    dimensions_with_data: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_score": round(self.total_score, 1),
            # grade is NOT set here — the caller assigns it from the ONE canonical
            # grade scale (FIXED-REGISTRY #4) so no fourth scale is ever invented.
            "price_free": True,
            "dimensions": [d.to_dict() for d in self.dimensions],
            "dimensions_with_data": self.dimensions_with_data,
            "persistence": self.persistence,
            "strengths": self.strengths,
            "weaknesses": self.weaknesses,
        }


# ============================================================================
# Helpers
# ============================================================================

def _safe_float(val, default: float = 0.0) -> float:
    """Coerce to a finite float, else default. Never raises."""
    if val is None:
        return default
    try:
        f = float(val)
    except (TypeError, ValueError):
        return default
    return f if math.isfinite(f) else default


def _yearly_to_series(rows) -> pd.Series:
    """
    Convert an all_metrics ``[{"year": int, "value": float}, ...]`` list (the JSON-
    safe representation of a statement row) back into a year-indexed pd.Series,
    ascending by year. Non-finite / unparseable entries are dropped. Anything else
    (None, non-list) → empty Series.
    """
    if not isinstance(rows, list) or not rows:
        return pd.Series(dtype=float)
    data: Dict[int, float] = {}
    for r in rows:
        if not isinstance(r, dict):
            continue
        try:
            y = int(r.get("year"))
            v = float(r.get("value"))
        except (TypeError, ValueError):
            continue
        if math.isfinite(v):
            data[y] = v
    if not data:
        return pd.Series(dtype=float)
    years = sorted(data)
    return pd.Series([data[y] for y in years], index=years, dtype=float)


def _build_scuttlebutt_input(metrics: Dict[str, Any], inc: Dict[str, Any]) -> Dict[str, Any]:
    """
    Translate all_metrics keys into the key vocabulary the reused scuttlebutt
    dimension scorers expect, deriving the few statement-latest values they need
    from the financial-statement history. Every value here is price-free.
    """
    gm_series = _yearly_to_series(inc.get("gross_margin"))
    rev_series = _yearly_to_series(inc.get("revenue"))
    ni_series = _yearly_to_series(inc.get("net_income"))

    return {
        "sales_cagr": _safe_float(metrics.get("sales_cagr")),
        "gross_margin_latest": float(gm_series.iloc[-1]) if len(gm_series) else 0.0,
        "margin_trend_score": _safe_float(metrics.get("margin_trend_score")),
        "rd_intensity_latest": metrics.get("rd_intensity"),
        "sga_ratio_latest": metrics.get("sga_ratio"),
        # earliest SGA ratio is not carried in all_metrics — the operating-leverage
        # scorer degrades to its neutral trend component when absent (acceptable).
        "sga_ratio_earliest": None,
        "free_cash_flow": _safe_float(metrics.get("free_cash_flow")),
        "net_income_latest": float(ni_series.iloc[-1]) if len(ni_series) else _safe_float(metrics.get("net_income")),
        "debt_to_equity": metrics.get("debt_to_equity"),
        "interest_coverage": metrics.get("interest_coverage"),
        "earnings_classification": metrics.get("earnings_classification", "Unknown"),
        "earnings_cv": metrics.get("earnings_cv"),
        "revenue_latest": float(rev_series.iloc[-1]) if len(rev_series) else 0.0,
        "employee_count": metrics.get("employee_count"),
        "insider_held": metrics.get("insider_held"),
        "institutional_held": metrics.get("institutional_held"),
    }


# ============================================================================
# Dimension scorers (price-free)
# ============================================================================

def _score_returns_persistence(metrics: Dict[str, Any], bs: Dict[str, Any], inc: Dict[str, Any]):
    """Multi-year ROE and ROIC persistence — the flagship durability signal."""
    ni = _yearly_to_series(inc.get("net_income"))
    eq = _yearly_to_series(bs.get("stockholders_equity"))
    ebit = _yearly_to_series(inc.get("ebit"))
    debt = _yearly_to_series(bs.get("total_debt"))

    components: List[float] = []
    persistence: Dict[str, Any] = {}

    roe_hist = calculate_roe_history(ni, eq)
    if roe_hist.get("total_years", 0) >= 2:
        total = roe_hist["total_years"]
        above = roe_hist.get("years_above_15pct", 0)
        cons = _safe_float(roe_hist.get("roe_consistency"))
        frac = above / total if total else 0.0
        components.append(_clamp(100 * (0.7 * frac + 0.3 * cons)))
        persistence["roe_years_above_15pct"] = int(above)
        persistence["roe_total_years"] = int(total)

    # Invested capital ≈ equity + debt; a missing debt year is treated as 0 debt
    # (net-cash assumption) rather than dropping the year — quality low-debt names
    # would otherwise lose all ROIC evidence.
    ic = pd.Series(dtype=float)
    if len(eq):
        debt_aligned = debt.reindex(eq.index).fillna(0.0) if len(debt) else pd.Series(0.0, index=eq.index)
        ic = eq + debt_aligned
    roic_hist = calculate_roic_history(ebit, ic, min_return=_ROIC_PERSISTENCE_THRESHOLD)
    if roic_hist.get("total_years", 0) >= 2:
        total = roic_hist["total_years"]
        above = roic_hist.get("years_above", 0)
        cons = _safe_float(roic_hist.get("roic_consistency"))
        frac = above / total if total else 0.0
        components.append(_clamp(100 * (0.7 * frac + 0.3 * cons)))
        persistence["roic_years_above_10pct"] = int(above)
        persistence["roic_total_years"] = int(total)

    if components:
        score = sum(components) / len(components)
        detail = (
            f"ROE {persistence.get('roe_years_above_15pct', '?')}/"
            f"{persistence.get('roe_total_years', '?')} yrs ≥15%, "
            f"ROIC {persistence.get('roic_years_above_10pct', '?')}/"
            f"{persistence.get('roic_total_years', '?')} yrs ≥10%"
        )
        has_data = True
    else:
        score, detail, has_data = 50.0, "No multi-year returns history — scored neutral", False

    dim = BusinessQualityDimension(
        name="Returns Persistence",
        score=score,
        weight=DIMENSION_WEIGHTS["returns_persistence"],
        detail=detail,
        has_data=has_data,
    )
    return dim, persistence


def _score_growth_durability(metrics: Dict[str, Any], inc: Dict[str, Any]) -> BusinessQualityDimension:
    """Durable, dilution-adjusted top-line growth (uses the 2.5 growth fixes)."""
    rev_series = _yearly_to_series(inc.get("revenue"))
    ni_series = _yearly_to_series(inc.get("net_income"))
    shares_series = _yearly_to_series(metrics.get("historical_shares_outstanding"))

    if len(rev_series) < 2:
        return BusinessQualityDimension(
            name="Growth Durability",
            score=50.0,
            weight=DIMENSION_WEIGHTS["growth_durability"],
            detail="No multi-year revenue history — scored neutral",
            has_data=False,
        )

    # sales_cagr in all_metrics is already the regression-slope CAGR (2.5b).
    sales_cagr = _safe_float(metrics.get("sales_cagr"))
    # Asymmetric consistency (2.5a) — decel penalized, accel not.
    _, sales_details = calculate_sales_cagr(rev_series)
    consistency = _safe_float(sales_details.get("growth_consistency"))

    # Per-share / dilution-adjusted growth (2.5c). Using the SMALLER of total and
    # per-share revenue CAGR as the durable signal means a serial diluter's growth
    # durability is discounted for the shares it printed to get there.
    growth_signal = sales_cagr
    ps_note = ""
    if len(shares_series) >= 2:
        ps_rev_cagr, _ = calculate_per_share_growth(rev_series, shares_series)
        growth_signal = min(sales_cagr, ps_rev_cagr)
        ps_note = f", per-share {ps_rev_cagr:.1%}"

    # 15% CAGR → 60 growth pts (the 14.87% doubler threshold lands near the top).
    growth_pts = _clamp(growth_signal * 400, 0, 60)
    cons_pts = _clamp(consistency * 40, 0, 40)
    score = growth_pts + cons_pts

    return BusinessQualityDimension(
        name="Growth Durability",
        score=score,
        weight=DIMENSION_WEIGHTS["growth_durability"],
        detail=f"Revenue CAGR {sales_cagr:.1%}{ps_note}, consistency {consistency:.0%}",
        has_data=True,
    )


def _score_dilution(metrics: Dict[str, Any]) -> BusinessQualityDimension:
    """Share-count trend — buybacks reward, chronic issuance penalizes."""
    shares_series = _yearly_to_series(metrics.get("historical_shares_outstanding"))
    if len(shares_series) < 2:
        return BusinessQualityDimension(
            name="Dilution",
            score=50.0,
            weight=DIMENSION_WEIGHTS["dilution"],
            detail="No multi-year share-count history — scored neutral",
            has_data=False,
        )

    # Positive = diluting (share count rising); negative = buying back.
    share_cagr = calculate_regression_cagr(shares_series.values)
    # 0%/yr → 60; -5%/yr (aggressive buyback) → 100; +3%/yr → ~36; +7.5%/yr → 0.
    score = _clamp(60 - share_cagr * 800, 0, 100)

    return BusinessQualityDimension(
        name="Dilution",
        score=score,
        weight=DIMENSION_WEIGHTS["dilution"],
        detail=f"Share count trend {share_cagr:+.1%}/yr "
               f"({'buybacks' if share_cagr < -0.005 else 'dilution' if share_cagr > 0.005 else 'flat'})",
        has_data=True,
    )


# ============================================================================
# Main entry point
# ============================================================================

def calculate_business_quality_score(metrics: Dict[str, Any]) -> BusinessQualityScore:
    """
    Compute the price-free 0-100 business-quality score from an all_metrics dict.

    Reads statement history (financial_statements), price-free scalar metrics
    (sales_cagr, margin_trend_score, debt_to_equity, interest_coverage,
    free_cash_flow, earnings_classification/cv, rd_intensity, sga_ratio) and the
    optionally-fetched scuttlebutt inputs (employee_count, insider/institutional
    held). NEVER reads any price-derived field.

    Returns:
        BusinessQualityScore (total 0-100, weights sum 1.0). Missing inputs degrade
        the relevant dimension toward neutral-50 (or lower where the data genuinely
        says so) — never a crash, never a fabricated value.
    """
    metrics = metrics or {}
    fs = metrics.get("financial_statements", {}) or {}
    bs = fs.get("balance_sheet", {}) or {}
    inc = fs.get("income_statement", {}) or {}

    sb_input = _build_scuttlebutt_input(metrics, inc)

    persistence_dim, persistence = _score_returns_persistence(metrics, bs, inc)
    margin_dim = _score_margin_power(sb_input)
    growth_dim = _score_growth_durability(metrics, inc)
    stewardship_dim = _score_capital_stewardship(sb_input)
    earnings_dim = _score_earnings_quality(sb_input)
    dilution_dim = _score_dilution(metrics)

    # R&D efficiency + operating leverage collapse into one business-quality
    # dimension (average of the two reused scuttlebutt dims).
    rd = _score_rd_efficiency(sb_input)
    opl = _score_operating_leverage(sb_input)
    rd_opl_has_data = (sb_input.get("rd_intensity_latest") not in (None, 0)) or (sb_input.get("sga_ratio_latest") is not None)
    rd_opl_dim = BusinessQualityDimension(
        name="R&D & Operating Leverage",
        score=(rd.score + opl.score) / 2,
        weight=DIMENSION_WEIGHTS["rd_operating_leverage"],
        detail=f"{rd.detail}; {opl.detail}",
        has_data=rd_opl_has_data,
    )

    # Insider alignment + employee productivity — externally-fetched; neutral-50
    # with weight PRESERVED when absent (failure-tolerance, amended registry #10).
    insider = _score_insider_alignment(sb_input)
    employee = _score_employee_productivity(sb_input)
    ie_has_data = any(
        sb_input.get(k) is not None for k in ("insider_held", "institutional_held", "employee_count")
    )
    insider_employee_dim = BusinessQualityDimension(
        name="Insider & Employee Alignment",
        score=(insider.score + employee.score) / 2,
        weight=DIMENSION_WEIGHTS["insider_employee"],
        detail=f"{insider.detail}; {employee.detail}",
        has_data=ie_has_data,
    )

    # Re-weight the reused scuttlebutt dims to the business-quality weights.
    # has_data reflects ACTUAL input presence — a data-void ticker must not display
    # "Gross margin 0.0%" / "D/E …" as if it were evidenced, nor inflate
    # dimensions_with_data. (Neutral-50 handling for absent inputs is unchanged.)
    margin_has_data = len(_yearly_to_series(inc.get("gross_margin"))) > 0 or bool(metrics.get("margin_trend_score"))
    margin_dim = BusinessQualityDimension(
        name="Margin Power", score=margin_dim.score,
        weight=DIMENSION_WEIGHTS["margin_power"], detail=margin_dim.detail,
        has_data=margin_has_data,
    )

    # The reused stewardship scorer prints "negative equity — debt burden unknown"
    # for ANY None D/E. In business quality, distinguish a genuinely-negative-equity
    # firm (keep that wording) from one whose debt row is merely MISSING (debt data
    # unavailable). The scuttlebutt function itself is untouched (registry-pinned).
    stewardship_detail = stewardship_dim.detail
    if sb_input.get("debt_to_equity") is None:
        _eq = metrics.get("stockholders_equity")
        genuine_negative_equity = isinstance(_eq, (int, float)) and math.isfinite(_eq) and _eq < 0
        if not genuine_negative_equity:
            stewardship_detail = stewardship_detail.replace(
                "negative equity — debt burden unknown", "debt data unavailable"
            )
    stewardship_has_data = (
        sb_input.get("free_cash_flow") not in (None, 0)
        or sb_input.get("debt_to_equity") is not None
        or sb_input.get("interest_coverage") is not None
        or sb_input.get("net_income_latest") not in (None, 0)
    )
    stewardship_dim = BusinessQualityDimension(
        name="Capital Stewardship", score=stewardship_dim.score,
        weight=DIMENSION_WEIGHTS["capital_stewardship"], detail=stewardship_detail,
        has_data=stewardship_has_data,
    )
    earnings_dim = BusinessQualityDimension(
        name="Earnings Quality", score=earnings_dim.score,
        weight=DIMENSION_WEIGHTS["earnings_quality"], detail=earnings_dim.detail,
        has_data=sb_input.get("earnings_cv") is not None,
    )

    dimensions = [
        persistence_dim,
        margin_dim,
        growth_dim,
        stewardship_dim,
        earnings_dim,
        dilution_dim,
        rd_opl_dim,
        insider_employee_dim,
    ]

    total = sum(d.score * d.weight for d in dimensions)
    total = _clamp(total, 0.0, 100.0)

    strengths, weaknesses = [], []
    for d in sorted(dimensions, key=lambda x: x.score, reverse=True):
        if d.score >= 70 and d.has_data:
            strengths.append(f"{d.name}: {d.detail}")
        elif d.score < 35 and d.has_data:
            weaknesses.append(f"{d.name}: {d.detail}")

    return BusinessQualityScore(
        total_score=total,
        dimensions=dimensions,
        strengths=strengths,
        weaknesses=weaknesses,
        persistence=persistence,
        dimensions_with_data=sum(1 for d in dimensions if d.has_data),
    )
