"""
MOSEE Intelligence Module - The Smart Investment Analysis Engine

This module brings together all the investment book wisdom into a cohesive
intelligent system that:

1. Calculates RANGE-based valuations (not single points)
2. Adjusts fair value based on quality (Buffett/Munger)
3. Always requires margin of safety (Graham/Klarman)
4. Provides multi-lens perspective (Graham, Buffett, Lynch, Fisher)
5. Generates actionable, contextual insights

Key Principle (Buffett): "Price is what you pay, value is what you get"
- We must estimate VALUE (a range)
- We must demand MARGIN OF SAFETY (price below conservative value)
- Quality affects what value IS, but doesn't remove need for MoS
"""

import math
from dataclasses import dataclass, field
from typing import Dict, Any, Optional, List
from enum import Enum

from .constants import BUY_PRICE_FRACTION, DEEP_DISCOUNT_FRACTION, MAX_BUY_OVER_CAUTIOUS, MIN_BUY_QUALITY, SELL_OVER_MIDDLE
from .insurers import value_insurer
from .sectors import outside_model
from .scoring.quality_capitulation import survival_checks
from .fundamental_analysis.normalized_earnings import MIN_YEARS_FOR_NORMALISATION
from .valuation_range import (
    available_methods,
    CompositeValuationRange,
    ValuationRange,
    build_composite_valuation,
    ValueConfidence,
    MIN_VALUATION_METHODS
)
from .scoring.composite_score import (
    calculate_composite_score,
    InvestmentStyle,
    CompositeScore
)
from .scoring.business_quality import calculate_business_quality_score


# MIN_VALUATION_METHODS is defined ONCE in valuation_range.py and imported here
# (Phase 1.7 one-definition invariant, extended at the Phase 2 quant gate to also
# gate the confidence quality bonus). Used by _determine_verdict's method-coverage
# cap and compute_implied_annual_return's screen guard — a single valuation method
# is too thin to trust a BUY/SELL-side call.


class InvestmentVerdict(Enum):
    """Final investment verdict."""
    STRONG_BUY = "STRONG BUY"           # MoS + Quality
    BUY = "BUY"                          # Good MoS, acceptable quality
    ACCUMULATE = "ACCUMULATE"            # Decent MoS, building position
    HOLD = "HOLD"                        # Fair value, no action needed
    WATCHLIST = "WATCHLIST"              # Quality but no MoS - wait
    REDUCE = "REDUCE"                    # Overvalued, trim position
    SELL = "SELL"                        # Significantly overvalued
    AVOID = "AVOID"                      # Poor quality or very overvalued
    INSUFFICIENT_DATA = "INSUFFICIENT DATA"


@dataclass
class InvestmentLens:
    """Single perspective on the investment."""
    philosopher: str          # Graham, Buffett, Lynch, Fisher
    score: float             # 0-100
    grade: str               # A-F
    key_metric: str          # What this lens focuses on
    verdict: str             # Buy/Hold/Sell from this perspective
    insight: str             # Explanation
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "philosopher": self.philosopher,
            "score": self.score,
            "grade": self.grade,
            "key_metric": self.key_metric,
            "verdict": self.verdict,
            "insight": self.insight
        }


@dataclass
class MOSEEIntelligenceReport:
    """
    Complete MOSEE Intelligence Report for a stock.
    
    This is the output of the intelligent analysis system,
    combining all perspectives into actionable insight.
    """
    ticker: str
    current_price: float
    
    # Range-based valuation
    valuation: Optional[CompositeValuationRange]
    
    # Quality assessment
    quality_score: float
    quality_grade: str
    
    # Margin of Safety
    margin_of_safety: Optional[float]
    has_margin_of_safety: bool
    buy_below_price: Optional[float]
    
    # Multi-lens perspectives
    lenses: List[InvestmentLens]
    
    # Final verdict
    verdict: InvestmentVerdict
    recommendation: str
    confidence: Optional[str]
    
    # Actionable insights
    strengths: List[str]
    concerns: List[str]
    action_items: List[str]

    # Transparency data
    verdict_rationale: Dict[str, Any] = field(default_factory=dict)
    # quality_breakdown = the COMPOSITE (cheapness+quality attractiveness blend),
    # retained for display/ranking. Phase 2: quality_score/quality_grade are the
    # price-free BUSINESS quality; the composite no longer masquerades as quality.
    quality_breakdown: Dict[str, Any] = field(default_factory=dict)
    # composite_score/business_quality_breakdown: the two are now DISTINCT signals.
    composite_score: float = 0.0
    business_quality_breakdown: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "ticker": self.ticker,
            "current_price": self.current_price,
            "valuation": self.valuation.to_dict() if self.valuation else None,
            # "quality" is now the price-free BUSINESS quality (Phase 2). The DB
            # quality_score/quality_grade columns read from here → they now store
            # business quality (semantic change, no DDL).
            "quality": {
                "score": self.quality_score,
                "grade": self.quality_grade
            },
            "composite_score": self.composite_score,
            "margin_of_safety": {
                "ratio": round(self.margin_of_safety, 3) if self.margin_of_safety is not None else None,
                "has_mos": self.has_margin_of_safety,
                "buy_below": self.buy_below_price
            },
            "perspectives": [l.to_dict() for l in self.lenses],
            "verdict": self.verdict.value,
            "recommendation": self.recommendation,
            "confidence": self.confidence,
            "strengths": self.strengths,
            "concerns": self.concerns,
            "action_items": self.action_items,
            "verdict_rationale": self.verdict_rationale,
            "quality_breakdown": self.quality_breakdown,
            "business_quality_breakdown": self.business_quality_breakdown
        }
    
    def summary(self) -> str:
        """Generate human-readable summary."""
        if self.valuation is None or self.margin_of_safety is None:
            return f"{self.ticker} — Not valued — {self.verdict_rationale['summary']}"
        lines = [
            f"{'='*60}",
            f"MOSEE INTELLIGENCE REPORT: {self.ticker}",
            f"{'='*60}",
            f"",
            f"CURRENT PRICE: ${self.current_price:.2f}",
            f"",
            f"VALUATION RANGE:",
            f"  Conservative: ${self.valuation.composite_conservative:.2f}",
            f"  Base:         ${self.valuation.composite_base:.2f}",
            f"  Optimistic:   ${self.valuation.composite_optimistic:.2f}",
            f"",
            f"QUALITY: {self.quality_grade} ({self.quality_score:.0f}/100)",
            f"",
            f"MARGIN OF SAFETY: {self.margin_of_safety:.1%} of conservative value",
            f"  {'✓ Has adequate margin of safety' if self.has_margin_of_safety else '✗ NO margin of safety'}",
            f"  Buy below: {'—' if self.buy_below_price is None else f'${self.buy_below_price:.2f}'}",
            f"",
            f"VERDICT: {self.verdict.value}",
            f"",
            f"MULTI-LENS PERSPECTIVES:",
        ]
        
        for lens in self.lenses:
            lines.append(f"  {lens.philosopher}: {lens.grade} - {lens.verdict}")
            lines.append(f"    {lens.insight}")
        
        lines.extend([
            f"",
            f"STRENGTHS:",
            *[f"  + {s}" for s in self.strengths],
            f"",
            f"CONCERNS:",
            *[f"  - {c}" for c in self.concerns],
            f"",
            f"ACTION ITEMS:",
            *[f"  → {a}" for a in self.action_items],
            f"",
            f"{'='*60}",
        ])
        
        return "\n".join(lines)


def _calculate_quality_grade(score: float) -> str:
    """Convert quality score to letter grade."""
    if score >= 90:
        return "A+"
    elif score >= 80:
        return "A"
    elif score >= 70:
        return "B"
    elif score >= 60:
        return "C"
    elif score >= 50:
        return "D"
    else:
        return "F"


