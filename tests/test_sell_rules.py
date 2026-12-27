"""REDUCE and SELL need a reason to leave: losses, a price far above the middle value, or failing debt."""
import itertools

import pytest

from MOSEE.constants import BUY_PRICE_FRACTION, MAX_BUY_OVER_CAUTIOUS, SELL_OVER_MIDDLE
from MOSEE.mosee_intelligence import _determine_verdict
from MOSEE.scoring.quality_capitulation import survival_checks

SAFE = survival_checks(total_debt=0, net_debt=0, current_ebitda=1, normal_ebitda=1, fcf_latest=1)
BUY_SIDE = ('BUY', 'STRONG BUY', 'ACCUMULATE')
LEAVE = ('REDUCE', 'SELL')


def rate(price, quality=70, cautious=40, earnings=12., middle=100, **kwargs):
    """Rate a company worth `middle`, earning `earnings` a share, at this price."""
    ratio, over = round(price / middle, 12), price / cautious
    paid = None if earnings is None else earnings / price
    verdict, why = _determine_verdict(
        ratio <= BUY_PRICE_FRACTION and round(over, 12) <= MAX_BUY_OVER_CAUTIOUS, quality, over, 'HIGH',
        value_ratio=ratio, earnings_equity=paid,
        mosee_score=round(paid / ratio, 12) if paid and paid > 0 else None,
        years_to_payback=1 / paid if paid and paid > 0 else None,
        **{**dict(num_valuation_methods=4, survival=SAFE), **kwargs})
    return verdict.value, why


@pytest.mark.parametrize('quality,cautious,earnings', itertools.product(
    (0, 59.9, 60, 62, 64.9, 65, 80), (10, 20, 30.8, 33.335, 35, 60, 95), (.3, .8, 2, 12)))
def test_no_single_cent_turns_a_buy_into_a_sell(quality, cautious, earnings):
    # Every 1 euro, and every cent around each price where a rating can change. A wider step can
    # only make this harder to pass: it would catch a jump hidden between two cents.
    turning = (35, 50, 150, cautious * 1.0, cautious * 1.15, cautious * 1.5,
               (earnings * 100 / .05) ** .5, earnings * 50)
    cents = {p * 100 for p in range(1, 200)} | {round(p * 100) + step for p in turning for step in range(-3, 4)}
    ratings = [rate(c / 100, quality, cautious, earnings)[0] for c in sorted(cents) if c > 0]
    for before, after in zip(ratings, ratings[1:]):
        assert not (before in BUY_SIDE and after in LEAVE)
        assert not (before in LEAVE and after not in LEAVE)  # a higher price never cancels a sell


@pytest.mark.parametrize('quality,expected', [(65, 'REDUCE'), (64.9, 'SELL'), (60, 'SELL'), (0, 'SELL')])
@pytest.mark.parametrize('earnings', [12., .5])
def test_a_company_that_makes_money_is_only_sold_far_above_its_value(quality, expected, earnings):
    limit = 150  # the promised number, not the constant: changing it must fail here
    assert SELL_OVER_MIDDLE == 1.5 and rate(limit, quality, earnings=earnings)[0] == 'HOLD'
    verdict, why = rate(limit + .01, quality, earnings=earnings)
    assert verdict == expected and 'far above its value' in why['summary']
    assert why['thresholds']['sell_over_middle'] == SELL_OVER_MIDDLE


@pytest.mark.parametrize('earnings', [-2., 0.])
@pytest.mark.parametrize('quality,price,expected', [
    (70, 40, 'WATCHLIST'), (50, 40, 'HOLD'), (70, 50, 'REDUCE'), (50, 50, 'REDUCE'), (70, 90, 'REDUCE'), (50, 90, 'SELL')])
def test_losses_are_still_a_reason_to_leave(earnings, quality, price, expected):
    assert rate(price, quality, earnings=earnings)[0] == expected


def test_low_earnings_for_the_price_block_a_buy_but_say_why():
    verdict, why = rate(40, earnings=.5)
    assert verdict == 'WATCHLIST' and 'poor earnings power' in why['summary']
    verdict, why = rate(48, earnings=.5)
    assert verdict == 'HOLD' and 'poor earnings power' in why['summary']


def test_one_valuation_method_still_cannot_sell():
    assert rate(200, 50, num_valuation_methods=1)[0] == 'HOLD'


