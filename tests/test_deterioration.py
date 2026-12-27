"""Is the business weaker than its own past? A warning only: never a rating."""
import pytest

from MOSEE.scoring.deterioration import check_deterioration

LAST = 2025


def rows(values, last=LAST):
    return [{'year': last - len(values) + 1 + i, 'value': v} for i, v in enumerate(values) if v is not None]


def company(sales=(100,) * 7, gross=(.4,) * 7, margin=(.2,) * 7, ebit=(20,) * 7, equity=(100,) * 7,
            debt=(20,) * 7, cash=(10,) * 7, depreciation=(5,) * 7, last=LAST, **extra):
    return dict(industry='Software', reporting_currency='USD', financial_statements=dict(
        income_statement=dict(latest_year=last, revenue=rows(sales), gross_margin=rows(gross),
                              operating_margin=rows(margin), ebit=rows(ebit)),
        balance_sheet=dict(stockholders_equity=rows(equity), total_debt=rows(debt), cash_and_investments=rows(cash)),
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
    ('ebit', 20, (15.1, 15.1), (12, 12), 'Profitability'),  # return on capital: 12.5% to 7.5%
    ('debt', 20, (59, 59), (60, 60), 'Debt'),               # 2.0 years of 25, net of 10 cash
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