def _create_graham_lens(metrics: Dict[str, Any], mos: float) -> InvestmentLens:
    """Create Graham's perspective on the investment."""
    graham_score = metrics.get('graham_score', 0)
    pe = metrics.get('pe_ratio')
    pb = metrics.get('pb_ratio')
    
    # Graham verdict based on defensive criteria and MoS
    if graham_score >= 5 and mos <= 0.7:
        verdict = "Strong Buy"
        grade = "A"
    elif graham_score >= 4 and mos <= 0.85:
        verdict = "Buy"
        grade = "B"
    elif graham_score >= 3 and mos <= 1.0:
        verdict = "Hold"
        grade = "C"
    else:
        verdict = "Avoid"
        grade = "D" if graham_score >= 2 else "F"
    
    score = (graham_score / 7 * 50) + ((1 - min(mos, 2) / 2) * 50)
    
    insight = f"Passes {graham_score}/7 defensive criteria."
    if pe and pe <= 15:
        insight += f" P/E of {pe:.1f} is attractive."
    elif pe and pe > 25:
        insight += f" P/E of {pe:.1f} is expensive by Graham standards."
    
    return InvestmentLens(
        philosopher="Graham",
        score=score,
        grade=grade,
        key_metric=f"Defensive Score: {graham_score}/7",
        verdict=verdict,
        insight=insight
    )


def _create_buffett_lens(metrics: Dict[str, Any], quality_score: float) -> InvestmentLens:
    """
    Create Buffett's perspective on the investment.

    Buffett looks for:
    1. Durable competitive advantage (moat)
    2. Consistent high ROE (>15%)
    3. Strong ROIC (>12%)
    4. Manageable debt
    5. Quality management

    Note: Some great businesses like Berkshire itself may not fit standard
    metrics due to unique accounting or capital structure.
    """
    # roe / debt_to_equity are None when equity <= 0/unknown (Phase 1.3) — score
    # 0 points, never a fabricated good/bad value.
    roe = metrics.get('roe')
    roic = metrics.get('roic') or 0
    debt_to_equity = metrics.get('debt_to_equity')
    owner_earnings_yield = metrics.get('owner_earnings_yield') or 0
    # None = interest coverage unknown (no reported interest expense). Treat as
    # 0 points — never award max coverage points for missing data.
    interest_coverage = metrics.get('interest_coverage')
    if interest_coverage is None:
        interest_coverage = 0

    # Phase 1.4: negative-equity-from-buybacks alternative read. A buyback-heavy
    # compounder (AZO archetype) can carry NEGATIVE book equity while earning
    # strongly — ROE/D-E are None (1.3), so instead of reading it as junk, score
    # Buffett-quality from the equity-free dimensions (ROIC + interest coverage +
    # owner-earnings) with their weights re-normalized to 100. Detected upstream
    # (analysis_runner) only when the cause is unambiguous; ambiguous negative
    # equity (losses, not buybacks) gets no alternative read — quality stays low.
    neg_equity_from_buybacks = bool(metrics.get('negative_equity_from_buybacks'))

    # Buffett cares about quality first
    buffett_score = quality_score

    # Calculate a Buffett-specific quality score based on his key metrics
    buffett_quality_points = 0

    # ROE contribution (max 30 points) — None (negative/unknown equity) → 0.
    if roe is not None:
        if roe >= 0.20:
            buffett_quality_points += 30
        elif roe >= 0.15:
            buffett_quality_points += 25
        elif roe >= 0.12:
            buffett_quality_points += 18
        elif roe >= 0.10:
            buffett_quality_points += 12

    # ROIC contribution (max 25 points)
    roic_points = 0
    if roic >= 0.20:
        roic_points = 25
    elif roic >= 0.15:
        roic_points = 20
    elif roic >= 0.12:
        roic_points = 15
    elif roic >= 0.10:
        roic_points = 10
    buffett_quality_points += roic_points

    # Debt management contribution (max 20 points) — None (negative/unknown
    # equity) → 0.
    if debt_to_equity is not None:
        if debt_to_equity <= 0.3:
            buffett_quality_points += 20
        elif debt_to_equity <= 0.5:
            buffett_quality_points += 15
        elif debt_to_equity <= 1.0:
            buffett_quality_points += 10
        elif debt_to_equity <= 1.5:
            buffett_quality_points += 5

    # Interest coverage contribution (max 15 points)
    ic_points = 0
    if interest_coverage >= 10:
        ic_points = 15
    elif interest_coverage >= 5:
        ic_points = 12
    elif interest_coverage >= 3:
        ic_points = 8
    elif interest_coverage >= 1.5:
        ic_points = 4
    buffett_quality_points += ic_points

    # Owner earnings yield contribution (max 10 points)
    oey_points = 0
    if owner_earnings_yield >= 0.10:
        oey_points = 10
    elif owner_earnings_yield >= 0.07:
        oey_points = 8
    elif owner_earnings_yield >= 0.05:
        oey_points = 5
    buffett_quality_points += oey_points

    # Phase 1.4: when equity is negative from buybacks, re-normalize the equity-
    # free dimensions (ROIC 25 + IC 15 + owner-earnings 10 = 50 of 100) up to a
    # full 100-point scale so the read reflects the business, not its capital
    # structure. ROE/D-E dimensions (50 pts) are skipped, not scored 0.
    equity_note = None
    if neg_equity_from_buybacks:
        equity_free_points = roic_points + ic_points + oey_points  # max 50
        buffett_quality_points = min(100, equity_free_points * 2.0)
        equity_note = 'negative equity from buybacks'

    # Use the higher of composite score or Buffett-specific score
    buffett_score = max(quality_score, buffett_quality_points)

    # Honest ROE/ROIC display strings (ROE may be unknown).
    roe_str = f"{roe:.1%}" if roe is not None else ("n/a (negative equity from buybacks)" if neg_equity_from_buybacks else "n/a (negative/unknown equity)")
    roic_str = f"{roic:.1%}" if metrics.get("roic") is not None else "unknown"

    # Determine verdict and grade based on Buffett quality points
    if buffett_quality_points >= 75:
        verdict = "Quality Business"
        grade = "A"
        insight = f"Excellent economics: ROIC {roic_str}, ROE {roe_str}. Buffett's ideal."
    elif buffett_quality_points >= 60:
        verdict = "Quality Business"
        grade = "B"
        insight = f"Strong economics: ROIC {roic_str}, ROE {roe_str}. Good Buffett candidate."
    elif buffett_quality_points >= 45:
        verdict = "Good Business"
        grade = "C"
        insight = f"Solid economics: ROIC {roic_str}, ROE {roe_str}. Acceptable but not exceptional."
    else:
        verdict = "Mediocre Business"
        grade = "D" if buffett_quality_points >= 25 else "F"
        insight = f"Weak economics: ROIC {roic_str}, ROE {roe_str}. Buffett would likely pass."
    if equity_note:
        insight += " Scored on ROIC + owner-earnings (negative equity from buybacks — ROE/D-E not meaningful)."

    return InvestmentLens(
        philosopher="Buffett",
        score=buffett_score,
        grade=grade,
        key_metric=f"ROE: {roe_str}, ROIC: {roic_str}",
        verdict=verdict,
        insight=insight
    )


