"""Is the business weaker than its own past? A warning only: never a rating."""
import pytest

from MOSEE.scoring.deterioration import check_deterioration

LAST = 2025


def rows(values, last=LAST):
    return [{'year': last - len(values) + 1 + i, 'value': v} for i, v in enumerate(values) if v is not None]


def company(sales=(100,) * 7, gross=(.4,) * 7, margin=(.2,) * 7, ebit=(20,) * 7, equity=(100,) * 7,
            debt=(20,) * 7, cash=(10,) * 7, depreciation=(5,) * 7, prepaid=(), last=LAST, **extra):
    return dict(industry='Software', reporting_currency='USD', financial_statements=dict(
        income_statement=dict(latest_year=last, revenue=rows(sales), gross_margin=rows(gross),
                              operating_margin=rows(margin), ebit=rows(ebit)),
        balance_sheet=dict(stockholders_equity=rows(equity), total_debt=rows(debt), cash_and_investments=rows(cash),
                           customers_money=rows(prepaid)),
        cash_flow=dict(depreciation=rows(depreciation))), **extra)


def signs(result):
    return {s['name']: s['status'] for s in result['signs']}


def test_a_steady_company_shows_no_signs():
    result = check_deterioration(company())
    assert result['status'] == 'no signs' and result['tested'] == 3 and result['earlier_years'] == 5


FALLING_SALES = (100, 100, 100, 100, 100, 95, 90)
LOWER_MARGIN = (.2, .2, .2, .2, .2, .15, .14)


def test_two_signs_are_weaker_and_one_is_not():
    assert check_deterioration(company(sales=FALLING_SALES))['status'] == 'one sign'
    assert check_deterioration(company(sales=FALLING_SALES, margin=LOWER_MARGIN))['status'] == 'weaker'


@pytest.mark.parametrize('field,values,name', [
    ('sales', (100, 100, 100, 100, 100, 100, 70), 'Sales'),
    ('gross', (.4, .4, .4, .4, .4, .4, .2), 'Profitability'),
    ('gross', (.4, .4, .4, .4, .4, .2, .4), 'Profitability'),
    ('margin', (.2, .2, .2, .2, .2, -.1, .2), 'Profitability'),
    ('debt', (20, 20, 20, 20, 20, 20, 200), 'Debt'),
])
def test_one_bad_year_raises_nothing(field, values, name):
    assert signs(check_deterioration(company(**{field: values})))[name] == 'ok'


@pytest.mark.parametrize('field,values,name', [
    ('sales', FALLING_SALES, 'Sales'), ('gross', (.4, .4, .4, .4, .4, .35, .35), 'Profitability'),
    ('sales', (100, 100, 100, 100, 100, 70, 80), 'Sales'),
    ('margin', LOWER_MARGIN, 'Profitability'), ('ebit', (20, 20, 20, 20, 20, 8, 7), 'Profitability'),
    ('debt', (20, 20, 20, 20, 20, 90, 100), 'Debt'),
])
def test_two_bad_years_raise_the_sign(field, values, name):
    assert signs(check_deterioration(company(**{field: values})))[name] == 'worse'


def test_lower_profit_counts_once_not_three_times():
    result = check_deterioration(company(gross=(.4,) * 5 + (.3, .3), margin=LOWER_MARGIN, ebit=(20, 20, 20, 20, 20, 8, 7)))
    assert result['worse'] == 1 and result['status'] == 'one sign'


def test_debt_that_did_not_grow_is_no_second_sign_and_no_pass_when_profit_vanishes():
    result = check_deterioration(company(ebit=(20, 20, 20, 20, 20, -9, -9)))
    debt = next(s for s in result['signs'] if s['name'] == 'Debt')
    assert debt['status'] == 'unknown' and 'no operating profit' in debt['detail'] and 'inf' not in debt['detail']


@pytest.mark.parametrize('metrics', [
    {}, dict(financial_statements=None), company(sales=(100,) * 3, gross=(.4,) * 3, margin=(.2,) * 3, ebit=(20,) * 3),
    company(last=LAST + 1),                                      # nothing for the latest accounts
    company(last=None),                                          # saved before the year was recorded
    company(sales=(100, 100, 100, 100, None, 95, 90), gross=(), margin=(), ebit=()),  # a missing year
    company(sales=(float('nan'),) * 7, gross=(float('inf'),) * 7, margin=(), ebit=()),
])
def test_missing_history_is_never_a_pass(metrics):
    result = check_deterioration(metrics)
    assert result['status'] == 'cannot tell' and result['worse'] == 0
    assert result['tested'] < 2