def generate(monkeypatch, price, earnings=.2, **values):
    from MOSEE import mosee_intelligence as engine
    real = engine.build_composite_valuation

    def changed(*args):
        value = real(*args)
        for name, amount in values.items():
            setattr(value, f'composite_{name}', amount)
        return value
    monkeypatch.setattr(engine, 'build_composite_valuation', changed)
    return engine.generate_mosee_intelligence('X', price, dict(
        survival_checks=SAFE, earnings_equity=earnings, eps=10, book_value_per_share=80, free_cash_flow=10,
        owner_earnings_per_share=10, shares_outstanding=1, observed_income_years=8))


@pytest.mark.parametrize('values', [dict(conservative=0), dict(conservative=-5), dict(base=None), dict(base=0)])
def test_an_unknown_value_is_never_called_far_too_dear(monkeypatch, values):
    result = generate(monkeypatch, 90, **values)
    assert result.verdict.value not in LEAVE + BUY_SIDE
    assert 'no usable value' in result.verdict_rationale['summary'] and 'unknown' not in result.verdict_rationale['summary']


def test_hold_is_not_called_fair_value(monkeypatch):
    result = generate(monkeypatch, 149, base=100, conservative=40)
    assert result.verdict.value == 'HOLD' and 'fair value' not in result.recommendation.lower()


@pytest.mark.parametrize('earnings,profitable,expected,reason', [
    (.021, True, 'WATCHLIST', 'investing heavily'), (.019, True, 'HOLD', 'too low for the price'),
    (.019, False, 'INSUFFICIENT DATA', 'without positive latest earnings'),
    (None, True, 'HOLD', 'earnings are unknown'), (float('nan'), True, 'HOLD', 'earnings are unknown'),
    (None, False, 'INSUFFICIENT DATA', 'without positive latest earnings'),
    (-.01, True, 'REDUCE', 'Poor earnings'), (-.01, False, 'REDUCE', 'Poor earnings')])
def test_a_cash_burner_is_only_reduced_on_losses(earnings, profitable, expected, reason):
    verdict, why = _determine_verdict(False, 62, 1.05, 'HIGH', earnings_equity=earnings, burns_cash=True, survival=SAFE,
                                    years_to_payback=1 / earnings if earnings and earnings > 0 else None,
                                    profitable=profitable, num_valuation_methods=4)
    assert verdict.value == expected and reason in why['summary']


def test_a_payback_just_over_the_limit_does_not_read_as_on_it():
    why = rate(40.01, earnings=.8)[1]
    assert '50.1 > 50' in why['summary']


@pytest.mark.parametrize('earnings', [None, float('nan')])
@pytest.mark.parametrize('quality,price,expected', [
    (70, 40, 'WATCHLIST'), (50, 40, 'HOLD'), (50, 150, 'HOLD'), (50, 150.01, 'SELL'), (70, 150.01, 'REDUCE')])
def test_missing_earnings_block_a_buy_but_are_no_reason_to_sell(earnings, quality, price, expected):
    verdict, why = rate(price, quality, earnings=earnings)
    assert verdict == expected
    if price <= 150:
        assert 'Earnings power unknown' in why['summary']


BAD_DEBT = survival_checks(total_debt=9, net_debt=9, interest_coverage=9, current_ebitda=1, normal_ebitda=1, fcf_latest=1)
NO_DATA = survival_checks()


@pytest.mark.parametrize('quality,earnings', itertools.product((50, 62, 80), (12., .5, None)))
def test_failing_a_debt_check_is_a_reason_to_reduce_only_above_the_middle_value(quality, earnings):
    assert BAD_DEBT['checks']['current leverage'] == 'fail'
    assert rate(100, quality, earnings=earnings, survival=BAD_DEBT)[0] not in LEAVE + BUY_SIDE
    verdict, why = rate(100.01, quality, earnings=earnings, survival=BAD_DEBT)
    assert verdict == 'REDUCE' and 'current leverage' in why['summary']
    assert rate(100.01, quality, earnings=earnings, survival=NO_DATA)[0] not in LEAVE  # unknown is not a fail
    assert rate(150.01, quality, earnings=earnings, survival=BAD_DEBT)[0] == ('REDUCE' if quality >= 65 else 'SELL')


def test_the_page_gives_one_payback_figure(monkeypatch):
    result = generate(monkeypatch, 40, base=100, conservative=40, earnings=1 / 50.0125)
    assert '50.1 > 50' in str(result.verdict_rationale['gates'])
    assert any('50.1 years' in c for c in result.concerns) and not any('(50 years' in c for c in result.concerns)
