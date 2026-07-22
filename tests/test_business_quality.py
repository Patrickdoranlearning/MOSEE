"""
Phase 2.1 — price-free business-quality score.

Pins: weights sum to 1.0, score bounds, None-safety, a hand-computed fixture,
and the CIRCULARITY SEVERANCE guarantee (perturbing any price-derived field
moves the business-quality score by EXACTLY 0).
"""

import copy
import math

import pytest

from MOSEE.scoring.business_quality import (
    DIMENSION_WEIGHTS,
    calculate_business_quality_score,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _yearly(values, start_year=2015):
    return [{"year": start_year + i, "value": float(v)} for i, v in enumerate(values)]


def _high_quality_metrics():
    """A durable compounder: consistent high ROE/ROIC, fat margins, buybacks."""
    ni = [10, 11, 12.5, 14, 15.5, 17, 19, 21, 23, 25]           # growing earnings
    equity = [50, 52, 55, 58, 60, 63, 66, 70, 74, 78]           # ROE ~15-32%
    ebit = [14, 15, 17, 19, 21, 23, 26, 29, 32, 35]
    debt = [20, 20, 20, 20, 20, 20, 20, 20, 20, 20]
    revenue = [100, 112, 125, 140, 156, 174, 194, 216, 240, 267]  # ~11% CAGR
    gross_margin = [0.42, 0.42, 0.43, 0.43, 0.44, 0.44, 0.45, 0.45, 0.46, 0.46]
    shares = [100, 98, 96, 94, 92, 90, 88, 86, 84, 82]          # buybacks
    return {
        "financial_statements": {
            "balance_sheet": {
                "stockholders_equity": _yearly(equity),
                "total_debt": _yearly(debt),
            },
            "income_statement": {
                "net_income": _yearly(ni),
                "ebit": _yearly(ebit),
                "revenue": _yearly(revenue),
                "gross_margin": _yearly(gross_margin),
            },
        },
        "historical_shares_outstanding": _yearly(shares),
        "sales_cagr": 0.11,
        "margin_trend_score": 0.3,
        "rd_intensity": 0.06,
        "sga_ratio": 0.18,
        "free_cash_flow": 26.0,
        "net_income": 20.0,
        "debt_to_equity": 0.25,
        "interest_coverage": 18.0,
        "earnings_classification": "Steady Compounder",
        "earnings_cv": 0.12,
        "employee_count": 50000,
        "insider_held": 0.08,
        "institutional_held": 0.65,
        # --- PRICE-DERIVED fields (business quality must IGNORE all of these) ---
        "current_price": 200.0,
        "pe_ratio": 28.0,
        "peg_ratio": 1.8,
        "earnings_yield": 0.036,
        "owner_earnings_yield": 0.04,
        "graham_mos": 2.1,
        "market_cap": 3_000_000_000_000,
        "earnings_equity": 0.035,
    }


# ---------------------------------------------------------------------------
# Weights, bounds, grade scale
# ---------------------------------------------------------------------------

def test_dimension_weights_sum_to_one():
    assert abs(sum(DIMENSION_WEIGHTS.values()) - 1.0) < 1e-9


def test_score_within_bounds_across_fixtures():
    for metrics in (_high_quality_metrics(), {}, {"financial_statements": {}}):
        bq = calculate_business_quality_score(metrics)
        assert 0.0 <= bq.total_score <= 100.0
        # per-dimension bounds
        for d in bq.dimensions:
            assert 0.0 <= d.score <= 100.0
        # weights still sum to 1.0 on the emitted dimensions
        assert abs(sum(d.weight for d in bq.dimensions) - 1.0) < 1e-9


def test_high_quality_scores_high():
    bq = calculate_business_quality_score(_high_quality_metrics())
    assert bq.total_score >= 65, f"durable compounder should clear the quality gate, got {bq.total_score}"
    # returns persistence must be evidenced, not neutral
    persistence = bq.persistence
    assert persistence.get("roe_total_years", 0) >= 5
    assert persistence.get("roic_total_years", 0) >= 5


# ---------------------------------------------------------------------------
# None-safety & hand-computed anchor
# ---------------------------------------------------------------------------

def test_none_safety_no_crash():
    noisy = {
        "financial_statements": {
            "balance_sheet": {"stockholders_equity": None, "total_debt": [{"year": 2020, "value": None}]},
            "income_statement": {"net_income": None, "ebit": None, "revenue": None, "gross_margin": None},
        },
        "historical_shares_outstanding": None,
        "sales_cagr": None,
        "margin_trend_score": None,
        "rd_intensity": None,
        "sga_ratio": None,
        "free_cash_flow": None,
        "net_income": None,
        "debt_to_equity": None,
        "interest_coverage": None,
        "earnings_classification": None,
        "earnings_cv": None,
        "employee_count": None,
        "insider_held": None,
        "institutional_held": None,
    }
    bq = calculate_business_quality_score(noisy)
    assert 0.0 <= bq.total_score <= 100.0
    assert math.isfinite(bq.total_score)


def test_empty_dict_hand_computed_total():
    """
    With NO inputs, each dimension scores its data-absent default:
        returns_persistence 50, margin_power 25, growth_durability 50,
        capital_stewardship 0, earnings_quality 45, dilution 50,
        rd_operating_leverage 50, insider_employee 50
    Weighted:
        50*.22 + 25*.15 + 50*.15 + 0*.14 + 45*.12 + 50*.08 + 50*.08 + 50*.06
      = 11 + 3.75 + 7.5 + 0 + 5.4 + 4 + 4 + 3 = 38.65
    """
    bq = calculate_business_quality_score({})
    assert bq.total_score == pytest.approx(38.65, abs=0.01)


# ---------------------------------------------------------------------------
# CIRCULARITY SEVERANCE — the flagship Phase 2 guarantee
# ---------------------------------------------------------------------------

PRICE_FIELDS = [
    "current_price", "pe_ratio", "peg_ratio", "earnings_yield",
    "owner_earnings_yield", "graham_mos", "market_cap", "earnings_equity",
]


def test_price_perturbation_moves_business_quality_by_exactly_zero():
    base = _high_quality_metrics()
    baseline = calculate_business_quality_score(base).total_score

    for factor in (1.3, 0.7):  # +/- 30%
        perturbed = copy.deepcopy(base)
        for field in PRICE_FIELDS:
            if perturbed.get(field) is not None:
                perturbed[field] = perturbed[field] * factor
        got = calculate_business_quality_score(perturbed).total_score
        assert got == baseline, (
            f"business quality moved when price fields scaled by {factor}: "
            f"{got} != {baseline} — circularity NOT severed"
        )

    # Also perturb ALL price fields simultaneously to extreme values.
    wild = copy.deepcopy(base)
    for field in PRICE_FIELDS:
        wild[field] = 0.0001
    assert calculate_business_quality_score(wild).total_score == baseline


# ---------------------------------------------------------------------------
# Phase-2 quant gate — business quality must NOT lift a single-method ticker
# off SPECULATIVE (data sufficiency != business quality).
# ---------------------------------------------------------------------------

def test_single_method_high_quality_stays_speculative():
    from MOSEE.valuation_range import (
        CompositeValuationRange,
        ValuationRange,
        ValueConfidence,
    )

    single = ValuationRange(
        conservative=10.0, base=12.0, optimistic=14.0,
        method="book_value", confidence=ValueConfidence.MEDIUM,
    )
    # One valuation method, top-of-scale business quality.
    comp = CompositeValuationRange(
        ticker="TEST", individual_ranges=[single], quality_score=90.0
    )
    assert comp.composite_confidence == ValueConfidence.SPECULATIVE, (
        "business quality must not lift a single-method ticker off SPECULATIVE"
    )


def test_two_method_ticker_can_exceed_speculative():
    from MOSEE.valuation_range import (
        CompositeValuationRange,
        ValuationRange,
        ValueConfidence,
    )

    r1 = ValuationRange(10.0, 12.0, 14.0, "book_value", ValueConfidence.MEDIUM)
    r2 = ValuationRange(11.0, 12.5, 14.5, "dcf", ValueConfidence.MEDIUM)
    comp = CompositeValuationRange(
        ticker="TEST", individual_ranges=[r1, r2], quality_score=90.0
    )
    # With ≥2 methods the quality bonus is allowed and confidence clears SPECULATIVE.
    assert comp.composite_confidence != ValueConfidence.SPECULATIVE
