"""
quant-reviewer Condition 1 (MAJOR): unknown ROE must NEVER inflate the book
leg's fair value above the roe=0.0 result.

Trace: equity row missing/negative but BVPS positive → roe None → coalesced in
generate_mosee_intelligence. Coalescing to 0.10 landed on
create_book_value_range's roe_multiple = 1.5 (+50% from MISSING data); coalescing
to 0.0 lands on max(0.5, 1.0 + 0*5) = 1.0. The coalesce is pinned to 0.0.
"""
from MOSEE.valuation_range import create_book_value_range
from MOSEE.mosee_intelligence import generate_mosee_intelligence


def _book_leg_base(report):
    legs = [r for r in report.valuation.individual_ranges if 'Book' in r.method]
    assert legs, "book value leg missing from composite"
    return legs[0].base


def _metrics(roe):
    # Positive BVPS so the book leg is produced; equity unknown (roe None case).
    return {
        'graham_score': 3, 'graham_criteria_score': 3, 'graham_mos': 1.1,
        'pe_ratio': 16.0, 'pb_ratio': 1.2, 'current_ratio': 2.0,
        'roe': roe, 'roic': 0.12, 'debt_to_equity': None, 'interest_coverage': 6.0,
        'owner_earnings_yield': 0.06, 'peg_ratio': 1.0, 'earnings_growth': 0.05,
        'lynch_category': 'Stalwart', 'net_cash_per_share': 1.0, 'current_price': 100.0,
        'earnings_yield': 0.06, 'return_on_capital': 0.2, 'sales_cagr': 0.06,
        'margin_trend': 'Stable', 'margin_trend_score': 0.0, 'growth_quality_score': 55,
        'eps': 6.0, 'book_value_per_share': 50.0, 'free_cash_flow': 1e9,
        'shares_outstanding': 1e8, 'industry_pe': 15, 'earnings_equity': 0.06,
        'market_cap': 1e10, 'net_income': 6e8, 'dividend_yield': 0.01,
        'earnings_classification': 'Steady Compounder',
    }


def test_book_multiple_zero_roe_is_one():
    # roe=0.0 → max(0.5, 1.0 + 0*5) = 1.0 (before quality adj)
    r = create_book_value_range(50.0, 0.0, 60.0)
    r10 = create_book_value_range(50.0, 0.10, 60.0)
    assert r.assumptions['roe_multiple'] == 1.0
    assert r10.assumptions['roe_multiple'] == 1.5  # the +50% path 0.10 would hit


def test_unknown_roe_book_leg_not_above_zero_roe():
    base_none = _book_leg_base(generate_mosee_intelligence('X', 100.0, _metrics(None)))
    base_zero = _book_leg_base(generate_mosee_intelligence('X', 100.0, _metrics(0.0)))
    base_010 = _book_leg_base(generate_mosee_intelligence('X', 100.0, _metrics(0.10)))
    # Invariant: unknown ROE must not exceed the roe=0.0 book base.
    assert base_none <= base_zero
    # The coalesce is pinned to 0.0 → identical to roe=0.0, and strictly below the
    # 0.10 inflation path (regression guard against reverting the constant).
    assert base_none == base_zero
    assert base_none < base_010
