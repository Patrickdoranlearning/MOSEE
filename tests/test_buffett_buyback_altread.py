"""
Phase 1.4 — negative-equity-from-buybacks alternative Buffett read.

When equity is negative because of cumulative buybacks (AZO archetype), ROE/D-E
are None and the Buffett quality score is computed from the equity-free
dimensions (ROIC + interest coverage + owner-earnings), re-normalized to 100 —
so the business does not read as junk for lacking a meaningful ROE/D-E.
"""
from MOSEE.scoring.composite_score import calculate_buffett_score


def test_buyback_altread_renormalizes_equity_free_dimensions():
    # Strong ROIC (25) + strong IC (15) + strong owner-earnings (15) = 55 of 100.
    kwargs = dict(
        roe=None,               # negative equity → unknown
        roic=0.22,
        debt_to_equity=None,    # negative equity → unknown
        interest_coverage=12.0,
        owner_earnings_yield=0.11,
    )
    without = calculate_buffett_score(**kwargs, negative_equity_from_buybacks=False)
    with_altread = calculate_buffett_score(**kwargs, negative_equity_from_buybacks=True)

    # Without the alt read, the equity dimensions score 0 → capped at ~55.
    assert without.score == 55
    # With the alt read, the equity-free 55 re-normalizes to a full 100.
    assert with_altread.score == 100
    assert with_altread.score > without.score
    assert "equity_note" in with_altread.details


def test_altread_does_not_fabricate_quality_from_nothing():
    # Weak equity-free economics stay weak even with the alt read.
    kwargs = dict(
        roe=None,
        roic=0.02,               # 0 points
        debt_to_equity=None,
        interest_coverage=1.0,   # 0 points
        owner_earnings_yield=0.0,
    )
    with_altread = calculate_buffett_score(**kwargs, negative_equity_from_buybacks=True)
    assert with_altread.score == 0
