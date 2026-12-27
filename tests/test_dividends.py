"""What does the dividend pay, and can it last? For the page and the report only: never a rating."""
import json
from datetime import date, timedelta

import pandas as pd
import pytest

from MOSEE.mosee_intelligence import return_dividend_yield
from MOSEE.scoring.dividends import check_cover, check_dividends

TODAY = date(2026, 12, 27)
START = date(2011, 12, 27)


def prices(value=100., start=START):
    days = pd.bdate_range(start, TODAY)
    return pd.Series([float(value)] * len(days), index=days)


def quarterly(amount=lambda year: 1., years=range(2012, 2027)):
    return {date(y, m, 10): amount(y) for y in years for m in (3, 6, 9, 12)}


def accounts(paid=(4., 4., 4.), profit=(8., 8., 8.), cash=(8., 8., 8.), operating=None, industry='Software', last=2025):
    rows = lambda values, key='value': [{'year': last - len(values) + 1 + i, key: v} for i, v in enumerate(values) if v is not None]
    return dict(industry=industry, stock_currency='USD', historical_dividends=rows(paid),
                historical_earnings=rows(profit, 'net_income'),
                financial_statements=dict(income_statement=dict(latest_year=last),
                                          cash_flow=dict(free_cash_flow=rows(cash), operating_cash_flow=rows(operating or ()))))


def check(payments, metrics=None, closes=None, cap=100.):
    """One share, at 100, unless told otherwise. The result must always be plain JSON."""
    result = check_dividends(payments, prices() if closes is None else closes, metrics or accounts(), cap, TODAY)
    json.dumps(result, allow_nan=False)
    return result


def test_a_steady_payer():
    r = check(quarterly())
    assert r['status'] == 'pays' and r['a_year'] == 4 and r['yield_now'] == pytest.approx(.04)
    assert r['payments_a_year'] == 4 and r['one_offs'] == [] and r['last_cut'] is None
    assert r['growth_5'] == r['growth_10'] == 0 and r['rises_in_a_row'] == 0
    assert r['years_paid'] >= 14 and r['whole_window']
    assert r['usual_yield'] == pytest.approx(.04) and r['usual_years'] == 10
    assert r['bought_before'] == dict(years=10, price=100, yield_on_cost=pytest.approx(.04), paid_back=pytest.approx(.4))


def test_growth_is_the_real_figure_and_not_capped():
    r = check(quarterly(lambda y: 1.2 ** (y - 2026)))
    assert r['growth_5'] == pytest.approx(.2) and r['growth_10'] == pytest.approx(.2) and r['rises_in_a_row'] >= 13


def test_payment_days_that_drift_over_new_year_are_not_a_cut_and_a_rise():
    paid = quarterly()
    del paid[date(2020, 12, 10)]
    paid[date(2021, 1, 4)] = 1.
    r = check(paid)
    assert r['last_cut'] is None and r['growth_5'] == 0


def test_an_extra_payment_is_left_out_of_the_yield_but_counted_as_money_back():
    r = check({**quarterly(), date(2026, 11, 24): 20.})
    assert r['yield_now'] == pytest.approx(.04) and r['one_offs'] == [{'date': '2026-11-24', 'value': 20.}]
    assert r['by_year'][-1] == {'year': 2026, 'ordinary': 4., 'one_off': 20.}
    assert r['bought_before']['paid_back'] == pytest.approx(.6)


def test_a_smaller_extra_payment_is_seen_because_it_is_extra():
    """Reckitt, February 2026: less than twice the usual, on top of the two usual payments."""
    paid = {date(y, m, 8): v for y in range(2012, 2027) for m, v in ((4, 1.27), (8, .88))}
    r = check({**paid, date(2026, 2, 2): 2.45}, accounts(paid=(2.15,) * 3))
    assert [o['value'] for o in r['one_offs']] == [2.45] and r['a_year'] == pytest.approx(2.15)


def test_a_big_payment_on_a_usual_day_is_split_and_the_company_has_not_stopped():
    """Samsung, September 2026."""
    r = check({**quarterly(), date(2026, 12, 10): 9.})
    assert r['status'] == 'pays' and r['a_year'] == 4
    assert r['one_offs'] == [{'date': '2026-12-10', 'value': 8.}] and r['last_payment']['value'] == 1


def test_the_newest_payment_is_extra_if_nothing_was_paid_at_that_time_last_year():
    paid = {date(y, m, 8): 2. for y in range(2012, 2027) for m in (4, 8)}
    r = check({**paid, date(2026, 11, 30): 4.})
    assert r['a_year'] == 4 and [o['value'] for o in r['one_offs']] == [4.]