@pytest.mark.parametrize('industry', ['Banks - Regional', 'Insurance - Life', 'REIT - Office'])
def test_banks_insurers_and_property_are_not_checked(industry):
    assert check_deterioration({**company(sales=FALLING_SALES, margin=LOWER_MARGIN), 'industry': industry})['status'] == 'not checked'


def test_growth_is_not_trusted_where_inflation_is_high():
    growing = company(sales=(100, 120, 140, 160, 180, 200, 220))
    assert signs(check_deterioration({**growing, 'reporting_currency': 'TRY'}))['Sales'] == 'unknown'
    assert signs(check_deterioration({**growing, 'reporting_currency': 'CNY'}))['Sales'] == 'ok'
    assert signs(check_deterioration({**company(sales=FALLING_SALES), 'reporting_currency': 'TRY'}))['Sales'] == 'worse'


def detail(result, name):
    return next(s['detail'] for s in result['signs'] if s['name'] == name)


@pytest.mark.parametrize('field,before,just,over,name', [
    ('sales', 100, (97, 95.1), (97, 95), 'Sales'), ('sales', 100, (90.1, 95), (90, 90), 'Sales'),
    ('gross', .3, (.271, .271), (.27, .27), 'Profitability'), ('gross', .1, (.081, .081), (.08, .08), 'Profitability'),
    ('margin', .2, (.161, .161), (.16, .16), 'Profitability'), ('margin', .05, (.031, .031), (.03, .03), 'Profitability'),
    ('ebit', 20, (15.1, 15.1), (15, 15), 'Profitability'),  # return on capital: 12.5% to 7.5%
    ('debt', 20, (59, 59), (60, 60), 'Debt'),               # 2.0 years of 25, net of 10 cash
    ('debt', 60, (84, 84), (85, 85), 'Debt'),               # from 2.0 years, a rise of 1.0
    ('ebit', 10, (5.3, 5.3), (5.2, 5.2), 'Profitability'),  # return on capital: 6.25% to 3.25%
    ('sales', 100, (90.5, 90.6), (90, 90), 'Sales'),
])
def test_exactly_on_each_limit_counts_and_just_inside_does_not(field, before, just, over, name):
    assert signs(check_deterioration(company(**{field: (before,) * 5 + just})))[name] == 'ok'
    assert signs(check_deterioration(company(**{field: (before,) * 5 + over})))[name] == 'worse'


def test_debt_needs_a_real_rise_as_well_as_a_high_level():
    always_high = company(debt=(110,) * 5 + (112, 112))
    assert signs(check_deterioration(always_high))['Debt'] == 'ok'
    lower_profit_only = company(debt=(60,) * 7, ebit=(20,) * 5 + (5, 5))
    assert signs(check_deterioration(lower_profit_only))['Debt'] == 'ok'
    net_cash = company(cash=(500,) * 7, ebit=(20,) * 5 + (-9, -9))
    assert signs(check_deterioration(net_cash))['Debt'] == 'ok'


def test_new_debt_with_no_profit_to_cover_it_is_worse():
    result = check_deterioration(company(debt=(20,) * 5 + (90, 90), ebit=(20,) * 5 + (-9, -9)))
    assert signs(result)['Debt'] == 'worse' and 'no operating profit' in detail(result, 'Debt')


def test_usual_is_the_middle_year_so_one_boom_does_not_set_it():
    assert signs(check_deterioration(company(margin=(.2, .2, .9, .2, .2, .19, .19))))['Profitability'] == 'ok'
    assert signs(check_deterioration(company(sales=(100, 100, 900, 100, 100, 101, 102))))['Sales'] == 'ok'