def _create_lynch_lens(metrics: Dict[str, Any]) -> InvestmentLens:
    """Create Lynch's perspective on the investment."""
    peg = metrics.get('peg_ratio')
    growth = metrics.get('earnings_growth', 0)
    category = metrics.get('lynch_category', 'Unknown')

    # Negative growth makes PEG meaningless — Lynch wouldn't use PEG here
    if growth < 0:
        return InvestmentLens(
            philosopher="Lynch",
            score=30,
            grade="D",
            key_metric=f"Growth: {growth:.1%}",
            verdict="Declining Earnings",
            insight=f"Earnings declining at {growth:.1%}. Lynch wouldn't use PEG for declining companies."
        )

    if peg is None or peg <= 0:
        return InvestmentLens(
            philosopher="Lynch",
            score=50,
            grade="C",
            key_metric="PEG: N/A",
            verdict="Cannot Assess",
            insight="Insufficient data for PEG analysis."
        )
    
    # Lynch loved PEG < 1
    if peg < 0.5:
        verdict = "Strong Buy"
        grade = "A"
        score = 95
        insight = f"Exceptional PEG of {peg:.2f}. Growth of {growth:.1%} at a bargain price."
    elif peg < 1.0:
        verdict = "Buy"
        grade = "B"
        score = 80
        insight = f"Good PEG of {peg:.2f}. Reasonable price for {growth:.1%} growth."
    elif peg < 1.5:
        verdict = "Fair"
        grade = "C"
        score = 60
        insight = f"PEG of {peg:.2f} is fair. Not a bargain, but not overpriced."
    elif peg < 2.0:
        verdict = "Expensive"
        grade = "D"
        score = 40
        insight = f"PEG of {peg:.2f} suggests overvaluation relative to growth."
    else:
        verdict = "Avoid"
        grade = "F"
        score = 20
        insight = f"PEG of {peg:.2f} is too high. Price doesn't justify growth."
    
    return InvestmentLens(
        philosopher="Lynch",
        score=score,
        grade=grade,
        key_metric=f"PEG: {peg:.2f} ({category})",
        verdict=verdict,
        insight=insight
    )


def _create_fisher_lens(metrics: Dict[str, Any]) -> InvestmentLens:
    """Create Fisher's perspective on the investment."""
    sales_cagr = metrics.get('sales_cagr', 0)
    margin_trend = metrics.get('margin_trend', 'Unknown')
    growth_quality = metrics.get('growth_quality_score', 50)
    
    score = growth_quality
    
    if sales_cagr is None:
        return InvestmentLens(philosopher="Fisher", score=0, grade="N/A",
                              key_metric="Sales CAGR unavailable", verdict="Unknown growth",
                              insight="Current revenue unavailable")
    if sales_cagr >= 0.15 and margin_trend == "Improving":
        verdict = "Excellent Growth"
        grade = "A"
        insight = f"Strong {sales_cagr:.1%} sales growth with improving margins. Fisher ideal."
    elif sales_cagr >= 0.10:
        verdict = "Good Growth"
        grade = "B" if margin_trend != "Declining" else "C"
        insight = f"Solid {sales_cagr:.1%} sales growth. Margins are {margin_trend.lower()}."
    elif sales_cagr >= 0.05:
        verdict = "Moderate Growth"
        grade = "C"
        insight = f"Moderate {sales_cagr:.1%} growth. Fisher would want more."
    else:
        verdict = "Slow/No Growth"
        grade = "D" if sales_cagr > 0 else "F"
        insight = f"Minimal growth ({sales_cagr:.1%}). Not a Fisher-style investment."
    
    return InvestmentLens(
        philosopher="Fisher",
        score=score,
        grade=grade,
        key_metric=f"Sales CAGR: {sales_cagr:.1%}",
        verdict=verdict,
        insight=insight
    )


def _cost(value_ratio: Optional[float]) -> str:
    """Price as cents for each 1 euro of middle value. Rounded up, so a price just over
    a limit never reads as meeting it."""
    if value_ratio is None:
        return "unknown"
    return f"{math.ceil(round(value_ratio * 1000, 6)) / 10:.1f}c for each €1 of middle value"


def _long_payback(years: float) -> str:
    """Rounded up, so a payback just over the limit never reads as meeting it."""
    return f"{math.ceil(round(years * 10, 6)) / 10:.1f}"


def _share_of_cautious(mos_ratio: float) -> str:
    """Price against the cautious value, rounded up for the same reason as _cost."""
    if not math.isfinite(mos_ratio):
        return "unknown"
    return f"{math.ceil(round(mos_ratio * 1000, 6)) / 10:.1f}%"


BUY_SIDE = (InvestmentVerdict.STRONG_BUY, InvestmentVerdict.BUY, InvestmentVerdict.ACCUMULATE)


