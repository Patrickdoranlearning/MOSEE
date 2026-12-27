"""
Phase 1.6 / 1.7 verdict gates:
  1.6 — an unmodeled financial is capped at WATCHLIST (Gate 0b), never a
        confident industrial-model verdict, and never INSUFFICIENT DATA when
        data exists.
  1.7 — a directional verdict backed by < MIN_VALUATION_METHODS methods is
        capped: BUY-side → WATCHLIST, bearish → HOLD.
"""
from MOSEE.scoring.quality_capitulation import survival_checks
from MOSEE.mosee_intelligence import (
    _determine_verdict,
    InvestmentVerdict,
    MIN_VALUATION_METHODS,
)


# ---- 1.6 Sector gate ----

def test_unmodeled_financial_capped_at_watchlist():
    verdict, rationale = _determine_verdict(
        has_mos=True,
        quality_score=30,
        mos_ratio=2.5,          # would be SELL in the industrial model
        confidence="HIGH",       # data exists — NOT speculative
        mosee_score=0.10,
        years_to_payback=10,
        earnings_equity=0.05,
        is_unmodeled_financial=True,
        industry="Banks - Regional",
        num_valuation_methods=4,
    )
    assert verdict == InvestmentVerdict.WATCHLIST
    assert rationale["thresholds"]["unmodeled_financial_verdict_cap"] == "WATCHLIST"
    assert any(g["gate"] == "Sector Model Fit" for g in rationale["gates"])


def test_unmodeled_financial_still_insufficient_when_speculative():
    verdict, rationale = _determine_verdict(
        has_mos=False,
        quality_score=30,
        mos_ratio=1.0,
        confidence="SPECULATIVE",  # truly data-starved → INSUFFICIENT DATA wins
        is_unmodeled_financial=True,
        industry="Insurance - Life",
        num_valuation_methods=1,
    )
    assert verdict == InvestmentVerdict.INSUFFICIENT_DATA


def test_non_financial_not_capped():
    verdict, _ = _determine_verdict(
        has_mos=True,
        survival=survival_checks(total_debt=0, net_debt=0, current_ebitda=1, normal_ebitda=1, fcf_latest=1),
        quality_score=70,
        mos_ratio=0.4,
        value_ratio=0.3,
        confidence="HIGH",
        mosee_score=0.15,
        years_to_payback=8,
        earnings_equity=0.08,
        is_unmodeled_financial=False,
        industry="Software - Application",
        num_valuation_methods=4,
    )
    assert verdict == InvestmentVerdict.STRONG_BUY


# ---- 1.7 Single-method cap ----

def test_single_method_caps_buy_side_to_watchlist():
    verdict, rationale = _determine_verdict(
        has_mos=True,
        survival=survival_checks(total_debt=0, net_debt=0, current_ebitda=1, normal_ebitda=1, fcf_latest=1),
        quality_score=70,          # is_quality
        value_ratio=0.3,
        mos_ratio=0.4,             # → STRONG_BUY pre-cap
        confidence="LOW",
        mosee_score=0.15,
        years_to_payback=8,
        earnings_equity=0.08,
        num_valuation_methods=1,   # below MIN
    )
    assert verdict == InvestmentVerdict.WATCHLIST
    assert any(g["gate"] == "Valuation Method Coverage" and not g["passed"]
               for g in rationale["gates"])
    assert rationale["thresholds"]["min_valuation_methods"] == MIN_VALUATION_METHODS


def test_single_method_caps_sell_to_hold():
    verdict, _ = _determine_verdict(
        has_mos=False,
        quality_score=40,          # not quality
        mos_ratio=2.0,             # significantly overvalued → SELL pre-cap
        confidence="LOW",
        mosee_score=0.10,
        years_to_payback=10,
        earnings_equity=0.05,
        num_valuation_methods=1,
    )
    assert verdict == InvestmentVerdict.HOLD


def test_two_methods_not_capped():
    verdict, _ = _determine_verdict(
        has_mos=True,
        survival=survival_checks(total_debt=0, net_debt=0, current_ebitda=1, normal_ebitda=1, fcf_latest=1),
        quality_score=70,
        mos_ratio=0.4,
        value_ratio=0.3,
        confidence="HIGH",
        mosee_score=0.15,
        years_to_payback=8,
        earnings_equity=0.08,
        num_valuation_methods=MIN_VALUATION_METHODS,
    )
    assert verdict == InvestmentVerdict.STRONG_BUY