@pytest.mark.parametrize('margin,ebit,profitability,status', [
    ((-.1,) * 5 + (-.3, -.4), (-10,) * 5 + (-30, -40), 'worse', 'one sign'),     # deeper losses
    ((-.1,) * 7, (-10,) * 7, 'unknown', 'cannot tell'),                         # steady losses are no pass
    ((-.1,) * 5 + (.05, .1), (-10,) * 5 + (5, 10), 'unknown', 'cannot tell'),   # no good past to compare
    ((.2,) * 6 + (-.1,), (20,) * 6 + (-10,), 'unknown', 'cannot tell'),         # one loss: no sign, no pass
])
def test_a_company_with_losses_never_reads_as_no_signs(margin, ebit, profitability, status):
    result = check_deterioration(company(margin=margin, ebit=ebit))
    assert signs(result)['Profitability'] == profitability and result['status'] == status


def test_a_good_gross_margin_alone_does_not_clear_profitability():
    result = check_deterioration(company(margin=(), ebit=()))
    assert signs(result)['Profitability'] == 'unknown' and result['status'] == 'cannot tell'


@pytest.mark.parametrize('bad', [float('nan'), float('inf'), None, 'x'])
def test_an_unusable_figure_breaks_the_run_of_years(bad):
    metrics = company()
    metrics['financial_statements']['income_statement']['revenue'][-2]['value'] = bad
    result = check_deterioration(metrics)
    assert signs(result)['Sales'] == 'unknown' and 'has 1' in detail(result, 'Sales')


def test_a_year_without_sales_is_explained():
    result = check_deterioration(company(sales=(0, 100, 100, 100, 100, 100, 100)))
    assert signs(result)['Sales'] == 'unknown' and 'no sales' in detail(result, 'Sales')


def test_negative_capital_leaves_return_on_capital_out():
    result = check_deterioration(company(equity=(-50,) * 7))
    assert signs(result)['Profitability'] == 'ok' and 'Return on capital' not in detail(result, 'Profitability')


def test_four_years_are_enough_and_say_how_few_they_are():
    result = check_deterioration(company(**{f: v[-4:] for f, v in dict(
        sales=(100,) * 4, gross=(.4,) * 4, margin=(.2,) * 4, ebit=(20,) * 4, equity=(100,) * 4,
        debt=(20,) * 4, cash=(10,) * 4, depreciation=(5,) * 4).items()}))
    assert result['status'] == 'no signs' and result['earlier_years'] == 2


def test_reported_ebitda_wins_over_the_worked_out_one():
    metrics = company(debt=(20,) * 5 + (60, 60))
    metrics['financial_statements']['income_statement']['ebitda'] = rows((100,) * 7)
    assert signs(check_deterioration(metrics))['Debt'] == 'ok'


def test_sales_that_fell_from_a_peak_but_are_still_above_usual_are_not_weaker():
    assert signs(check_deterioration(company(sales=(100,) * 4 + (200, 150, 120))))['Sales'] == 'ok'
    assert signs(check_deterioration(company(sales=(100,) * 4 + (200, 150, 99))))['Sales'] == 'worse'


def test_high_inflation_hides_growth_but_not_a_fall():
    assert signs(check_deterioration({**company(sales=(100,) * 5 + (70, 80)), 'reporting_currency': 'TRY'}))['Sales'] == 'worse'
    steady = check_deterioration({**company(), 'reporting_currency': 'TRY'})
    assert steady['tested'] == 2 and steady['status'] == 'no signs'


def test_no_signs_needs_profitability_and_one_more():
    only_profit = check_deterioration(company(sales=(), debt=(20,) * 7, cash=()))
    assert only_profit['tested'] == 1 and only_profit['status'] == 'cannot tell'
    loss_with_net_cash = check_deterioration(company(margin=(-.1,) * 7, ebit=(-10,) * 7, cash=(500,) * 7))
    assert loss_with_net_cash['tested'] == 2 and loss_with_net_cash['status'] == 'cannot tell'


@pytest.mark.parametrize('margin,ebit', [
    ((0,) * 5 + (.05, .05), (0,) * 5 + (5, 5)),      # broke even before
    ((.01,) * 5 + (.01, 0), (1,) * 5 + (1, 0)),      # breaks even now
    ((-.5,) * 5 + (-.55, -.55), (-10,) * 7),         # not deep enough to be worse
    ((-3.5,) * 7, (20,) * 7),                        # bad sales data: the two figures disagree
    ((.2,) * 7, (1,) * 6 + (-1,)),
])
def test_no_profit_is_not_known_and_shows_the_figures(margin, ebit):
    result = check_deterioration(company(margin=margin, ebit=ebit))
    assert signs(result)['Profitability'] == 'unknown' and 'usually' in detail(result, 'Profitability')