def _determine_verdict(
    has_mos: bool,
    quality_score: float,
    mos_ratio: Optional[float],
    confidence: Optional[str],
    mosee_score: float = None,
    years_to_payback: float = None,
    earnings_equity: float = None,
    value_ratio: Optional[float] = None,
    is_unmodeled_financial: bool = False,
    industry: str = None,
    num_valuation_methods: int = None,
    dropped_methods: Optional[Dict[str, List[str]]] = None,
    burns_cash: bool = False,
    profitable: bool = False,
    averaged_fcf: bool = False,
    research_reason: Optional[str] = None,
    survival: Optional[dict] = None,
    insurer: Optional[dict] = None,
) -> tuple:
    """
    Determine final investment verdict with rationale.

    Key principles:
    1. A buy needs a price at or below BUY_PRICE_FRACTION of the middle value
       (value_ratio is price / middle value), no more than MAX_BUY_OVER_CAUTIOUS
       times the cautious value (has_mos covers both), AND grade C or better.
    2. A stock that fails only the cautious part of (1) is WATCHLIST.
    3. REDUCE and SELL need a reason to leave: losses, a price over SELL_OVER_MIDDLE times
       the middle value, or a debt or cash check that fails outright (not one that is only
       unknown) at a price above the middle value. Any other stock that is not a buy is
       WATCHLIST (score 65 or more, near the cautious value) or HOLD.
    4. MOSEE score and years to payback are critical - high payback years = poor investment.

    MOSEE thresholds (on the middle value):
    - >= 0.15: Excellent (undervalued + strong earnings)
    - >= 0.10: Good
    - >= 0.05: Fair
    - < 0.05: Below Average - NEVER buy regardless of MoS

    Years to payback thresholds:
    - <= 15: Excellent
    - <= 25: Good
    - <= 50: Fair
    - > 50: Poor - NEVER buy regardless of MoS

    Returns:
        Tuple of (InvestmentVerdict, rationale_dict)
    """
    is_quality = quality_score >= 65
    buy_quality = quality_score >= MIN_BUY_QUALITY

    # Build rationale as we go through each gate
    gates = []
    thresholds = {
        "mosee_min": 0.05,
        "payback_max": 50,
        # The constants the buy decision uses — the disclosed threshold must match
        # the gate. The website tells old and new ratings apart by
        # buy_price_fraction: ratings without it used the cautious value.
        "buy_price_fraction": BUY_PRICE_FRACTION,
        "deep_discount_fraction": DEEP_DISCOUNT_FRACTION,
        "max_buy_over_cautious": MAX_BUY_OVER_CAUTIOUS,
        "min_buy_quality": MIN_BUY_QUALITY,
        "sell_over_middle": SELL_OVER_MIDDLE,
        "quality_min": 65,
        # Phase 1.7: a directional verdict requires >= this many valuation methods.
        "min_valuation_methods": MIN_VALUATION_METHODS,
    }

    if dropped_methods:
        thresholds["missing_input_cap"] = InvestmentVerdict.WATCHLIST.value
        reasons = "; ".join(f"{method} missing {', '.join(fields)}"
                            for method, fields in dropped_methods.items())
        gates.append({"gate": "Missing valuation inputs", "passed": False,
                      "detail": f"{reasons}. BUY side capped at WATCHLIST.",
                      "dropped_methods": dropped_methods})

    survival = survival or survival_checks()
    issues = [f"survival {status}: {name}" for name, status in survival["checks"].items()
              if status != "pass"]
    detail = ". ".join(issues) or "All survival checks passed"
    if survival.get("interest_cover_basis") == "inferred":
        detail += ". Interest cover: pass (estimated)"
        if survival.get("interest_cover_prior_debt_missing"):
            detail += ". Prior-year debt unavailable, used latest debt only"
    if survival.get("normal_leverage_basis") == "net cash":
        detail += ". Normal leverage: pass (at least as much cash as debt)"
    if (survival.get("customers_money") or {}).get("doubtful"):
        issues.append("cash may be customers' money")
        detail += ". Cash may be customers' money, paid in advance"
    gates.append({"gate": "Survival", "passed": not issues, "detail": detail})
    if averaged_fcf:
        gates.append({"gate": "Average free cash flow",
                      "passed": survival["checks"]["cash runway"] == "pass",
                      "detail": "DCF uses average free cash flow after a negative year. "
                                "It does not count towards coverage."
                                + (" survival unknown: cash runway"
                                   if survival["checks"]["cash runway"] == "unknown" else "")})

    def _finalize(verdict, summary):
        """
        Phase 1.7 method-coverage cap: a directional verdict needs at least
        MIN_VALUATION_METHODS independent valuation methods. With fewer, BUY-side
        outcomes are capped to WATCHLIST and bearish outcomes to HOLD, with a
        disclosed gate. Disclosure lives with the decision (registry #2).
        """
        nonlocal gates
        v = verdict
        capped = False
        if num_valuation_methods is not None and num_valuation_methods < MIN_VALUATION_METHODS:
            original = v
            if v in (InvestmentVerdict.STRONG_BUY, InvestmentVerdict.BUY, InvestmentVerdict.ACCUMULATE):
                v = InvestmentVerdict.WATCHLIST
                capped = True
            elif v in (InvestmentVerdict.SELL, InvestmentVerdict.REDUCE, InvestmentVerdict.AVOID):
                v = InvestmentVerdict.HOLD
                capped = True
            if capped:
                gates.append({
                    "gate": "Valuation Method Coverage",
                    "passed": False,
                    "detail": f"Single valuation method ({num_valuation_methods} of {MIN_VALUATION_METHODS} required) — directional verdict {original.value} capped to {v.value}",
                })
                summary = (
                    f"{v.value}: {original.value} capped — single valuation method; a "
                    f"directional verdict requires >= {MIN_VALUATION_METHODS} independent "
                    f"methods. " + summary
                )
            else:
                gates.append({
                    "gate": "Valuation Method Coverage",
                    "passed": False,
                    "detail": f"Only {num_valuation_methods} valuation method(s); >= {MIN_VALUATION_METHODS} required for a directional verdict",
                })
        else:
            detail = (
                f"{num_valuation_methods} valuation methods (>= {MIN_VALUATION_METHODS})"
                if num_valuation_methods is not None else "valuation method count unavailable"
            )
            gates.append({"gate": "Valuation Method Coverage", "passed": True, "detail": detail})
        if dropped_methods and v in (InvestmentVerdict.STRONG_BUY, InvestmentVerdict.BUY,
                                     InvestmentVerdict.ACCUMULATE):
            v = InvestmentVerdict.WATCHLIST
            summary = f"WATCHLIST: {reasons}."
        buy_side = verdict in (InvestmentVerdict.STRONG_BUY, InvestmentVerdict.BUY,
                               InvestmentVerdict.ACCUMULATE)
        research_cap = bool(research_reason and buy_side)
        survival_cap = bool(issues and buy_side)
        if research_cap:
            gates.append({"gate": "Earnings history", "passed": False, "detail": research_reason})
        if survival_cap or research_cap:
            v = InvestmentVerdict.WATCHLIST
            details = [research_reason] if research_cap else []
            if survival_cap:
                details.extend(issues)
                if averaged_fcf:
                    details.append("DCF uses average free cash flow")
            summary = "WATCHLIST: " + ". ".join(details)
        rationale = {"gates": gates, "thresholds": thresholds, "summary": summary,
                     "research_cap": research_cap, "survival_cap": survival_cap}
        return v, rationale

    if is_unmodeled_financial:
        # Phase 1.6 disclosure: financial-sector verdicts are capped at WATCHLIST.
        thresholds["unmodeled_financial_verdict_cap"] = InvestmentVerdict.WATCHLIST.value

    # Gate 1: Data Quality
    if confidence == "SPECULATIVE":
        gates.append({
            "gate": "Data Quality",
            "passed": False,
            "detail": f"Confidence is SPECULATIVE — insufficient data for analysis"
        })
        rationale = {
            "gates": gates,
            "thresholds": thresholds,
            "summary": "INSUFFICIENT DATA: Confidence level is SPECULATIVE. Not enough reliable data to make a recommendation."
        }
        if burns_cash:
            rationale["summary"] += " Company burns cash on average."
            gates.append({"gate": "Cash burn", "passed": False,
                          "detail": "Company burns cash on average. DCF excluded."})
        return InvestmentVerdict.INSUFFICIENT_DATA, rationale

    gates.append({
        "gate": "Data Quality",
        "passed": True,
        "detail": ("Sufficient statement inputs" if is_unmodeled_financial
                   else f"Confidence: {confidence} (not SPECULATIVE)")
    })

    if is_unmodeled_financial and insurer and insurer['status'] == 'valued':
        # Never a direction, in either sense: what we cannot see is what sinks insurers.
        gates.append({"gate": "Insurer value", "passed": True,
                      "detail": f"Price is {mos_ratio:.0%} of the cautious value, from book value and "
                                f"return on equity over {insurer['years'][0]}-{insurer['years'][1]}. "
                                f"Profit-to-book check: {insurer['profit_check']}"})
        gates.append({"gate": "Reserves and solvency", "passed": False, "detail": insurer['caveat']})
        return InvestmentVerdict.WATCHLIST, {
            "gates": gates, "thresholds": thresholds,
            "summary": f"WATCHLIST: valued on book value and return on equity. {insurer['caveat']}"
        }

    if is_unmodeled_financial:
        detail = (f"Insurer not valued: {insurer['reason']}" if insurer
                  else f"Sector not modelled — {industry or 'unsupported industry'}")
        gates.append({"gate": "Sector Model Fit", "passed": False, "detail": detail})
        return InvestmentVerdict.WATCHLIST, {
            "gates": gates, "thresholds": thresholds, "summary": f"WATCHLIST: {detail}"
        }

    # Gate 2: Earnings Power
    has_poor_earnings_power = False
    earnings_details = []

    # Loss-makers and data-poor stocks must NOT slip through. When earnings power
    # can't be established (negative average earnings, or no earnings data at all),
    # mosee_score/years_to_payback are None and the threshold checks below are
    # skipped — without these explicit branches the gate would pass with
    # "Acceptable earnings power" and hand a loss-maker a BUY/ACCUMULATE verdict.
    # A NaN earnings_equity (e.g. get_earnings_equity divided by a NaN market cap
    # from yfinance) must NOT slip through: float('nan') <= 0 is False and NaN is
    # not None, so without this explicit check a NaN would skip both branches and
    # the gate would pass as if earnings power were fine. Treat NaN the same as
    # an unknown/absent value.
    ee_is_nan = False
    if earnings_equity is not None:
        try:
            ee_is_nan = math.isnan(earnings_equity)
        except (TypeError, ValueError):
            ee_is_nan = False

    if earnings_equity is None or ee_is_nan:
        has_poor_earnings_power = True
        earnings_details.append("Earnings power unknown")
    elif earnings_equity <= 0:
        has_poor_earnings_power = True
        earnings_details.append("Negative average earnings")

    if mosee_score is not None and mosee_score <= 0:
        has_poor_earnings_power = True
        earnings_details.append("No usable value to set the earnings against")
    elif mosee_score is not None and mosee_score < 0.05:
        has_poor_earnings_power = True
        earnings_details.append(f"MOSEE score {mosee_score:.3f} < 0.05 threshold")

    if years_to_payback is not None and years_to_payback > 50:
        has_poor_earnings_power = True
        earnings_details.append(f"Years to payback {_long_payback(years_to_payback)} > 50 year threshold")

    if has_poor_earnings_power:
        gates.append({
            "gate": "Earnings Power",
            "passed": False,
            "detail": "; ".join(earnings_details) + " — poor earnings power blocks any BUY rating"
        })
    else:
        ep_parts = []
        if mosee_score is not None:
            ep_parts.append(f"MOSEE {mosee_score:.3f} >= 0.05")
        if years_to_payback is not None:
            ep_parts.append(f"payback {years_to_payback:.1f} yrs <= 50")
        if burns_cash:
            ep_parts.append("MOSEE score not tested: no cautious value")
        gates.append({
            "gate": "Earnings Power",
            "passed": True,
            "detail": ", ".join(ep_parts) if ep_parts else "Acceptable earnings power"
        })

    # A known loss. Weak earnings FOR THE PRICE, or no earnings figure at all, are different:
    # they block a buy, but are no reason to sell.
    losing = earnings_equity is not None and not ee_is_nan and earnings_equity <= 0

    if burns_cash:
        gates.append({"gate": "Cash burn", "passed": False,
                      "detail": "Company burns cash on average. DCF excluded. No cautious value."})
        if losing and mos_ratio is not None and mos_ratio > 1:
            verdict = InvestmentVerdict.REDUCE if is_quality or mos_ratio <= 1.5 else InvestmentVerdict.SELL
            return _finalize(verdict, f"{verdict.value}: Poor earnings power and burns cash.")
        if has_poor_earnings_power and profitable and mos_ratio is not None and mos_ratio > 1:
            weak = ("its average earnings are unknown" if earnings_equity is None or ee_is_nan
                    else "earnings are too low for the price")
            return _finalize(InvestmentVerdict.HOLD, f"HOLD: Makes money but burns cash, and {weak}. "
                             "There is no value to judge the price against.")
        if profitable:
            return _finalize(InvestmentVerdict.WATCHLIST, "WATCHLIST: burns cash — investing heavily: research only")
        return _finalize(InvestmentVerdict.INSUFFICIENT_DATA,
                         "INSUFFICIENT DATA: burns cash without positive latest earnings")

    # Gate 3: the buy price. Gate 4: quality.
    cost = _cost(value_ratio)
    shown_quality = f"{math.floor(quality_score * 10) / 10:.1f}"  # rounded down: 59.96 is not 60
    gates.append({
        "gate": "Margin of Safety",
        "passed": has_mos,
        "detail": f"Price is {cost}. {BUY_PRICE_FRACTION * 100:.0f}c or less is needed to buy, and no more than "
                  f"{MAX_BUY_OVER_CAUTIOUS:.0%} of the cautious value (now {_share_of_cautious(mos_ratio)})"
    })
    gates.append({
        "gate": "Quality Check",
        "passed": buy_quality,
        "detail": f"Quality score {shown_quality}/100. {MIN_BUY_QUALITY} (grade C) or more is needed to buy"
    })

    if losing:
        if mos_ratio <= 1.0:
            verdict = InvestmentVerdict.WATCHLIST if is_quality else InvestmentVerdict.HOLD
            summary = f"{verdict.value}: {'Quality company' if is_quality else 'Company'} (score {quality_score:.0f}) but poor earnings power ({'; '.join(earnings_details)}). Even below the cautious value, earnings are too low to justify a BUY."
        elif mos_ratio <= 1.5:
            verdict = InvestmentVerdict.REDUCE
            summary = f"REDUCE: Poor earnings power, and the price is {mos_ratio:.0%} of the cautious value. Consider trimming."
        else:
            verdict = InvestmentVerdict.SELL if not is_quality else InvestmentVerdict.REDUCE
            summary = f"{verdict.value}: Poor earnings power, and the price is {mos_ratio:.0%} of the cautious value."

        return _finalize(verdict, summary)

    # Standard verdict logic for stocks with acceptable earnings power
    if has_mos and buy_quality and not has_poor_earnings_power:
        deep = value_ratio <= DEEP_DISCOUNT_FRACTION
        if is_quality:
            verdict = InvestmentVerdict.STRONG_BUY if deep else InvestmentVerdict.BUY
        else:
            verdict = InvestmentVerdict.BUY if deep else InvestmentVerdict.ACCUMULATE
        summary = f"{verdict.value}: {'Quality company' if is_quality else 'Company'} (score {shown_quality}) at {cost}."
    elif (buy_quality and not has_poor_earnings_power and value_ratio is not None
          and value_ratio <= BUY_PRICE_FRACTION):
        # Under half the middle value but over the limit on the cautious one: the value is
        # too uncertain to buy yet, which is no reason to tell an owner to sell.
        verdict = InvestmentVerdict.WATCHLIST
        summary = (f"WATCHLIST: Price is {cost}, but {_share_of_cautious(mos_ratio)} of the "
                   f"cautious value. {MAX_BUY_OVER_CAUTIOUS:.0%} is the most a buy can cost.")
    else:  # Not a buy
        failed_checks = [name for name, status in survival["checks"].items() if status == "fail"]
        far_above = value_ratio is not None and value_ratio > SELL_OVER_MIDDLE
        company = f"{'Quality company' if is_quality else 'Company'} (score {shown_quality})"
        if far_above:
            verdict = InvestmentVerdict.REDUCE if is_quality else InvestmentVerdict.SELL
            summary = (f"{verdict.value}: {company}, but the price is far above its value: {cost}. "
                       + ("Consider trimming." if is_quality else "Exit position."))
        elif failed_checks and value_ratio is not None and value_ratio > 1:
            verdict = InvestmentVerdict.REDUCE
            summary = (f"REDUCE: {company} at {cost}, above its value, and it fails on {', '.join(failed_checks)}. "
                       "Consider trimming.")
        elif is_quality and mos_ratio <= 1.15:
            verdict = InvestmentVerdict.WATCHLIST
            summary = f"WATCHLIST: {company} at {cost}. Wait for the buy price."
        else:
            verdict = InvestmentVerdict.HOLD
            summary = f"HOLD: {company} at {cost}. Not cheap enough to buy, not dear enough to sell."
        if value_ratio is None:
            summary = f"{verdict.value}: {company}, but there is no usable value to judge the price against."
        elif verdict != InvestmentVerdict.REDUCE and not far_above:  # say what else stops a buy, or the price alone would seem to
            if has_poor_earnings_power:
                summary = f"{verdict.value}: {company} at {cost}, but poor earnings power ({'; '.join(earnings_details)})."
            elif has_mos:
                summary = (f"{verdict.value}: Price is {cost}, but quality (score {shown_quality}) is below the "
                           f"{MIN_BUY_QUALITY} (grade C) needed to buy.")

    return _finalize(verdict, summary)


