"""Is the business getting worse, against its own past? A warning only: never a rating."""
import inspect

import pytest

from MOSEE import analysis_runner, mosee_intelligence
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
    assert result['status'] == 'no signs' and result['tested'] == 4


FALLING_SALES = (100, 100, 100, 100, 100, 95, 90)
LOWER_MARGIN = (.2, .2, .2, .2, .2, .15, .14)


def test_two_signs_are_getting_worse_and_one_is_not():
    assert check_deterioration(company(sales=FALLING_SALES))['status'] == 'one sign'
    assert check_deterioration(company(sales=FALLING_SALES, margin=LOWER_MARGIN))['status'] == 'getting worse'


@pytest.mark.parametrize('field,values,name', [
    ('sales', (100, 100, 100, 100, 100, 100, 70), 'Sales'),
    ('sales', (100, 100, 100, 100, 100, 70, 80), 'Sales'),
    ('gross', (.4, .4, .4, .4, .4, .4, .2), 'Gross margin'),
    ('gross', (.4, .4, .4, .4, .4, .2, .4), 'Gross margin'),
    ('margin', (.2, .2, .2, .2, .2, .2, -.1), 'Profitability'),
    ('debt', (20, 20, 20, 20, 20, 20, 200), 'Debt'),
])
def test_one_bad_year_raises_nothing(field, values, name):
    assert signs(check_deterioration(company(**{field: values})))[name] == 'ok'


@pytest.mark.parametrize('field,values,name', [
    ('sales', FALLING_SALES, 'Sales'), ('gross', (.4, .4, .4, .4, .4, .35, .35), 'Gross margin'),
    ('margin', LOWER_MARGIN, 'Profitability'), ('ebit', (20, 20, 20, 20, 20, 8, 7), 'Profitability'),
    ('debt', (20, 20, 20, 20, 20, 90, 100), 'Debt'),
])
def test_two_bad_years_raise_the_sign(field, values, name):
    assert signs(check_deterioration(company(**{field: values})))[name] == 'worse'


def test_lower_profit_counts_once_not_twice():
    result = check_deterioration(company(margin=LOWER_MARGIN, ebit=(20, 20, 20, 20, 20, 8, 7)))
    assert result['worse'] == 1 and result['status'] == 'one sign'


def test_losses_with_debt_raise_the_debt_sign():
    result = check_deterioration(company(ebit=(20, 20, 20, 20, 20, -9, -9)))
    debt = next(s for s in result['signs'] if s['name'] == 'Debt')
    assert debt['status'] == 'worse' and 'no operating profit' in debt['detail'] and 'inf' not in debt['detail']


@pytest.mark.parametrize('metrics', [
    {}, dict(financial_statements=None), company(sales=(100,) * 3, gross=(.4,) * 3, margin=(.2,) * 3, ebit=(20,) * 3),
    company(last=LAST + 1),                                      # nothing for the latest accounts
    company(last=None),                                          # saved before the year was recorded
    company(sales=(100, 100, 100, 100, None, 95, 90), gross=(), margin=(), ebit=()),  # a missing year
    company(sales=(float('nan'),) * 7, gross=(float('inf'),) * 7, margin=(), ebit=()),
])
def test_missing_history_is_never_a_pass(metrics):
    result = check_deterioration(metrics)
    assert result['status'] == 'not enough history' and result['worse'] == 0
    assert result['tested'] < 3


@pytest.mark.parametrize('industry', ['Banks - Regional', 'Insurance - Life', 'REIT - Office'])
def test_banks_insurers_and_property_are_not_checked(industry):
    assert check_deterioration({**company(sales=FALLING_SALES, margin=LOWER_MARGIN), 'industry': industry})['status'] == 'not checked'


def test_growth_is_not_trusted_where_inflation_is_high():
    growing = company(sales=(100, 120, 140, 160, 180, 200, 220))
    assert signs(check_deterioration({**growing, 'reporting_currency': 'TRY'}))['Sales'] == 'unknown'
    assert signs(check_deterioration({**growing, 'reporting_currency': 'CNY'}))['Sales'] == 'ok'
    assert signs(check_deterioration({**company(sales=FALLING_SALES), 'reporting_currency': 'TRY'}))['Sales'] == 'worse'


def test_the_price_plays_no_part_and_the_rating_is_already_final():
    metrics = company(sales=FALLING_SALES)
    assert check_deterioration({**metrics, 'current_price': 1}) == check_deterioration({**metrics, 'current_price': 999})
    source = inspect.getsource(analysis_runner.run_single_analysis)
    assert source.index('generate_mosee_intelligence(') < source.index('check_deterioration(all_metrics)')
    assert 'deterioration' not in inspect.getsource(mosee_intelligence).replace('for any deterioration', '')