def test_return_on_capital_can_stand_in_for_a_missing_margin():
    assert signs(check_deterioration(company(margin=())))['Profitability'] == 'ok'


def test_usual_leaves_out_the_two_recent_years():
    four = dict(sales=(100, 100, 88, 89), margin=(.2, .2, .15, .15))
    result = signs(check_deterioration(company(**four)))
    assert result['Sales'] == 'worse' and result['Profitability'] == 'worse'


HALF_PROFIT = (20,) * 5 + (5, 5)  # 10 before depreciation


@pytest.mark.parametrize('case,expected', [
    (dict(debt=(60,) * 5 + (65, 65), ebit=HALF_PROFIT), 'worse'),            # net debt up exactly 10%
    (dict(debt=(60,) * 5 + (64.9, 64.9), ebit=HALF_PROFIT), 'ok'),
    (dict(debt=(60,) * 5 + (60, 70), ebit=HALF_PROFIT), 'ok'),               # up in one year only
    (dict(debt=(30, 60, 60, 60, 60, 62, 62), ebit=HALF_PROFIT), 'ok'),       # usual is the middle, not the least
    (dict(debt=(60,) * 5 + (66, 110)), 'ok'),                                # heavy in one year only
    (dict(debt=(110,) * 5 + (122, 122)), 'ok'),                              # always heavy
    (dict(debt=(5,) * 5 + (100, 100)), 'worse'),                             # net cash before
    (dict(debt=(100,) * 7, ebit=(-9,) * 5 + (20, 20)), 'unknown'),           # nothing usual to compare with
    (dict(ebit=(20,) * 5 + (-9, 20)), 'ok'),                                 # profit is back
    (dict(ebit=(20,) * 5 + (-5, -5)), 'unknown'),                            # exactly nothing to cover it
])
def test_debt_cases(case, expected):
    assert signs(check_deterioration(company(**case)))['Debt'] == expected


def test_a_newer_balance_sheet_than_profit_figures_is_not_known():
    metrics = company()
    for key in ('total_debt', 'cash_and_investments'):
        metrics['financial_statements']['balance_sheet'][key].append({'year': LAST + 1, 'value': 5000})
    result = check_deterioration(metrics)
    assert signs(result)['Debt'] == 'unknown' and str(LAST + 1) in detail(result, 'Debt')


def test_new_borrowing_alone_is_one_sign_not_two():
    borrowed = (20,) * 5 + (140, 140)
    result = check_deterioration(company(debt=borrowed))
    assert signs(result) == {'Sales': 'ok', 'Profitability': 'worse', 'Debt': 'worse'}
    assert result['worse'] == 1 and result['status'] == 'one sign' and 'count as one sign' in detail(result, 'Debt')
    for ebit, status in ((18.1, 'one sign'), (18, 'weaker')):  # profit down 10% is a cause of its own
        assert check_deterioration(company(debt=borrowed, ebit=(20,) * 5 + (ebit,) * 2))['status'] == status
    assert check_deterioration(company(debt=borrowed, ebit=(20,) * 5 + (18, 20)))['status'] == 'one sign'
    assert check_deterioration(company(debt=borrowed, margin=LOWER_MARGIN))['status'] == 'weaker'
    assert check_deterioration(company(debt=borrowed, gross=(.4,) * 5 + (.3, .3)))['status'] == 'weaker'
    assert check_deterioration(company(debt=borrowed, sales=FALLING_SALES))['status'] == 'weaker'


@pytest.mark.parametrize('short', ['sales', 'margin', 'equity', 'gross', 'cash'])
def test_earlier_years_is_the_weakest_comparison_used(short):
    full = dict(sales=(100,) * 9, margin=(.2,) * 9, equity=(100,) * 9, gross=(.4,) * 9, cash=(10,) * 9,
                ebit=(20,) * 9, debt=(20,) * 9, depreciation=(5,) * 9)
    assert check_deterioration(company(**full))['earlier_years'] == 5
    assert check_deterioration(company(**{**full, short: full[short][-4:]}))['earlier_years'] == 2


def test_a_sign_that_was_not_tested_does_not_count_towards_earlier_years():
    result = check_deterioration(company(sales=(100,) * 3))
    assert signs(result)['Sales'] == 'unknown' and result['earlier_years'] == 5