def _generate_action_items(
    verdict: InvestmentVerdict,
    buy_below: Optional[float],
    current_price: float,
    ticker: str,
    has_mos: bool = False
) -> List[str]:
    """Generate specific action items based on verdict."""
    if buy_below is None:
        return []
    items = []

    if has_mos and verdict not in BUY_SIDE + (InvestmentVerdict.INSUFFICIENT_DATA,):
        return ["Price is low enough, but do not buy until the failed checks are resolved"]

    if verdict in [InvestmentVerdict.STRONG_BUY, InvestmentVerdict.BUY]:
        items.append(f"Consider initiating or adding to position in {ticker}")
        items.append("Review position sizing relative to portfolio")
    
    elif verdict == InvestmentVerdict.ACCUMULATE:
        items.append(f"Consider small position or adding on further weakness")
        items.append(f"Set alert for price drops below ${buy_below:.2f}")
    
    elif verdict == InvestmentVerdict.WATCHLIST:
        items.append(f"Add to watchlist - quality company but needs better price")
        items.append(f"Set price alert at ${buy_below:.2f} for margin of safety")
        items.append("Monitor quarterly results for any deterioration")
    
    elif verdict == InvestmentVerdict.HOLD:
        items.append("No action needed if already owned")
        items.append("Do not add at current prices")
    
    elif verdict == InvestmentVerdict.REDUCE:
        items.append("Consider trimming position if significantly overweight")
        items.append("Lock in some profits if position has appreciated substantially")
    
    elif verdict == InvestmentVerdict.SELL:
        items.append("Consider exiting position - overvalued with insufficient quality")
        items.append("Reallocate capital to better opportunities")
    
    elif verdict == InvestmentVerdict.AVOID:
        items.append("Do not invest - poor risk/reward")
    
    return items


