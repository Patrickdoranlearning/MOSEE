"""The buy price: half the middle value, grade C or better, earnings checked on the middle value."""
import dataclasses

import pytest

from MOSEE import mosee_intelligence as engine
from MOSEE.constants import BUY_PRICE_FRACTION, DEEP_DISCOUNT_FRACTION, MAX_BUY_OVER_CAUTIOUS, MIN_BUY_QUALITY
from MOSEE.mosee_intelligence import _calculate_quality_grade, _determine_verdict, generate_mosee_intelligence
from MOSEE.scoring.quality_capitulation import survival_checks

SAFE = survival_checks(total_debt=0, net_debt=0, current_ebitda=1, normal_ebitda=1, fcf_latest=1)
BUY_SIDE = ('BUY', 'STRONG BUY', 'ACCUMULATE')


def rate(cents, quality, cautious=1.4, survival=SAFE, **kwargs):
    given = dict(mosee_score=.2, years_to_payback=8, earnings_equity=.12, num_valuation_methods=4)
    verdict, why = _determine_verdict(cents / 100 <= BUY_PRICE_FRACTION and cautious <= MAX_BUY_OVER_CAUTIOUS, quality, cautious, 'HIGH',
                                      value_ratio=cents / 100, survival=survival, **{**given, **kwargs})
    return verdict.value, why


@pytest.fixture
def report(monkeypatch):
    real = engine.calculate_business_quality_score

    def build(price, quality=70., **overrides):
        monkeypatch.setattr(engine, 'calculate_business_quality_score',
                            lambda m: dataclasses.replace(real(m), total_score=quality))
        metrics = dict(survival_checks=SAFE, earnings_equity=.2, eps=10, book_value_per_share=80, free_cash_flow=10,
                       owner_earnings_per_share=10, shares_outstanding=1, observed_income_years=8)
        return generate_mosee_intelligence('X', price, {**metrics, **overrides})
    return build


def test_the_minimum_is_grade_c():
    assert _calculate_quality_grade(MIN_BUY_QUALITY) == 'C'
    assert _calculate_quality_grade(MIN_BUY_QUALITY - .01) == 'D'


@pytest.mark.parametrize('cents,quality,expected', [
    (35, 65, 'STRONG BUY'), (35.1, 65, 'BUY'), (50, 65, 'BUY'), (50.1, 65, 'HOLD'),
    (35, 60, 'BUY'), (35.1, 60, 'ACCUMULATE'), (50, 64.9, 'ACCUMULATE'), (50.1, 64.9, 'REDUCE'),
    (10, 59.9, 'REDUCE'), (10, 0, 'REDUCE'),
])
def test_price_and_grade_decide_a_buy(cents, quality, expected):
    assert rate(cents, quality)[0] == expected


@pytest.mark.parametrize('cautious', [.4, 1.1, 1.4, 1.5])
def test_below_grade_c_is_rated_as_if_the_price_were_not_met(cautious):
    cheap, why = rate(20, 59.9, cautious)
    assert cheap == rate(90, 59.9, cautious)[0] and cheap not in BUY_SIDE
    assert 'below the 60 (grade C)' in why['summary'] and '59.9' in why['summary']


def test_other_caps_still_hold():
    broke = survival_checks(total_debt=9, net_debt=9, current_ebitda=1, normal_ebitda=1, fcf_latest=1)
    assert rate(30, 80, survival=broke)[0] == 'WATCHLIST'
    assert rate(30, 80, research_reason='short history: research only')[0] == 'WATCHLIST'
    assert rate(30, 80, dropped_methods={'DCF': ['capex']})[0] == 'WATCHLIST'
    assert rate(30, 80, num_valuation_methods=1)[0] == 'WATCHLIST'
    for weak in (dict(mosee_score=.0499), dict(years_to_payback=51), dict(earnings_equity=float('nan')),
                 dict(earnings_equity=None, mosee_score=None), dict(earnings_equity=-.1, mosee_score=None)):
        assert rate(30, 80, **weak)[0] not in BUY_SIDE