def test_a_broken_year_is_skipped():
    metrics = company()
    metrics['financial_statements']['income_statement']['revenue'].append({'year': float('inf'), 'value': 1})
    assert check_deterioration(metrics)['status'] == 'no signs'


def test_a_lower_return_without_new_debt_is_still_a_sign():
    result = check_deterioration(company(equity=(100,) * 5 + (220, 220)))
    assert signs(result) == {'Sales': 'ok', 'Profitability': 'worse', 'Debt': 'ok'}
    assert result['worse'] == 1 and result['status'] == 'one sign'


# Debt 100 with 100 of cash: no net debt as reported. Operating profit before depreciation is 25 a year.
RICH = dict(debt=(100,) * 7, cash=(100,) * 7)


@pytest.mark.parametrize('case,expected', [
    (dict(prepaid=(0,) * 5 + (75, 75)), 'unknown'),            # 3.0 years without it, 0.0 before
    (dict(prepaid=(75,) * 7), 'ok'),                           # always held as much: nothing got heavier
    (dict(prepaid=(0,) * 5 + (49, 75)), 'ok'),                 # 1.96 years in one of the two: not worse
    (dict(prepaid=(0,) * 5 + (50, 75)), 'unknown'),            # exactly 2.0
    (dict(prepaid=(75, 75)), 'unknown'),                       # earlier years keep all their cash
    (dict(prepaid=(75,)), 'unknown'),                          # the year before is taken to be the same
    (dict(prepaid=(75,), cash=(100,) * 5 + (52, 100), debt=(100,) * 5 + (52, 100)), 'unknown'),  # but never over its cash
    (dict(prepaid=(75,), cash=(100,) * 5 + (49, 100), debt=(100,) * 5 + (49, 100)), 'ok'),
    (dict(prepaid=(49, 75)), 'ok'),                            # one lighter year is enough
    (dict(prepaid=(49,)), 'ok'),                               # light in the latest year
    (dict(prepaid=(75, None)), 'ok'),                          # nothing known for the latest year: as before
    (dict(prepaid=(0,) * 5 + (10, 10), ebit=(20,) * 5 + (20, -9)), 'unknown'),  # and no profit to cover it
    (dict(prepaid=(0,) * 5 + (900, 900), debt=(0,) * 7), 'ok'),  # never more than the cash there is
])
def test_an_ok_that_rests_on_customers_money_is_not_known(case, expected):
    assert signs(check_deterioration(company(**{**RICH, **case})))['Debt'] == expected


@pytest.mark.parametrize('prepaid', [(1, 1), (0, 0), (0,), (30, 0, 0), (10,) * 7])
def test_missing_figures_alone_raise_no_doubt(prepaid):
    # Always heavy: 4.0 years, with little or none of the cash from customers.
    result = check_deterioration(company(debt=(110,) * 7, prepaid=prepaid))
    assert signs(result)['Debt'] == 'ok' and 'The cash may be' not in detail(result, 'Debt')


def test_figures_from_a_currency_conversion():
    rate = .29  # 2.0 years on the nose, which floating point makes 1.9999999999999998
    exact = {k: tuple(v * rate for v in values) for k, values in dict(
        debt=(100,) * 7, cash=(120,) * 7, prepaid=(0,) * 5 + (70, 70), ebit=(20,) * 7, depreciation=(5,) * 7).items()}
    assert signs(check_deterioration(company(**exact)))['Debt'] == 'unknown'
    rate = .57  # own cash equals the debt, but floating point leaves a crumb of debt
    crumb = dict(debt=(100e6 * rate,) * 7, cash=(170e6 * rate,) * 7, prepaid=(70e6 * rate,) * 7, ebit=(20,) * 5 + (-5, -5))
    assert 170e6 * rate - 70e6 * rate < 100e6 * rate
    assert signs(check_deterioration(company(**crumb)))['Debt'] == 'ok'
    small = dict(**RICH, prepaid=(0,) * 5 + (.5, .5), ebit=(20,) * 5 + (-5, -5))  # small, but real
    assert signs(check_deterioration(company(**small)))['Debt'] == 'unknown'