def test_few_payments_with_drifting_days_are_no_cut():
    r = check({date(2022, 6, 10): 4., date(2023, 6, 12): 4., date(2024, 6, 10): 4., date(2025, 6, 11): 4., date(2026, 6, 12): 4.})
    assert r['last_cut'] is None and r['a_year'] == 4 and r['a_year_to'] == '2026-06-12'


def test_an_extra_payment_from_a_yearly_payer():
    r = check({**{date(y, 6, 10): 2. for y in range(2012, 2027)}, date(2026, 12, 22): 5.}, accounts(paid=(2.,) * 3))
    assert r['a_year'] == 2 and [o['value'] for o in r['one_offs']] == [5.]


@pytest.mark.parametrize('year', [2024, 2026])
def test_the_usual_part_of_a_big_payment_is_that_of_the_same_time_last_year(year):
    paid = {date(y, m, 8): v for y in range(2012, 2027) for m, v in ((4, 3.), (9, 1.))}
    r = check({**paid, date(year, 9, 8): 10.})
    assert [o['value'] for o in r['one_offs']] == [9.] and r['a_year'] == 4 and r['last_cut'] is None


@pytest.mark.parametrize('day', [date(2026, 5, 10), date(2026, 12, 10)])
def test_a_monthly_payer_with_a_big_month(day):
    r = check({**{date(y, m, 10): 1. for y in range(2012, 2027) for m in range(1, 13)}, day: 4.}, accounts(paid=(12.,) * 3), cap=100.)
    assert r['a_year'] == 12 and [o['value'] for o in r['one_offs']] == [3.]


def test_a_big_payment_followed_by_a_smaller_extra_is_still_a_one_off():
    """Ford: 0.80 in February 2023, 0.33 the February after, 0.15 otherwise."""
    paid = quarterly(lambda y: .15)
    r = check({**paid, date(2023, 3, 10): .8, date(2024, 3, 10): .33}, accounts(paid=(.6,) * 3), prices(12.), cap=12.)
    assert r['one_offs'][0]['date'] == '2023-03-10' and r['one_offs'][0]['value'] == pytest.approx(.65)


def test_two_extra_payments_do_not_hide_each_other():
    r = check({**quarterly(), date(2026, 2, 1): 6., date(2026, 11, 1): 4.})
    assert r['a_year'] == 4 and [o['value'] for o in r['one_offs']] == [6., 4.]


def test_a_new_payer_with_a_bigger_final_payment():
    r = check({date(2025, 9, 10): 1., date(2026, 4, 10): 4., date(2026, 9, 10): 1.}, accounts(paid=()))
    assert r['one_offs'] == [] and r['a_year'] == 5


@pytest.mark.parametrize('year', [2024, 2026])
def test_a_big_payment_shortly_after_the_other_usual_one(year):
    paid = {date(y, m, 8): v for y in range(2012, 2027) for m, v in ((4, 3.), (6, 1.))}
    r = check({**paid, date(year, 6, 8): 10.})
    assert [o['value'] for o in r['one_offs']] == [9.] and r['a_year'] == 4 and r['last_cut'] is None


def test_a_yearly_payment_that_moves_two_months_and_back():
    paid = {date(y, 8 if y == 2023 else 6, 10): 4. for y in range(2012, 2027)}
    assert check(paid)['last_cut'] is None


def test_a_one_off_early_in_a_company_year_that_ends_in_march():
    r = check({**quarterly(), date(2022, 11, 1): 30.}, accounts(paid=(34., 4., 4.)))
    assert r['status'] == 'pays' and r['a_year'] == 4


def test_two_specials_on_usual_days_do_not_hide_each_other():
    r = check({**quarterly(), date(2026, 3, 10): 6., date(2026, 12, 10): 5.})
    assert r['a_year'] == 4 and [o['value'] for o in r['one_offs']] == [5., 4.]


def test_a_special_days_before_the_usual_payment():
    paid = quarterly()
    del paid[date(2026, 12, 10)]
    r = check({**paid, date(2026, 12, 4): 6., date(2026, 12, 17): 1.})
    assert r['a_year'] == 4 and [o['value'] for o in r['one_offs']] == [6.]


def test_a_yearly_payment_that_comes_late_and_higher():
    paid = {date(y, 6, 10): 4. for y in range(2012, 2026)}
    r = check({**paid, date(2026, 8, 14): 6.5})
    assert r['status'] == 'pays' and r['a_year'] == 6.5 and r['one_offs'] == []