@pytest.mark.parametrize('kind', ['Steady Compounder', 'Cyclical', 'Turnaround', 'Distressed', None])
def test_buy_price_is_half_the_middle_value_for_every_kind_of_company(report, kind):
    middle = report(1).valuation.composite_base
    at, above = (report(middle * cut, earnings_classification=kind) for cut in (.5, .501))
    assert at.buy_below_price == above.buy_below_price == middle * BUY_PRICE_FRACTION
    assert at.has_margin_of_safety and at.verdict.value == 'BUY'
    assert not above.has_margin_of_safety and above.verdict.value not in BUY_SIDE
    assert report(middle * DEEP_DISCOUNT_FRACTION, earnings_classification=kind).verdict.value == 'STRONG BUY'


def test_reasons_match_the_decision(report):
    result = report(1)
    limits = result.verdict_rationale['thresholds']
    assert (limits['buy_price_fraction'], limits['deep_discount_fraction'], limits['min_buy_quality'],
            limits['max_buy_over_cautious']) == (.5, .35, 60, 1.5)
    assert not {'mos_required', 'buy_mos', 'strong_buy_mos'} & set(limits)
    for r in (result, report(100000), report(1, quality=59.9), report(1, earnings_equity=.0001)):
        gates = {g['gate']: g['passed'] for g in r.verdict_rationale['gates']}
        assert gates['Margin of Safety'] is r.has_margin_of_safety
        assert gates['Quality Check'] is (r.quality_score >= MIN_BUY_QUALITY)
        assert (r.verdict.value in BUY_SIDE) is all(gates.values())


def test_earnings_check_uses_the_middle_value(report):
    value = report(1).valuation
    price = value.composite_base * .5
    earnings = .05 * price / value.composite_base  # exactly the limit on the middle value
    assert earnings / (price / value.composite_conservative) < .05  # would fail on the cautious value
    assert report(price, earnings_equity=earnings * 1.001).verdict.value == 'BUY'
    assert report(price, earnings_equity=earnings * .999).verdict.value not in BUY_SIDE


@pytest.fixture
def value_of(report, monkeypatch):
    """A report whose cautious or middle value is replaced."""
    real = engine.build_composite_valuation

    def build(price, quality=70., given=None, **values):
        def changed(*args):
            value = real(*args)
            for name, amount in values.items():
                setattr(value, f'composite_{name}', amount)
            return value
        monkeypatch.setattr(engine, 'build_composite_valuation', changed)
        return report(price, quality=quality, **(given or {}))
    return build


@pytest.mark.parametrize('price,values', [
    (1, dict(conservative=0)), (1, dict(conservative=-5)), (0, {}), (-5, {}), (float('nan'), {}),
    *[(40, dict(base=middle)) for middle in (0, -5, None, float('nan'), float('inf'))],
])
def test_no_usable_price_or_value_means_no_buy_price(value_of, price, values):
    result = value_of(price, **values)
    assert result.buy_below_price is None and result.has_margin_of_safety is False
    assert result.verdict.value not in BUY_SIDE
    assert not any(g['passed'] for g in result.verdict_rationale['gates'] if g['gate'] == 'Margin of Safety')
    assert 'low enough' not in str(result.action_items)


@pytest.mark.parametrize('price,middle,expected', [(65.45, 187, 'STRONG BUY'), (93.5, 187, 'BUY')])
def test_exactly_on_a_price_limit_meets_it(value_of, price, middle, expected):
    assert value_of(price, base=middle, conservative=100).verdict.value == expected


def test_exactly_on_the_earnings_limit_meets_it(report, monkeypatch):
    real = engine.build_composite_valuation

    def fixed(*args):
        value = real(*args)
        value.composite_base = 100
        return value
    monkeypatch.setattr(engine, 'build_composite_valuation', fixed)
    assert report(40, earnings_equity=.02).verdict.value == 'BUY'
    assert report(40, earnings_equity=.01999).verdict.value not in BUY_SIDE


def test_a_near_miss_never_reads_as_met():
    _, why = rate(50.01, 59.96)
    detail = {g['gate']: g['detail'] for g in why['gates']}
    assert '50.1c' in detail['Margin of Safety'] and '59.9/100' in detail['Quality Check']
    assert 'score 59.9)' in rate(20, 59.96)[1]['summary']