def test_negative_cash_is_left_as_it_is():
    case = company(debt=(20,) * 7, cash=(10,) * 5 + (-1, -1), prepaid=(0,) * 5 + (75, 75))
    assert signs(check_deterioration(case))['Debt'] == 'ok' and 'customers' not in detail(check_deterioration(case), 'Debt')
    edge = company(debt=(100,) * 5 + (49, 100), cash=(100,) * 5 + (-1, 100), prepaid=(0,) * 5 + (75, 75))
    assert signs(check_deterioration(edge))['Debt'] == 'unknown'  # 50 owed the year before, so 2.0 years


def test_no_ebitda_figure_for_what_is_left_is_not_known():
    metrics = company(**RICH, prepaid=(0,) * 5 + (10, 10))
    metrics['financial_statements']['cash_flow']['depreciation'].pop()
    result = check_deterioration(metrics)
    assert signs(result)['Debt'] == 'unknown' and detail(result, 'Debt').endswith('Without it: 0.4 in 2024')


def test_customers_money_shows_both_figures():
    result = check_deterioration(company(**RICH, prepaid=(0,) * 5 + (60, 75)))
    text = detail(result, 'Debt')
    assert '0.0 then 0.0 in 2024 and 2025' in text and "may be customers' money" in text
    assert text.endswith('Without it: 2.4 in 2024 and 3.0 in 2025')
    fine = detail(check_deterioration(company(**RICH, prepaid=(0,) * 6 + (25,))), 'Debt')
    assert fine.endswith('Without money customers may have paid in advance: 1.0 in 2025') and 'The cash' not in fine
    assert 'customers' not in detail(check_deterioration(company(**RICH, prepaid=(0,) * 7)), 'Debt')
    assert 'customers' not in detail(check_deterioration(company(prepaid=(5,) * 7, debt=(0,) * 7)), 'Debt')
    assert 'customers' not in detail(check_deterioration(company(prepaid=(.1,) * 7)), 'Debt')  # 0.4 either way
    assert detail(check_deterioration(company(**RICH, prepaid=(25,))), 'Debt').endswith(': 1.0 in 2025')  # not the guess


def test_customers_money_never_makes_debt_worse_or_better():
    heavier = dict(debt=(20,) * 5 + (90, 100))
    for prepaid in ((), (0,) * 5 + (10, 10), (10,) * 7):
        assert signs(check_deterioration(company(**heavier, prepaid=prepaid)))['Debt'] == 'worse'
    unknown = company(ebit=(20,) * 5 + (-9, -9))
    unknown['financial_statements']['balance_sheet']['customers_money'] = rows((5,) * 7)
    result = check_deterioration(unknown)
    assert signs(result)['Debt'] == 'unknown' and 'customers' not in detail(result, 'Debt')


def test_a_light_debt_stays_ok_whatever_came_before():
    # Losses in earlier years leave nothing usual to compare with, but debt is light now either way.
    case = dict(**RICH, ebit=(-9,) * 5 + (20, 20))
    assert signs(check_deterioration(company(**case, prepaid=(10,) * 7)))['Debt'] == 'ok'
    assert signs(check_deterioration(company(**case, prepaid=(10,) * 5 + (25, 75))))['Debt'] == 'ok'  # heavy in one year only
    assert signs(check_deterioration(company(**case, prepaid=(10,) * 5 + (75, 75))))['Debt'] == 'unknown'


def test_a_guess_for_the_year_before_raises_no_doubt_by_itself():
    result = check_deterioration(company(debt=(100,) * 7, cash=(100,) * 6 + (0,), prepaid=(75,)))
    assert signs(result)['Debt'] == 'ok' and 'customers' not in detail(result, 'Debt')


def test_customers_money_only_in_the_past_raises_no_doubt_now():
    crumb = 100e6 * .57 - 80e6 * .57 - 20e6 * .57  # nothing, but for floating point
    assert crumb > 0
    case = company(debt=(100,) * 7, cash=(100,) + (45,) * 6, ebit=(-9, 20, 20, -9, -9, 20, 20), prepaid=(50,) + (0,) * 4 + (crumb,) * 2)
    assert signs(check_deterioration(case))['Debt'] == 'ok'


def test_no_signs_is_lost_when_debt_was_the_second_test():
    case = dict(**RICH, sales=(100,) * 3)
    assert check_deterioration(company(**case))['status'] == 'no signs'
    assert check_deterioration(company(**case, prepaid=(0,) * 5 + (75, 75)))['status'] == 'cannot tell'