def _verdict_survival(metrics: Dict[str, Any]) -> dict:
    if metrics.get('survival_checks'):
        return metrics['survival_checks']

    # Direct callers historically supplied only coverage and cash flow here.
    # Additional metrics must not lift their cap outside the inferred case.
    coverage = metrics.get('interest_coverage')
    fcf = metrics.get('free_cash_flow')
    if coverage is None and 'interest_expense' in metrics and metrics['interest_expense'] is None:
        result = survival_checks(
            interest_inputs=metrics, is_unmodeled_financial=bool(metrics.get('is_unmodeled_financial')),
            fcf_latest=fcf, total_debt=metrics.get('total_debt'),
            net_debt=metrics.get('net_debt'), current_ebitda=metrics.get('current_ebitda'),
            normal_ebitda=metrics.get('normal_ebitda'), cash_latest=metrics.get('cash_latest'))
        if result.get('interest_cover_basis') == 'inferred':
            return result
    return survival_checks(interest_coverage=coverage, fcf_latest=fcf)


def generate_mosee_intelligence(
    ticker: str,
    current_price: float,
    metrics: Dict[str, Any]
) -> MOSEEIntelligenceReport:
    """
    Generate complete MOSEE Intelligence Report.

    This is the main entry point for intelligent analysis.

    Args:
        ticker: Stock ticker symbol
        current_price: Current stock price
        metrics: Dictionary containing all calculated metrics

    Returns:
        MOSEEIntelligenceReport with full analysis
    """
    # Phase 2: compute BOTH the composite (attractiveness = cheapness+quality
    # blend, retained for display/ranking) AND the price-free BUSINESS quality.
    # quality_score/quality_grade — and every quality-driven gate, valuation
    # multiplier, range width, and confidence bonus — now key off business
    # quality, NOT the composite. This is what severs the price→"quality"→fair-
    # value circularity: price can no longer inflate the quality that inflates
    # the fair value that drives the verdict.
    composite = calculate_composite_score(ticker, metrics, InvestmentStyle.BALANCED)
    composite_score = composite.total_score

    business_quality = calculate_business_quality_score(metrics)
    quality_score = business_quality.total_score  # price-free business quality
    # ONE canonical grade scale (FIXED-REGISTRY #4) applied to the business score.
    quality_grade = _calculate_quality_grade(quality_score)

    earnings_classification = metrics.get('earnings_classification', 'Unknown')

    # Build range-based valuation
    survival = _verdict_survival(metrics)
    book_roe = metrics.get('roe')
    valuation_metrics = {
        'survival_checks': survival,
        'eps': metrics.get('eps', 0),
        'book_value_per_share': metrics.get('book_value_per_share', 0),
        # roe is None when equity <= 0/unknown (Phase 1.3) — coalesce to 0.0, NOT
        # 0.10. quant-reviewer condition: 0.10 lands on create_book_value_range's
        # roe_multiple = 1.5 (+50% on the book leg from MISSING data), whereas
        # 0.0 lands on max(0.5, 1.0 + 0*5) = 1.0. Unknown ROE must never inflate
        # fair value above the roe=0.0 result — 0.0 is the conservative, non-
        # fabricating default (identical to the pre-Phase-1 roe==0.0 behaviour).
        'roe': book_roe if book_roe is not None else 0.0,
        'earnings_growth': metrics.get('earnings_growth', 0),
        'free_cash_flow': metrics.get('free_cash_flow'),
        'average_free_cash_flow': metrics.get('average_free_cash_flow'),
        'book_retention_reason': metrics.get('book_retention_reason', 'three-year inputs unavailable'),
        'owner_earnings_per_share': metrics.get('owner_earnings_per_share', 0),
        'shares_outstanding': metrics.get('shares_outstanding', 1),
        'dropped_methods': metrics.get('dropped_methods'),
        'industry_pe': metrics.get('industry_pe', 15)
    }

    if outside_model(metrics):
        # Preserve the data gate without pricing an unsupported business. Insurers with a
        # long, clean record get a value (MOSEE/insurers.py) but never a direction.
        count = len(available_methods(valuation_metrics))
        insurer = value_insurer({**metrics, 'ticker': ticker, 'current_price': current_price})
        valuation = mos_ratio = None
        if insurer and insurer['status'] == 'valued' and count >= MIN_VALUATION_METHODS:
            valuation = CompositeValuationRange.from_single_method(ticker, ValuationRange(
                conservative=insurer['conservative'], base=insurer['base'], optimistic=insurer['optimistic'],
                method="Insurer Book Value", confidence=ValueConfidence.LOW, assumptions=insurer), quality_score)
            mos_ratio = valuation.margin_of_safety(current_price)
        verdict, rationale = _determine_verdict(
            False, quality_score, mos_ratio,
            "SPECULATIVE" if count < MIN_VALUATION_METHODS else None,
            is_unmodeled_financial=True, survival=survival,
            industry=metrics.get('industry'), num_valuation_methods=count,
            dropped_methods=metrics.get('dropped_methods'), insurer=insurer)
        concern = ("Sector not modelled" if insurer is None else insurer['caveat'] if valuation
                   else f"Insurer not valued: {insurer.get('reason', 'too little data')}")
        return MOSEEIntelligenceReport(
            ticker=ticker, current_price=current_price, valuation=valuation,
            quality_score=quality_score, quality_grade=quality_grade,
            margin_of_safety=mos_ratio, has_margin_of_safety=False, buy_below_price=None,
            lenses=[], verdict=verdict, recommendation=rationale["summary"],
            confidence=valuation.composite_confidence.value if valuation else None,
            strengths=[], concerns=[concern], action_items=[],
            verdict_rationale=rationale, quality_breakdown=composite.to_dict(),
            composite_score=composite_score,
            business_quality_breakdown={**business_quality.to_dict(), "grade": quality_grade})

    valuation = build_composite_valuation(ticker, valuation_metrics, quality_score)
    audit = metrics.get('earnings_audit', {})
    if audit.get('guard'):
        grades = list(ValueConfidence)  # strongest first
        valuation.composite_confidence = max(valuation.composite_confidence,
                                             ValueConfidence(audit['module_confidence']), key=grades.index)

    # Calculate margin of safety
    mos_ratio = valuation.margin_of_safety(current_price)
    # The buy price comes from the middle value. It is withheld when there is no
    # positive cautious value: a downside of nothing is not a margin of safety.
    middle = valuation.composite_base
    # Rounded so that a price exactly on a limit is not pushed over it by float division.
    value_ratio = (round(current_price / middle, 12) if mos_ratio is not None and math.isfinite(mos_ratio)
                   and _finite_positive(middle) and _finite_positive(current_price) else None)
    has_mos = (value_ratio is not None and value_ratio <= BUY_PRICE_FRACTION
               and round(mos_ratio, 12) <= MAX_BUY_OVER_CAUTIOUS)
    buy_below = None if value_ratio is None else min(
        middle * BUY_PRICE_FRACTION, valuation.composite_conservative * MAX_BUY_OVER_CAUTIOUS)

    # Calculate MOSEE score and years to payback
    # Earnings equity = Net Income / Market Cap (how much of market cap you earn per year)
    earnings_equity = metrics.get('earnings_equity')
    market_cap = metrics.get('market_cap')
    net_income = metrics.get('net_income')

    # Calculate earnings equity if not provided but we have the components
    if earnings_equity is None and market_cap and net_income and market_cap > 0:
        earnings_equity = net_income / market_cap

    # MOSEE score = (middle value / price) * earnings_equity
    # Higher is better: combines value (MoS) with earnings power
    mosee_score = None
    years_to_payback = None

    if earnings_equity is not None and earnings_equity > 0:
        if value_ratio is not None and value_ratio > 0:
            mosee_score = round(earnings_equity / value_ratio, 12)
        elif mos_ratio is not None:
            mosee_score = 0.0  # no positive value to set the earnings against: fails the gate
        years_to_payback = min(1 / earnings_equity, 999)  # Cap at 999 years to prevent extreme values

    # Create multi-lens perspectives
    # The Buffett display lens keeps reading the COMPOSITE (its historical input);
    # it is a display-only perspective, not a verdict/valuation input, and is not
    # in Phase 2's switch list — passing business quality here would flip lens
    # grades with no attribution value.
    lenses = [
        _create_buffett_lens(metrics, composite_score),
        _create_lynch_lens(metrics),
        _create_fisher_lens(metrics)
    ]

    if mos_ratio is not None:
        lenses.insert(0, _create_graham_lens(metrics, mos_ratio))

    # Cash burn withholds the public margin. Retain the price comparison only
    # to distinguish an already bearish earnings verdict from HOLD.
    gate_ratio = mos_ratio
    if valuation.burns_cash and valuation.earnings_reference:
        gate_ratio = current_price / valuation.earnings_reference
    years = metrics.get('observed_income_years')
    research_reason = ("short history: research only"
                       if years is not None and years < MIN_YEARS_FOR_NORMALISATION else None)
    if metrics.get('normal_earnings_method') == 'normalisation refused':
        research_reason = "normalisation refused: research only"
    if audit.get('guard'):
        research_reason = "normal earnings above latest year: research only"
    if metrics.get('profit_from_eps'):
        research_reason = "latest profit worked out from EPS, full accounts not out yet: research only"
    verdict, verdict_rationale = _determine_verdict(
        has_mos,
        quality_score,
        gate_ratio,
        valuation.composite_confidence.value,
        mosee_score=mosee_score,
        years_to_payback=years_to_payback,
        earnings_equity=earnings_equity,
        value_ratio=value_ratio,
        is_unmodeled_financial=bool(metrics.get('is_unmodeled_financial')),
        industry=metrics.get('industry'),
        num_valuation_methods=valuation.method_count,
        burns_cash=valuation.burns_cash,
        profitable=_finite_positive(metrics.get('normal_earnings', metrics.get('net_income_latest'))),
        averaged_fcf=valuation.averaged_fcf,
        research_reason=research_reason, survival=survival,
        dropped_methods=metrics.get('dropped_methods'),
    )
    
    if buy_below is not None:  # decided here on unrounded values, so the site need not work it out
        verdict_rationale["buy_price_basis"] = "middle" if buy_below == middle * BUY_PRICE_FRACTION else "cautious"
    gates = verdict_rationale["gates"]
    if valuation.book_excluded:
        gates.append({"gate": "Book value", "passed": True,
                      "detail": "Quality-Adjusted Book Value excluded from the composite after three "
                                "years of low physical assets and high returns."})
    if valuation.ignored_methods:
        gates.append({"gate": "Cautious value", "passed": True,
                      "detail": "Excluded from the credible minimum but retained in the weighted mean: "
                                + ", ".join(valuation.ignored_methods)})

    if (verdict_rationale.get("survival_cap") or verdict_rationale.get("research_cap")
            or valuation.burns_cash or (has_mos and verdict not in BUY_SIDE + (InvestmentVerdict.INSUFFICIENT_DATA,))
            or (buy_below is None and verdict == InvestmentVerdict.WATCHLIST)
            or (valuation.averaged_fcf and verdict == InvestmentVerdict.WATCHLIST)):
        recommendation = verdict_rationale["summary"]
    elif verdict == InvestmentVerdict.STRONG_BUY:
        recommendation = f"Strong Buy - Quality business with excellent margin of safety"
    elif verdict == InvestmentVerdict.BUY:
        recommendation = f"Buy - Good value with adequate margin of safety"
    elif verdict == InvestmentVerdict.ACCUMULATE:
        recommendation = f"Accumulate - Building position, decent risk/reward"
    elif verdict == InvestmentVerdict.WATCHLIST:
        recommendation = f"Watchlist - Quality company, wait for price below ${buy_below:.2f}"
    elif verdict == InvestmentVerdict.HOLD:
        recommendation = f"Hold - Not a buy, and no reason to sell"
    elif verdict == InvestmentVerdict.REDUCE:
        recommendation = f"Reduce - Overvalued, consider trimming"
    elif verdict == InvestmentVerdict.SELL:
        recommendation = f"Sell - Significantly overvalued"
    elif verdict == InvestmentVerdict.AVOID:
        recommendation = f"Avoid - Poor risk/reward profile"
    else:
        recommendation = "Insufficient data for recommendation"
    
    # Identify strengths and concerns
    strengths = []
    concerns = []
    
    if quality_score >= 70:
        strengths.append(f"High quality business (score: {quality_score:.0f})")
    # roe is None when equity <= 0/unknown (Phase 1.3) — no ROE strength, and an
    # honest concern (below) instead of a fabricated "Low ROE 0.0%".
    _roe = metrics.get('roe')
    if _roe is not None and _roe >= 0.15:
        strengths.append(f"Strong ROE of {_roe:.1%}")
    if (metrics.get('roic') or 0) >= 0.12:
        strengths.append(f"Excellent ROIC of {metrics['roic']:.1%}")
    if has_mos:
        strengths.append(f"At or below the buy price ({_cost(value_ratio)})")
    if metrics.get('peg_ratio') and metrics['peg_ratio'] < 1:
        strengths.append(f"Attractive PEG ratio of {metrics['peg_ratio']:.2f}")
    _ic = metrics.get('interest_coverage')
    if _ic is not None and _ic >= 5:
        strengths.append("Strong interest coverage - low debt risk")
    
    if valuation.burns_cash:
        concerns.append("Company burns cash on average.")
    elif not has_mos:
        concerns.append(f"Above the buy price - costs {_cost(value_ratio)}, "
                        f"and {_share_of_cautious(mos_ratio)} of the cautious value"
                        if value_ratio is not None else "No buy price - no usable price or value")
    if quality_score < 50:
        concerns.append(f"Below average quality (score: {quality_score:.0f})")
    # debt_to_equity is None when equity <= 0/unknown (Phase 1.3) — a negative-
    # equity company has no meaningful D/E; flag it honestly, never as inf/high.
    _de = metrics.get('debt_to_equity')
    if _de is not None and _de > 1:
        concerns.append(f"High debt to equity: {_de:.2f}")
    # roe None (negative/unknown equity) → honest concern, not "Low ROE 0.0%".
    if _roe is None:
        concerns.append("Negative equity — ROE not meaningful")
    elif _roe < 0.10:
        concerns.append(f"Low ROE of {_roe:.1%}")
    if metrics.get('earnings_growth', 0) < 0:
        concerns.append(f"Declining earnings ({metrics.get('earnings_growth', 0):.1%} growth)")

    # Cyclicality concerns
    if earnings_classification == 'Cyclical':
        concerns.append("Cyclical earnings pattern — projections use normalized (average) earnings")
    elif earnings_classification == 'Turnaround':
        concerns.append("Turnaround company — recovering from losses, high uncertainty")
    elif earnings_classification == 'Distressed':
        concerns.append("Distressed earnings — persistent losses or extreme volatility")

    r_squared = metrics.get('projection_r_squared')
    if r_squared is not None and r_squared < 0.3:
        concerns.append(f"Low projection reliability (R²={r_squared:.2f}) — earnings too volatile to forecast")

    # MOSEE and years to payback concerns
    if years_to_payback is not None and years_to_payback > 50:
        concerns.append(f"Extremely high years to payback ({_long_payback(years_to_payback)} years) - poor earnings power relative to price")
    elif years_to_payback is not None and years_to_payback > 25:
        concerns.append(f"High years to payback ({years_to_payback:.0f} years)")

    if mosee_score is not None and 0 < mosee_score < 0.05:
        concerns.append(f"Low MOSEE score ({mosee_score:.3f}) - poor combination of value and earnings")

    # MOSEE and years to payback strengths
    if mosee_score is not None and mosee_score >= 0.15:
        strengths.append(f"Excellent MOSEE score ({mosee_score:.3f}) - strong value and earnings")
    elif mosee_score is not None and mosee_score >= 0.10:
        strengths.append(f"Good MOSEE score ({mosee_score:.3f})")

    if years_to_payback is not None and years_to_payback <= 15:
        strengths.append(f"Fast payback ({years_to_payback:.1f} years)")

    # Generate action items
    action_items = (["Review additional annual statements before considering an investment."]
                    if verdict_rationale.get("research_cap")
                    else _generate_action_items(verdict, buy_below, current_price, ticker, has_mos))

    if verdict_rationale.get("survival_cap"):
        action_items = ["Review debt, interest costs and available cash before investing."]

    # Business-quality breakdown payload; stamp the ONE canonical grade (registry
    # #4) onto it so the web/PDF surfaces have a grade without inventing a scale.
    business_quality_breakdown = business_quality.to_dict()
    business_quality_breakdown['grade'] = quality_grade

    return MOSEEIntelligenceReport(
        ticker=ticker,
        current_price=current_price,
        valuation=valuation,
        quality_score=quality_score,
        quality_grade=quality_grade,
        margin_of_safety=mos_ratio,
        has_margin_of_safety=has_mos,
        buy_below_price=buy_below,
        lenses=lenses,
        verdict=verdict,
        recommendation=recommendation,
        confidence=valuation.composite_confidence.value,
        strengths=strengths,
        concerns=concerns,
        action_items=action_items,
        verdict_rationale=verdict_rationale,
        quality_breakdown=composite.to_dict(),
        composite_score=composite_score,
        business_quality_breakdown=business_quality_breakdown
    )