@pytest.mark.parametrize('cautious_share,expected', [(.34, 'REDUCE'), (.45, 'HOLD')])
def test_a_cheap_weak_company_is_not_called_overvalued(report, monkeypatch, cautious_share, expected):
    real = engine.build_composite_valuation

    def wide(*args):
        value = real(*args)
        value.composite_conservative = value.composite_base * cautious_share
        return value
    monkeypatch.setattr(engine, 'build_composite_valuation', wide)
    middle = report(1, quality=59.9).valuation.composite_base
    held = report(middle * .5, quality=59.9)
    assert held.has_margin_of_safety and held.verdict.value == expected
    assert 'overvalued' not in (held.recommendation + str(held.action_items)).lower()
    assert 'grade C' in held.recommendation


def test_a_low_price_held_back_is_never_told_to_wait_for_a_lower_one(report):
    for held in (report(1, dropped_methods={'DCF': ['capex']}), report(1, quality=59.9),
                 report(1, earnings_equity=.0001)):
        assert held.has_margin_of_safety and held.verdict.value not in BUY_SIDE
        assert 'wait for price' not in held.recommendation.lower()
        assert 'price alert' not in str(held.action_items)


def test_the_buy_price_is_never_over_the_limit_on_the_cautious_value(value_of):
    # Half of 100 is 50, but 1.5 times a cautious 20 is only 30.
    at, above = value_of(30, base=100, conservative=20), value_of(30.01, base=100, conservative=20)
    assert at.buy_below_price == above.buy_below_price == 30
    assert at.has_margin_of_safety and at.verdict.value == 'STRONG BUY'
    assert not above.has_margin_of_safety and above.verdict.value == 'WATCHLIST'
    assert at.verdict_rationale['buy_price_basis'] == 'cautious'
    assert '$30.00' in above.recommendation and 'low enough' not in str(above.action_items)
    gate = next(g for g in above.verdict_rationale['gates'] if g['gate'] == 'Margin of Safety')
    assert not gate['passed'] and '30.1c' in gate['detail'] and '150% of the cautious value (now 150.1%)' in gate['detail']
    assert '150.1% of the cautious value. 150% is the most a buy can cost' in above.verdict_rationale['summary']


def test_the_limit_leaves_half_the_middle_value_alone_when_that_is_lower(value_of):
    assert value_of(50, base=100, conservative=33.4).buy_below_price == 50
    assert value_of(50, base=100, conservative=33.4).verdict.value == 'BUY'
    assert value_of(50, base=100, conservative=33.4).verdict_rationale['buy_price_basis'] == 'middle'
    assert value_of(50, base=100, conservative=33.3).verdict.value == 'WATCHLIST'


def test_the_basis_survives_rounding(value_of):
    result = value_of(29, base=60, conservative=19.996)  # stored as 60.00 and 20.00
    assert result.verdict_rationale['buy_price_basis'] == 'cautious' and result.buy_below_price < 30


@pytest.mark.parametrize('cautious', [.07, 1.1, 18.7, 187, 33.3])
def test_exactly_on_the_cautious_limit_meets_it(value_of, cautious):
    result = value_of(cautious * MAX_BUY_OVER_CAUTIOUS, base=cautious * 10, conservative=cautious)
    assert result.has_margin_of_safety and result.verdict.value == 'STRONG BUY'


def test_float_division_does_not_push_a_price_over_the_cautious_limit(value_of):
    assert 15.06 / 10.04 > MAX_BUY_OVER_CAUTIOUS  # by a float error
    assert value_of(15.06, base=10.04 * 10, conservative=10.04).verdict.value == 'STRONG BUY'


@pytest.mark.parametrize('quality,expected', [(80, 'WATCHLIST'), (60, 'WATCHLIST'), (59.9, 'SELL')])
def test_a_cheap_stock_over_the_limit_is_watched_only_if_the_company_is_good_enough(value_of, quality, expected):
    result = value_of(20, quality=quality, base=100, conservative=10)
    assert result.verdict.value == expected and not result.has_margin_of_safety
    assert ('grade C) needed' not in result.verdict_rationale['summary'])


def test_over_the_limit_does_not_excuse_poor_earnings(value_of):
    assert value_of(20, given=dict(earnings_equity=.0001), base=100, conservative=10).verdict.value == 'REDUCE'