def test_two_payments_close_together_and_one_of_them_late():
    paid = {date(y, m, d): v for y in range(2012, 2027) for m, d, v in ((5, 8, 3.), (6, 4, 1.)) if (y, m) != (2025, 6)}
    r = check({**paid, date(2025, 6, 25): 1.})
    assert r['last_cut'] is None and r['growth_5'] == 0 and r['a_year'] == 4


def test_a_raise_that_has_lasted_two_payments_is_no_special():
    r = check({**quarterly(), date(2026, 9, 10): 4., date(2026, 12, 10): 4.})
    assert r['one_offs'] == [] and r['a_year'] == 10


def test_the_usual_yield_does_not_reach_past_a_suspension():
    r = check(quarterly(lambda y: 2., [*range(2012, 2021), 2025, 2026]), accounts(paid=(None, None, 8.)))
    assert r['status'] == 'pays' and 'usual_yield' not in r


def test_payments_the_accounts_cannot_back_up_are_marked():
    assert check(quarterly())['checked'] is True
    assert check(quarterly(), accounts(paid=()))['checked'] is False
    assert check(quarterly(), accounts(paid=(0., 0., 0.)))['checked'] is False
    assert check(quarterly(), cap=float('nan'))['checked'] is False


def test_a_big_yearly_payment_beside_small_quarterly_ones_is_ordinary():
    """Concha y Toro: about 5 pesos a quarter and about 30 every May."""
    paid = {date(y, m, d): v for y in range(2012, 2027) for m, d, v in ((3, 26, .5), (5, 8, 3.), (9, 25, .5), (12, 23, .5))}
    r = check(paid)
    assert r['one_offs'] == [] and r['a_year'] == 4.5


def test_a_new_payer_has_not_stopped_before_a_full_year():
    r = check({date(2026, 4, 10): 1., date(2026, 7, 10): 1.}, accounts(paid=()))
    assert r['status'] == 'pays'


def test_a_cut_of_exactly_ten_percent_counts():
    r = check(quarterly(lambda y: .9 if y == 2026 else 1.))
    assert r['last_cut']['by'] == pytest.approx(.1)


def test_a_one_off_outside_the_company_year_does_not_make_the_sources_disagree():
    r = check({**quarterly(), date(2025, 11, 1): 40.})
    assert r['status'] == 'pays' and r['a_year'] == 4


def test_a_real_raise_is_not_a_one_off():
    for raised in (1.4, 2., 2.9):
        r = check({**quarterly(), date(2026, 12, 10): raised})
        assert r['one_offs'] == [] and r['a_year'] == pytest.approx(3 + raised)
    r = check(quarterly(lambda y: 5. if y >= 2025 else 1.), accounts(paid=(4., 4., 20.)))
    assert r['one_offs'] == [] and r['a_year'] == 20


def test_uneven_yearly_payments_are_ordinary():
    r = check({date(y, m, 8): v for y in range(2012, 2027) for m, v in ((5, 3.), (9, 1.))})
    assert r['one_offs'] == [] and r['a_year'] == 4 and r['last_cut'] is None


def test_a_cut_that_lands_in_two_of_our_years_is_one_cut():
    r = check(quarterly(lambda y: 1.) | {d: .5 for d in quarterly() if d >= date(2022, 6, 1)}, accounts(paid=(2.,) * 3))
    assert r['last_cut']['by'] == pytest.approx(.5)
    assert (r['last_cut']['from_year'], r['last_cut']['year']) == (2021, 2023) and r['rises_in_a_row'] == 0


def test_stopped():
    r = check({d: p for d, p in quarterly().items() if d < date(2024, 9, 1)})
    assert r['status'] == 'stopped' and 'yield_now' not in r and r['last_payment']['date'] == '2024-06-10'


@pytest.mark.parametrize('days,status', [(380, 'pays'), (400, 'pays'), (401, 'stopped')])
def test_a_yearly_payment_a_few_weeks_late_has_not_stopped(days, status):
    last = TODAY - timedelta(days=days)
    r = check({date(last.year - i, last.month, last.day): 4. for i in range(14)})
    assert r['status'] == status and (status == 'stopped' or r['a_year'] == 4)


def test_the_yield_does_not_reach_a_big_payment_more_than_a_year_old():
    """Vale: 380 days after its December payment, only August's was paid in the last 12 months."""
    paid = {date(y, m, 12): v for y in range(2012, 2027) for m, v in ((8, 2.), (12, 3.)) if (y, m) != (2026, 12)}
    r = check(paid, accounts(paid=(5.,) * 3))
    assert r['yield_now'] == pytest.approx(.02) and r['a_year_to'] == '2026-12-27'


