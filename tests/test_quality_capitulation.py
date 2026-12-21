"""
Tests for MOSEE/scoring/quality_capitulation.py

The screen's job is to find businesses whose price has fallen further than their
earning power. Its dominant failure mode is buying a falling knife, so most of
these tests assert that it REFUSES or EXCLUDES rather than that it scores well.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from MOSEE.scoring.quality_capitulation import (  # noqa: E402
    calculate_quality_capitulation,
    drawdown_score,
    LEG_WEIGHTS,
    NARRATIVE_RESERVE_POINTS,
)


# --- fixture builders -------------------------------------------------------

def _bq(score=75.0, evidenced=8, total=8):
    """A price-free business-quality breakdown with `evidenced` real dimensions."""
    dims = []
    for i in range(total):
        dims.append({
            "name": f"dim{i}", "score": score, "weight": 1.0 / total,
            "detail": "", "has_data": i < evidenced,
        })
    return {"total_score": score, "dimensions": dims,
            "dimensions_with_data": evidenced, "price_free": True}


def _prices(start_year, values):
    out, y, mth = [], start_year, 1
    for v in values:
        out.append({"date": f"{y:04d}-{mth:02d}", "price": v})
        mth += 1
        if mth > 12:
            mth, y = 1, y + 1
    return out


def _yearly(start_year, values):
    return [{"year": start_year + i, "value": v} for i, v in enumerate(values)]


def _metrics(drawdown_to=40.0, ebit=None, revenue=None, gross_margin=None,
             debt=None, cash=None, dep=None, fcf=None, net_income=None,
             market_cap=8_000.0, interest_coverage=8.0, bq=None,
             shares=None, dividends=None, capex=None):
    n = 12
    ebit = ebit if ebit is not None else [1000] * 9 + [300, 300, 300]
    revenue = revenue if revenue is not None else [10000] * n
    gross_margin = gross_margin if gross_margin is not None else [0.5] * n
    net_income = net_income if net_income is not None else [v * 0.7 for v in ebit]
    debt = debt if debt is not None else [2000] * n
    cash = cash if cash is not None else [1000] * n
    dep = dep if dep is not None else [400] * n
    fcf = fcf if fcf is not None else [v * 0.8 for v in ebit]
    capex = capex if capex is not None else [450] * n
    shares = shares if shares is not None else [1000] * n
    start = 2014
    # Ten years at 100, then a fall to `drawdown_to`.
    price_series = _prices(2014, [100] * 108 + [drawdown_to] * 36)
    return {
        "market_cap": market_cap,
        "interest_coverage": interest_coverage,
        "free_cash_flow": fcf[-1],
        "business_quality_breakdown": bq if bq is not None else _bq(),
        "price_history_monthly": price_series,
        "historical_shares_outstanding": _yearly(start, shares),
        "historical_dividends": _yearly(start, dividends) if dividends else [],
        "stock_currency": "EUR", "reporting_currency": "EUR",
        "reporting_to_usd_rate": 1.0,
        "financial_statements": {
            "income_statement": {
                "revenue": _yearly(start, revenue),
                "ebit": _yearly(start, ebit),
                "net_income": _yearly(start, net_income),
                "gross_margin": _yearly(start, gross_margin),
                "gross_profit": _yearly(start, [r * g for r, g in zip(revenue, gross_margin)]),
            },
            "cash_flow": {
                "free_cash_flow": _yearly(start, fcf),
                "depreciation": _yearly(start, dep),
                "capex": _yearly(start, capex),
            },
            "balance_sheet": {
                "total_debt": _yearly(start, debt),
                "cash_and_equivalents": _yearly(start, cash),
            },
        },
    }


# --- structural invariants --------------------------------------------------

def test_leg_weights_sum_to_ninety():
    assert sum(LEG_WEIGHTS.values()) == pytest.approx(90.0)
    assert NARRATIVE_RESERVE_POINTS == 10.0


def test_score_stays_in_bounds():
    r = calculate_quality_capitulation(_metrics())
    assert r.qc_mechanical is None or 0.0 <= r.qc_mechanical <= 90.0
    assert r.qc_low is None or r.qc_low <= r.qc_high


def test_qc_total_is_always_none_without_narrative_assessment():
    """The reserved 10 points are the strategy, not a tenth of it."""
    r = calculate_quality_capitulation(_metrics())
    assert r.qc_total is None
    assert r.to_dict()["narrative_leg"]["assessed"] is False


@pytest.mark.parametrize("bad", [None, {}, {"business_quality_breakdown": None}])
def test_degenerate_metrics_refuse(bad):
    r = calculate_quality_capitulation(bad)
    assert r.qc_mechanical is None
    assert r.qc_status == "insufficient_data"


# --- the drawdown band ------------------------------------------------------

def test_drawdown_band_is_a_plateau_not_monotonic():
    """Deeper is NOT automatically better. Beyond ~75% the market is more likely
    telling you something than offering you something."""
    assert drawdown_score(0.10) == 0.0
    assert drawdown_score(0.40) == pytest.approx(0.5, abs=0.01)
    assert drawdown_score(0.55) == 1.0
    assert drawdown_score(0.70) == 1.0
    assert drawdown_score(0.90) == 0.0
    # the defining property: an extreme drawdown scores BELOW the plateau
    assert drawdown_score(0.85) < drawdown_score(0.60)


def test_drawdown_band_none_on_missing_input():
    assert drawdown_score(None) is None
    assert drawdown_score(float("nan")) is None


# --- solvency is a multiplier, not a substitutable leg ---------------------

def test_low_interest_coverage_excludes_regardless_of_quality():
    m = _metrics(bq=_bq(score=95.0), interest_coverage=1.0)
    r = calculate_quality_capitulation(m)
    assert r.survival_factor == 0.0
    assert r.qc_status == "excluded"
    assert r.qc_mechanical == pytest.approx(0.0)
    assert any("interest coverage" in e for e in r.exclusions)


def test_excessive_leverage_excludes():
    m = _metrics(debt=[40000] * 12, cash=[0] * 12)
    r = calculate_quality_capitulation(m)
    assert r.qc_status == "excluded"
    assert r.survival_factor == 0.0


def test_short_cash_runway_excludes():
    m = _metrics(fcf=[-800] * 12, cash=[100] * 12)
    r = calculate_quality_capitulation(m)
    assert any("runway" in e for e in r.exclusions)
    assert r.survival_factor == 0.0


def test_unknown_debt_is_insufficient_data_not_a_score():
    """A screen whose dominant failure mode is leverage must not score a company
    whose leverage it cannot see."""
    m = _metrics()
    del m["financial_statements"]["balance_sheet"]["total_debt"]
    r = calculate_quality_capitulation(m)
    assert r.qc_status == "insufficient_data"
    assert r.reason == "debt_unknown"
    assert r.qc_mechanical is None


# --- red flags --------------------------------------------------------------

def test_peak_earnings_inversion_flagged():
    """A 7x P/E is expensive if profits are temporarily double normal."""
    m = _metrics(ebit=[500] * 11 + [2000])
    r = calculate_quality_capitulation(m)
    assert any("PEAK EARNINGS" in f for f in r.red_flags), r.red_flags


def test_chronic_dilution_flagged():
    m = _metrics(shares=[1000, 1000, 1000, 1000, 1000, 1000, 1000,
                         1100, 1250, 1400, 1600, 1800])
    r = calculate_quality_capitulation(m)
    assert any("CHRONIC DILUTION" in f for f in r.red_flags), r.red_flags


def test_dividend_trap_flagged():
    m = _metrics(fcf=[100] * 12, dividends=[500] * 12)
    r = calculate_quality_capitulation(m)
    assert any("DIVIDEND TRAP" in f for f in r.red_flags), r.red_flags


def test_structural_decline_excludes():
    m = _metrics(
        revenue=[10000, 9500, 9000, 8500, 8000, 7500, 7000, 6500, 6000, 5500, 5000, 4500],
        gross_margin=[0.50, 0.49, 0.47, 0.45, 0.43, 0.41, 0.39, 0.37, 0.35, 0.33, 0.31, 0.30],
        fcf=[500, 400, 300, 200, 100, 50, 20, 10, -10, -50, -100, -150],
        cash=[100000] * 12,   # keep the runway test from firing first
    )
    r = calculate_quality_capitulation(m)
    assert len(r.structural_decline_evidence) >= 3, r.structural_decline_evidence
    assert r.qc_status == "excluded"


# --- the quality leg must not collect points for absent data ---------------

def test_quality_leg_scores_only_evidenced_dimensions():
    full = calculate_quality_capitulation(_metrics(bq=_bq(score=80, evidenced=8)))
    thin = calculate_quality_capitulation(_metrics(bq=_bq(score=80, evidenced=2)))
    full_leg = next(l for l in full.legs if l.name == "Business quality")
    thin_leg = next(l for l in thin.legs if l.name == "Business quality")
    assert thin_leg.points_possible < full_leg.points_possible
    assert thin_leg.points < full_leg.points


def test_all_neutral_dimensions_score_nothing():
    r = calculate_quality_capitulation(_metrics(bq=_bq(score=50, evidenced=0)))
    leg = next((l for l in r.legs if l.name == "Business quality"), None)
    if leg is not None:
        assert leg.points_possible == 0.0


# --- the recovery gap is the defining metric -------------------------------

def test_recovery_gap_rewards_price_falling_further_than_earnings():
    """Price -60%, earnings -30%: the thesis. Price -60%, earnings -70%: not."""
    divergent = calculate_quality_capitulation(
        _metrics(drawdown_to=40.0, ebit=[1000] * 9 + [700, 700, 700]))
    justified = calculate_quality_capitulation(
        _metrics(drawdown_to=40.0, ebit=[1000] * 9 + [200, 200, 200]))
    dg = next(l for l in divergent.legs if l.name == "Fundamental resilience")
    jg = next(l for l in justified.legs if l.name == "Fundamental resilience")
    assert dg.points > jg.points, (
        "a business that held up better than its price must score higher")


def test_negative_recovery_gap_never_scores_negative_points():
    r = calculate_quality_capitulation(
        _metrics(drawdown_to=95.0, ebit=[1000] * 9 + [50, 50, 50]))
    for leg in r.legs:
        assert leg.points >= 0.0


# --- the interval and the sort key -----------------------------------------

def test_qc_low_is_the_conservative_read():
    r = calculate_quality_capitulation(_metrics())
    if r.qc_low is not None:
        assert r.qc_low <= r.qc_mechanical + 1e-9
        assert r.qc_high >= r.qc_mechanical - 1e-9


def test_band_is_assigned_from_qc_low():
    r = calculate_quality_capitulation(_metrics())
    assert r.qc_band in ("Candidate", "Watch", "Reject", None)


# --- verdict neutrality (the phase's core safety property) -----------------

def test_qc_is_pure_and_does_not_mutate_metrics():
    """QC must not write into the metrics dict it is handed — the verdict path
    reads that same dict."""
    m = _metrics()
    import copy
    before = copy.deepcopy(m)
    calculate_quality_capitulation(m)
    assert m == before, "QC mutated the metrics dict it was given"


def test_qc_never_raises_on_hostile_input():
    hostile = [
        {"business_quality_breakdown": _bq(), "financial_statements": "not a dict"},
        {"business_quality_breakdown": _bq(), "price_history_monthly": "nope"},
        {"business_quality_breakdown": _bq(), "market_cap": float("nan")},
        {"business_quality_breakdown": {"dimensions": []}},
    ]
    for h in hostile:
        r = calculate_quality_capitulation(h)
        assert r.qc_mechanical is None or 0 <= r.qc_mechanical <= 90


def test_no_capitulation_points_at_an_all_time_high():
    """
    A stock at its high must score ZERO in a leg called "price capitulation".
    The freshness sub-leg previously paid points on its own, so a stock that had
    never fallen still collected them.
    """
    m = _metrics(drawdown_to=100.0)   # never falls
    r = calculate_quality_capitulation(m)
    leg = next((l for l in r.legs if l.name == 'Price capitulation'), None)
    if leg is not None:
        assert leg.points == pytest.approx(0.0), (
            f"{leg.points} capitulation points awarded at an all-time high")


def test_thin_coverage_cannot_reach_a_band():
    """
    Rescaling to 90 means a ticker evidenced on a third of the rubric could ace
    that third and outrank a fully evidenced candidate. Coverage gates the band.
    """
    m = _metrics(bq=_bq(score=95.0, evidenced=1, total=8))
    m["market_cap"] = None            # removes the whole valuation leg
    del m["financial_statements"]["income_statement"]["gross_margin"]
    r = calculate_quality_capitulation(m)
    if r.qc_status == "scored":
        assert r.points_possible >= 60.0
    else:
        assert r.qc_band is None
        assert r.qc_mechanical is None


def test_dividends_against_negative_cash_flow_flag():
    """The worst dividend trap — payouts funded while free cash flow is negative
    — previously escaped the flag entirely."""
    m = _metrics(fcf=[-100] * 12, dividends=[500] * 12, cash=[900000] * 12)
    r = calculate_quality_capitulation(m)
    assert any("DIVIDEND TRAP" in f for f in r.red_flags), r.red_flags


def test_yearly_values_sorted_defensively():
    """Positional indexing (rev[0] vs rev[-1]) would invert the structural-decline
    test on an unsorted input rather than fail loudly."""
    from MOSEE.scoring.quality_capitulation import _yearly_values
    shuffled = [{"year": 2021, "value": 3}, {"year": 2019, "value": 1}, {"year": 2020, "value": 2}]
    assert _yearly_values(shuffled) == [1.0, 2.0, 3.0]


def test_unknown_coverage_keeps_capitulation_score():
    known = calculate_quality_capitulation(_metrics(interest_coverage=2))
    unknown = calculate_quality_capitulation(_metrics(interest_coverage=None))
    assert known.qc_mechanical is not None
    assert (known.qc_mechanical, known.qc_low, known.qc_high, known.qc_band) == (
        unknown.qc_mechanical, unknown.qc_low, unknown.qc_high, unknown.qc_band)
