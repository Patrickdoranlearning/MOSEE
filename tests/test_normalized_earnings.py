"""
Tests for MOSEE/fundamental_analysis/normalized_earnings.py

The module can fabricate earning power out of history, which makes it the most
dangerous code in the repo. These tests pin the refusals, not just the results:
most of them assert that the module declines to produce a number.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from MOSEE.fundamental_analysis.normalized_earnings import (  # noqa: E402
    calculate_normalized_earnings,
    MIN_YEARS_FOR_NORMALISATION,
)


def _yearly(start_year, values):
    return [{"year": start_year + i, "value": v} for i, v in enumerate(values)]


def _statements(revenue=None, ebit=None, net_income=None, gross_profit=None,
                fcf=None, depreciation=None, total_debt=None, cash=None,
                ebitda=None, start_year=2010):
    inc, cf, bs = {}, {}, {}
    if revenue is not None:
        inc["revenue"] = _yearly(start_year, revenue)
    if ebit is not None:
        inc["ebit"] = _yearly(start_year, ebit)
    if net_income is not None:
        inc["net_income"] = _yearly(start_year, net_income)
    if gross_profit is not None:
        inc["gross_profit"] = _yearly(start_year, gross_profit)
    if ebitda is not None:
        inc["ebitda"] = _yearly(start_year, ebitda)
    if fcf is not None:
        cf["free_cash_flow"] = _yearly(start_year, fcf)
    if depreciation is not None:
        cf["depreciation"] = _yearly(start_year, depreciation)
    if total_debt is not None:
        bs["total_debt"] = _yearly(start_year, total_debt)
    if cash is not None:
        bs["cash_and_equivalents"] = _yearly(start_year, cash)
    return {"income_statement": inc, "cash_flow": cf, "balance_sheet": bs}


# --- degenerate input: refuse, never crash, never fabricate ----------------

@pytest.mark.parametrize("bad", [None, {}, {"income_statement": {}},
                                 {"income_statement": {"ebit": []}},
                                 {"income_statement": {"ebit": None}}])
def test_degenerate_inputs_return_none_not_zero(bad):
    r = calculate_normalized_earnings(bad)
    assert r.normalized_ebit is None
    assert r.confidence == "NONE"
    assert r.normalized_ebit is not 0  # noqa: F632 - the point is it is not a zero


def test_all_nan_series_refuses():
    r = calculate_normalized_earnings(_statements(
        revenue=[float("nan")] * 8, ebit=[float("nan")] * 8))
    assert r.normalized_ebit is None
    assert r.confidence == "NONE"


def test_single_year_refuses():
    r = calculate_normalized_earnings(_statements(revenue=[1000], ebit=[100]))
    assert r.normalized_ebit is None


def test_below_minimum_years_refuses():
    n = MIN_YEARS_FOR_NORMALISATION - 1
    r = calculate_normalized_earnings(_statements(
        revenue=[1000] * n, ebit=[100] * n))
    assert r.normalized_ebit is None
    assert r.confidence == "NONE"
    assert any("below the" in note for note in r.notes)


def test_zero_revenue_does_not_crash():
    r = calculate_normalized_earnings(_statements(
        revenue=[0] * 8, ebit=[0] * 8))
    assert r.normalized_ebit is None


# --- the G2 fix: a slump must not become "normal" -------------------------

def test_recent_slump_does_not_drag_normalisation_to_the_slump():
    """
    The whole reason this module exists. Ten years at 1000, then two at 100.
    A recency-decay normaliser (classify_earnings_pattern) would return
    something near the slump; this one must look through it.
    """
    ebit = [1000] * 10 + [100, 100]
    revenue = [10000] * 12
    r = calculate_normalized_earnings(_statements(revenue=revenue, ebit=ebit))
    assert r.normalized_ebit is not None, r.notes
    assert r.normalized_ebit > 500, (
        f"normalised to {r.normalized_ebit} — the slump captured the estimate")


def test_adaptive_rule_refuses_when_the_slump_dominates_the_window():
    """
    n >= 2s + 3. Three depressed years in a seven-year window needs nine years.
    This is the European case: the whole window is inside the drawdown.
    """
    ebit = [1000, 1000, 1000, 1000, 100, 100, 100]
    r = calculate_normalized_earnings(_statements(
        revenue=[10000] * 7, ebit=ebit))
    assert r.normalized_ebit is None
    assert any("consecutive depressed" in note for note in r.notes)


def test_adaptive_rule_admits_when_history_outvotes_the_slump():
    ebit = [1000] * 7 + [100, 100]
    r = calculate_normalized_earnings(_statements(
        revenue=[10000] * 9, ebit=ebit))
    assert r.normalized_ebit is not None, r.notes


# --- the Kodak guard: pricing power is never normalised -------------------

def test_permanently_lost_gross_margin_is_not_restored():
    """
    Buffett's test. Gross margin collapses from 50% to 25% and STAYS there while
    revenue holds — the customer no longer values the product. Operating margin
    follows. The normaliser must not hand back the old pricing power.
    """
    revenue = [10000] * 12
    gross_profit = [5000] * 6 + [2500] * 6      # pricing power gone, permanently
    ebit = [2000] * 6 + [400] * 6
    r = calculate_normalized_earnings(_statements(
        revenue=revenue, ebit=ebit, gross_profit=gross_profit))
    if r.normalized_ebit is not None:
        # M1 must be anchored on TODAY's gross profit (2500), not the old 5000.
        m1 = r.methods.get("M1_through_cycle_margin")
        assert m1 is None or m1 <= 2500 * 0.45, (
            f"M1={m1} restored pricing power that is gone")


def test_intact_gross_margin_with_collapsed_operating_margin_normalises_up():
    """
    The mirror case, and the one the screen exists for: fixed-cost deleverage.
    Gross margin holds; operating margin collapses. Earning power is recoverable.
    """
    revenue = [10000] * 12
    gross_profit = [5000] * 12                   # pricing power intact
    ebit = [2000] * 9 + [300, 300, 300]
    r = calculate_normalized_earnings(_statements(
        revenue=revenue, ebit=ebit, gross_profit=gross_profit))
    assert r.normalized_ebit is not None, r.notes
    assert r.normalized_ebit > 900, (
        f"normalised to {r.normalized_ebit} — failed to look through a pure "
        f"operating-leverage trough")


def test_m2_void_when_revenue_base_has_moved(caplog):
    """
    Continuity guard. Earnings recalled from a company twice the current size
    belong to a business that no longer exists (divestment / deconsolidation).
    """
    # A divestment, not a slump: margins are intact, so the adaptive history gate
    # passes and the continuity guard is what must catch it.
    revenue = [20000] * 8 + [8000] * 4
    ebit = [4000] * 8 + [1600] * 4
    r = calculate_normalized_earnings(_statements(revenue=revenue, ebit=ebit))
    assert r.methods.get("M2_pre_crisis_earning_power") is None
    assert any("VOID" in note for note in r.notes), r.notes


# --- refusals on incoherent estimates -------------------------------------

def test_mixed_sign_estimators_refuse():
    """A negative median made dispersion negative, which silently passed a
    '< 0.35' test. Refuse instead."""
    ebit = [500, -400, 600, -500, 550, -450, 500, -400]
    r = calculate_normalized_earnings(_statements(
        revenue=[10000] * 8, ebit=ebit))
    assert r.normalized_ebit is None
    assert r.confidence == "NONE"


def test_near_zero_normalised_ebit_refuses():
    ebit = [1] * 8
    r = calculate_normalized_earnings(_statements(
        revenue=[100000] * 8, ebit=ebit))
    assert r.normalized_ebit is None


def test_negative_ebit_throughout_refuses():
    r = calculate_normalized_earnings(_statements(
        revenue=[10000] * 8, ebit=[-100] * 8))
    assert r.normalized_ebit is None
    assert r.confidence == "NONE"


# --- confidence semantics --------------------------------------------------

def test_confidence_capped_low_on_short_history():
    ebit = [1000, 1010, 990, 1005, 995, 1000, 1002]   # 7y, very tight
    r = calculate_normalized_earnings(_statements(
        revenue=[10000] * 7, ebit=ebit))
    assert r.normalized_ebit is not None
    assert r.confidence == "LOW", (
        "tight agreement on a short window must not read HIGH — three estimators "
        "computed from one short sample agree without being accurate")


def test_cycle_bracketing_recorded():
    ebit = [1000] * 6 + [200] * 2
    r = calculate_normalized_earnings(_statements(
        revenue=[10000] * 8, ebit=ebit))
    assert r.margin_peak_position in ("first", "interior", "last")


def test_conservative_estimate_never_exceeds_the_median():
    ebit = [1200, 1100, 1000, 900, 1150, 1050, 980, 1020, 300, 300]
    r = calculate_normalized_earnings(_statements(
        revenue=[10000] * 10, ebit=ebit))
    if r.normalized_ebit is not None:
        assert r.normalized_ebit_conservative is not None
        assert r.normalized_ebit_conservative <= r.normalized_ebit + 1e-9, (
            "the conservative figure must not exceed the displayed median")


# --- leverage: missing debt is unknown, never zero ------------------------

def test_missing_debt_row_is_unknown_not_zero():
    r = calculate_normalized_earnings(_statements(
        revenue=[10000] * 8, ebit=[1000] * 8))
    assert r.net_debt is None
    assert r.debt_unknown is True
    assert r.net_debt_to_ebitda is None
    assert any("not zero" in note for note in r.notes)


def test_net_debt_computed_when_rows_present():
    r = calculate_normalized_earnings(_statements(
        revenue=[10000] * 8, ebit=[1000] * 8,
        depreciation=[200] * 8, total_debt=[5000] * 8, cash=[1000] * 8))
    assert r.net_debt == pytest.approx(4000)
    assert r.debt_unknown is False
    # both leverage figures published so the consumer can gate on the worse
    assert r.net_debt_to_ebitda is not None
    assert r.net_debt_to_normalized_ebitda is not None


def test_reported_ebitda_preferred_over_proxy():
    r = calculate_normalized_earnings(_statements(
        revenue=[10000] * 8, ebit=[1000] * 8,
        depreciation=[200] * 8, ebitda=[1500] * 8))
    assert r.ebitda_is_proxy is False
    assert r.current_ebitda == pytest.approx(1500)


def test_proxy_flagged_when_no_reported_ebitda():
    r = calculate_normalized_earnings(_statements(
        revenue=[10000] * 8, ebit=[1000] * 8, depreciation=[200] * 8))
    assert r.ebitda_is_proxy is True
    assert r.current_ebitda == pytest.approx(1200)


# --- no price input may enter this module ---------------------------------

def test_module_is_price_free():
    """
    Normalisation reads statements only. Feeding price-derived fields must not
    change a single output — the QC analogue of the business-quality severance.
    """
    base = _statements(revenue=[10000] * 10, ebit=[1000] * 10,
                       depreciation=[200] * 10, total_debt=[5000] * 10,
                       cash=[1000] * 10)
    clean = calculate_normalized_earnings(base)
    polluted = dict(base)
    polluted["current_price"] = 999.0
    polluted["market_cap"] = 1e12
    polluted["pe_ratio"] = 3.0
    dirty = calculate_normalized_earnings(polluted)
    assert clean.to_dict() == dirty.to_dict()


@pytest.mark.parametrize("statements,code", [
    (_statements(ebit=[100] * 6 + [None]), "missing_current_ebit"),
    (_statements(ebit=[100] * 5), "insufficient_history"),
    (_statements(ebit=[100] * 4 + [10, 10]), "prolonged_slump"),
    # Even the median overflows, leaving no finite estimator.
    (_statements(ebit=[-1e308] * 6), "no_estimator"),
    (_statements(ebit=[-100] * 6), "nonpositive_ebit"),
    (_statements(ebit=[-50] * 3 + [50] * 3, revenue=[500] * 6), "sign_disagreement"),
    (_statements(ebit=[1] * 6, revenue=[1000] * 6), "near_zero_ebit"),
    (_statements(ebit=[100] * 6, gross_profit=[200] * 5 + [400]), "dispersion"),
])
def test_refusal_codes(statements, code):
    result = calculate_normalized_earnings(statements)
    assert result.refusal_code == result.to_dict()["refusal_code"] == code
    assert result.normalized_ebit is result.normalized_net_income is None
    assert result.confidence == "NONE"


def test_success_has_no_refusal_code():
    result = calculate_normalized_earnings(_statements(ebit=[100] * 6))
    assert result.normalized_ebit == 100
    assert result.refusal_code is None