# Guardrail constants for the implied-return screen.
_IMPLIED_RETURN_HORIZON_YEARS = 5
_DIVIDEND_YIELD_CAP = 0.10        # clamp dividend yield to [0, 10%]
_IMPLIED_RETURN_CEILING = 0.40    # > 40%/yr is a data artifact, not a real return


def _finite_positive(value) -> bool:
    """True only for a finite, strictly-positive number (rejects None/NaN/Inf/<=0)."""
    if value is None:
        return False
    try:
        if math.isnan(value) or not math.isfinite(value):
            return False
    except (TypeError, ValueError):
        return False
    return value > 0


def return_dividend_yield(metrics: Dict[str, Any]) -> float:
    """
    The dividend yield counted in the expected return: what was paid over the last 12 months
    (MOSEE/scoring/dividends.py), between 0 and 10%.

    Zero, not the average of past years, where there is no yield to trust: the company has
    stopped paying, or the accounts do not back up the payments. The return is then the
    price part alone, which can only be too low.
    """
    dividends = (metrics or {}).get('dividends') or {}
    paid = dividends.get('yield_now') if dividends.get('checked') else None
    return min(float(paid), _DIVIDEND_YIELD_CAP) if _finite_positive(paid) else 0.0


def compute_implied_annual_return(
    report: "MOSEEIntelligenceReport",
    metrics: Dict[str, Any],
) -> Optional[float]:
    """
    Implied annualised return from buying at the current price and converging to
    the composite BASE fair value over a 5-year horizon, plus a clamped dividend yield.

        implied_annual_return = (composite_base / current_price) ** (1/5) - 1
                                + return_dividend_yield(metrics)

    composite_base already embeds growth internally (it is built from the growth-
    aware lenses), so dividends are the only legitimate additive term, and the
    price-convergence component is geometric (not arithmetic).

    Returns a decimal fraction (e.g. 0.15 = 15%/yr), or None when the inputs are
    too unreliable to screen on. None is returned (never 0, never a fallback) when
    ANY of the following hold:
      - current_price is None/NaN/<= 0
      - composite_base <= 0 or composite_conservative <= 0
      - the composite range is inverted (conservative > base or optimistic < base)
      - valuation confidence is SPECULATIVE
      - fewer than 2 individual valuation methods backed the composite
      - the verdict is INSUFFICIENT DATA
      - earnings_classification == 'Distressed'
      - the computed return exceeds the 40%/yr data-artifact ceiling
    """
    if report is None or report.valuation is None:
        return None
    # An insurer's value is for reading, not for screening on.
    if outside_model(metrics or {}):
        return None

    valuation = report.valuation
    current_price = report.current_price

    # Price must be a usable positive number.
    if not _finite_positive(current_price):
        return None

    composite_base = valuation.composite_base
    composite_conservative = valuation.composite_conservative
    composite_optimistic = valuation.composite_optimistic

    # Both legs that anchor the screen must be positive.
    if not _finite_positive(composite_base) or not _finite_positive(composite_conservative):
        return None

    # Reject inverted ranges (a corrupt valuation, not a real opportunity).
    if composite_conservative > composite_base or composite_optimistic < composite_base:
        return None

    # Confidence / coverage gates.
    if valuation.composite_confidence == ValueConfidence.SPECULATIVE:
        return None
    if valuation.method_count < MIN_VALUATION_METHODS:
        return None
    # Passing runway still does not make an averaged cash flow a return forecast.
    if valuation.averaged_fcf:
        return None
    # Nor may earnings above the latest year.
    if ((metrics or {}).get('earnings_audit') or {}).get('guard'):
        return None

    # Verdict / classification gates.
    if report.verdict == InvestmentVerdict.INSUFFICIENT_DATA:
        return None
    if metrics.get('earnings_classification') == 'Distressed':
        return None

    dividend = return_dividend_yield(metrics)

    price_convergence = (composite_base / current_price) ** (1 / _IMPLIED_RETURN_HORIZON_YEARS) - 1
    implied_annual_return = price_convergence + dividend

    # Data-artifact ceiling: anything above 40%/yr is almost certainly bad data.
    if implied_annual_return > _IMPLIED_RETURN_CEILING:
        return None

    return implied_annual_return
