import pytest

from MOSEE.constants import DISCOUNT_RATE
from MOSEE.fundamental_analysis.valuation import dcf_valuation, pad_valuation, pad_valuation_dividend
from MOSEE.valuation_range import build_composite_valuation, create_owner_earnings_range


@pytest.mark.parametrize('method,inputs,kwargs', [
    (dcf_valuation, dict(expected_net_income=[110]), {}),
    (pad_valuation, dict(net_income_average=110, net_income_average_growth=0), dict(years=1)),
    (pad_valuation_dividend, dict(dividends_average=110, dividend_average_growth=0), dict(years=1)),
])
def test_one_year_discount(method, inputs, kwargs):
    value, detail = method(inputs, detailed=True, **kwargs)
    assert detail['inputs']['discount_rate'] == DISCOUNT_RATE == 0.10
    assert value == pytest.approx(100)
    assert method(inputs, risk_free_rate=0, **kwargs) == 110


def test_owner_earnings_and_scenario_offsets():
    owner = create_owner_earnings_range(10, 0)
    assert owner.base == pytest.approx(100)
    assert owner.conservative == pytest.approx(8.5 / 0.13)
    assert owner.optimistic == pytest.approx(11.5 / 0.08)


def test_ranges_default_to_the_same_rate_and_preserve_explicit_rates():
    inputs = dict(free_cash_flow=100, shares_outstanding=10, owner_earnings_per_share=10)
    for rates in ({}, dict(discount_rate=0.11, required_return=0.12)):
        result = build_composite_valuation('X', {**inputs, **rates}, 70)
        dcf, owner = result.individual_ranges
        assert dcf.assumptions['discount_rate'] == rates.get('discount_rate', DISCOUNT_RATE)
        assert owner.assumptions['required_return'] == rates.get('required_return', DISCOUNT_RATE)