def test_a_payment_of_more_than_half_the_price_is_a_mistake_at_yahoo():
    """Concha y Toro, December 2026: 5,064 pesos on an 890 peso share."""
    r = check({**quarterly(), date(2026, 12, 23): 500.})
    assert r['a_year'] == 4 and r['ignored'] == [{'date': '2026-12-23', 'value': 500.}] and r['one_offs'] == []


def test_no_yield_when_the_payments_and_the_accounts_do_not_agree():
    for times, status in ((1, 'pays'), (2.9, 'pays'), (3.1, 'disagree'), (100, 'disagree')):
        assert check(quarterly(), accounts(paid=(4. / times,) * 3))['status'] == status
        assert check(quarterly(), accounts(paid=(4. * times,) * 3))['status'] == status
    r = check(quarterly(lambda y: 10.), accounts(paid=(40.,) * 3))
    assert r['status'] == 'too high' and 'yield_now' not in r  # 40% a year


def test_no_payments_on_record():
    assert check({}, accounts(paid=()))['status'] == 'never'
    assert check({}, accounts(paid=(0., 0., 0.)))['status'] == 'never'
    assert check({})['status'] == 'no record'
    assert check(None)['status'] == 'not known'  # Yahoo sent no dividend column
    assert check(quarterly(), closes=prices()[:0])['status'] == 'not known'


def test_a_young_payer_gets_no_long_figures():
    r = check(quarterly(years=range(2025, 2027)), closes=prices(start=date(2024, 6, 1)))
    assert r['status'] == 'pays' and r['growth_5'] is None and r['growth_10'] is None
    assert 'usual_yield' not in r and 'bought_before' not in r


@pytest.mark.parametrize('paid,profit,cash,status', [
    (4., 8., 8., 'covered'),
    (6., 8., 8., 'covered'), (6.1, 8., 9., 'tight'), (6.1, 9., 8., 'tight'),
    (8., 20., 8., 'tight'), (8.1, 20., 8., 'profit only'), (8.1, 8., 8., 'not covered'),
    (4., 3., 8., 'cash only'), (4., -3., 8., 'cash only'),  # a write-down that cost no cash
    (4., 16., -1., 'profit only'),                         # Toyota: its loan arm lends more
    (4., -1., -1., 'not covered'),
    (4., 8., None, 'unknown'), (4., None, 8., 'unknown'),
])
def test_cover(paid, profit, cash, status):
    assert check_cover(accounts((paid,) * 3, (profit,) * 3, (cash,) * 3))['status'] == status


def test_cover_needs_three_years_up_to_the_latest_accounts():
    assert check_cover(accounts(paid=(4., 4.)))['status'] == 'unknown'
    assert check_cover(accounts(paid=(4., 4., None)))['status'] == 'unknown'
    assert check_cover(accounts(paid=(0., 0., 0.)))['status'] == 'unknown'
    assert check_cover({})['status'] == 'unknown'


def test_banks_are_judged_on_profit_and_property_on_operating_cash():
    bank = check_cover(accounts(cash=(-9.,) * 3, industry='Banks - Regional'))
    assert bank['status'] == 'covered' and [p['name'] for p in bank['parts']] == ['profit']
    assert check_cover(accounts(profit=(3.,) * 3, industry='Banks - Regional'))['status'] == 'not covered'
    reit = check_cover(accounts(profit=(1.,) * 3, cash=(-9.,) * 3, operating=(8.,) * 3, industry='REIT - Retail'))
    assert reit['status'] == 'covered' and [p['name'] for p in reit['parts']] == ['operating cash']


@pytest.mark.parametrize('block,counted', [
    (dict(status='pays', checked=True, yield_now=.045), .045), (dict(status='pays', checked=True, yield_now=.25), .10),
    (dict(status='pays', checked=False, yield_now=.045), 0),
    (dict(status='stopped'), 0), (dict(status='disagree'), 0), (dict(status='never'), 0), (None, 0),
    (dict(status='pays', checked=True, yield_now=float('nan')), 0),
])
def test_the_expected_return_counts_what_was_paid_and_never_the_old_average(block, counted):
    assert return_dividend_yield({'dividends': block, 'dividend_yield': .08}) == counted
    assert return_dividend_yield({'dividend_yield': .08}) == 0
