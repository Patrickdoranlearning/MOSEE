import pandas as pd
import pytest

from MOSEE.analysis_runner import _earnings_basis
from MOSEE.data_retrieval.fundamental_data import customers_money, customers_money_by_year, income_statement_data_dic
from MOSEE.mosee_intelligence import generate_mosee_intelligence, compute_implied_annual_return
from MOSEE.scoring.quality_capitulation import survival_checks


def checks(**overrides):
    inputs = dict(interest_coverage=1.5, total_debt=500, net_debt=500,
                  current_ebitda=100, normal_ebitda=200, fcf_latest=10, cash_latest=60)
    return survival_checks(**{**inputs, **overrides})


def report(price=1, averaged=False, **overrides):
    fcf = -40 if averaged else 10
    metrics = dict(earnings_equity=.2, eps=10, book_value_per_share=80,
                   owner_earnings_per_share=10, shares_outstanding=1,
                   free_cash_flow=fcf, average_free_cash_flow=10,
                   survival_checks=checks(fcf_latest=fcf, **overrides))
    return generate_mosee_intelligence('X', price, metrics)


def test_thresholds_and_unknowns():
    assert checks()['overall'] == 'pass'
    assert checks(interest_coverage=1.49)['checks']['interest cover'] == 'fail'
    assert checks(net_debt=501)['checks']['current leverage'] == 'fail'
    assert checks(net_debt=350, normal_ebitda=100)['overall'] == 'pass'
    assert checks(net_debt=351, normal_ebitda=100)['checks']['normal leverage'] == 'fail'
    assert checks(interest_coverage=None, total_debt=0, net_debt=0)['overall'] == 'pass'
    assert checks(interest_coverage=None, total_debt=None)['overall'] == 'unknown'
    assert checks(normal_ebitda=None)['checks']['normal leverage'] == 'unknown'
    assert checks(fcf_latest=None)['checks']['cash runway'] == 'unknown'
    assert checks(interest_coverage=1, normal_ebitda=None)['overall'] == 'fail'


@pytest.mark.parametrize('net_debt,normal,state', [
    (-1, None, 'pass'), (0, None, 'pass'), (-1, float('nan'), 'pass'),
    (1, None, 'unknown'), (None, None, 'unknown'),
    (float('nan'), None, 'unknown'), (float('-inf'), None, 'unknown'),
    (-1, -5, 'unknown'), (-1, 0, 'unknown'),  # average profit known, and not positive
])
def test_net_cash_passes_an_unknown_average(net_debt, normal, state):
    result = checks(net_debt=net_debt, normal_ebitda=normal)
    assert result['checks']['normal leverage'] == state
    assert result['normal_leverage'] is None
    assert result.get('normal_leverage_basis') == ('net cash' if state == 'pass' else None)


def test_deposits_at_a_bank_are_not_net_cash():
    bank = checks(net_debt=-1, normal_ebitda=None, is_unmodeled_financial=True)
    assert bank['checks']['normal leverage'] == 'unknown'
    assert 'normal_leverage_basis' not in bank


@pytest.mark.usefixtures('good_company')
def test_net_cash_leaves_every_other_check_alone():
    cash = dict(net_debt=-1, normal_ebitda=None)
    assert checks(**cash)['overall'] == 'pass'
    assert checks(**cash, interest_coverage=1)['overall'] == 'fail'
    assert checks(**cash, interest_coverage=None)['overall'] == 'unknown'
    assert checks(**cash, current_ebitda=-5)['overall'] == 'unknown'
    assert checks(**cash, fcf_latest=-40, cash_latest=59)['overall'] == 'fail'
    gate = next(g for g in report(**cash).verdict_rationale['gates'] if g['gate'] == 'Survival')
    assert gate['passed'] and 'at least as much cash as debt' in gate['detail']
    # Meant: with a long record and a low enough price, nothing else stands in the way.
    assert report(**cash).verdict == report().verdict
    assert report(**dict(cash, net_debt=1)).verdict.value == 'WATCHLIST'


@pytest.mark.usefixtures('good_company')
def test_net_cash_does_not_lift_the_short_history_cap():
    metrics = dict(earnings_equity=.2, eps=10, book_value_per_share=80, owner_earnings_per_share=10,
                   shares_outstanding=1, free_cash_flow=10, observed_income_years=4,
                   survival_checks=checks(net_debt=-1, normal_ebitda=None))
    result = generate_mosee_intelligence('X', 1, metrics)
    assert result.verdict.value == 'WATCHLIST'
    assert 'short history' in result.recommendation


@pytest.mark.usefixtures('good_company')
@pytest.mark.parametrize('cover,state', [(None, 'unknown'), (1.49, 'fail')])
def test_only_buy_side_capped(cover, state):
    good = report()
    capped = report(interest_coverage=cover)
    assert good.verdict.value in ('BUY', 'STRONG BUY', 'ACCUMULATE')
    assert capped.verdict.value == 'WATCHLIST'
    assert f'survival {state}: interest cover' in capped.recommendation
    assert 'buy' not in str(capped.action_items).lower()
    assert capped.margin_of_safety == good.margin_of_safety > 0
    assert capped.valuation.composite_conservative == good.valuation.composite_conservative > 0
    for price in (good.valuation.composite_base * .51, 10000):
        assert report(price, interest_coverage=cover).verdict == report(price).verdict


@pytest.mark.usefixtures('good_company')
@pytest.mark.parametrize('cash,state', [(59, 'fail'), (60, 'pass'), (None, 'unknown')])
def test_runway_is_required_to_lift_average_cap(cash, state):
    assert checks(fcf_latest=-40, cash_latest=cash)['checks']['cash runway'] == state
    result = report(averaged=True, cash_latest=cash)
    assert result.valuation.averaged_fcf and result.valuation.method_count == 3
    assert compute_implied_annual_return(result, {}) is None
    if state == 'pass':
        assert result.verdict.value in ('BUY', 'STRONG BUY', 'ACCUMULATE')
    else:
        assert result.verdict.value == 'WATCHLIST'
        assert f'survival {state}: cash runway' in result.recommendation


@pytest.mark.usefixtures('good_company')
def test_normal_ebitda_uses_earnings_window_and_never_substitutes_current():
    dates = pd.date_range('2005-12-31', periods=20, freq='YE')
    frame = pd.DataFrame({'Net Income': 75., 'Total Revenue': 1000., 'EBIT': 100.,
                          'Gross Profit': 300.}, index=dates).T
    dep = pd.Series([1000.] * 10 + [10.] * 10, index=dates)
    audit = {}
    _earnings_basis(income_statement_data_dic(frame), audit=audit, depreciation=dep)
    assert audit['normal_ebitda'] == 110
    frame.loc['EBITDA'] = 250.
    audit = {}
    _earnings_basis(income_statement_data_dic(frame.iloc[:, -5:]), audit=audit)
    assert audit.get('normal_ebitda') is None
    assert report(normal_ebitda=None).verdict.value == 'WATCHLIST'


def missing_interest(**overrides):
    inputs = dict(interest_expense=None, ebit=125., operating_income=150., ebit_gains_latest=0.,
                  income_year=2025, balance_year=2025, prior_debt=450.,
                  original_reporting_currency='USD')
    return {**inputs, **overrides}


@pytest.mark.parametrize('changes', [
    dict(ebit=124.5),  # 24.9%
    dict(ebit=None), dict(ebit=float('nan')), dict(ebit=0), dict(ebit=-1),
    dict(operating_income=124), dict(ebit_gains_latest=1), dict(ebit_gains_latest=None),
    dict(interest_expense=0), dict(interest_expense=-2), dict(interest_expense=2),
    dict(balance_year=2024), dict(balance_year=None, income_year=None),
    dict(original_reporting_currency='BRL'), dict(original_reporting_currency=None),
    dict(industry='Banks - Regional'), dict(is_unmodeled_financial=True),
    dict(prior_debt=501),
])
def test_inference_cannot_turn_uncertainty_into_failure_or_pass(changes):
    result = checks(interest_coverage=None, interest_inputs=missing_interest(**changes))
    assert result['overall'] == result['checks']['interest cover'] == 'unknown'
    assert 'interest_cover_basis' not in result


def test_inference_requires_explicit_missing_expense_and_positive_debt():
    inputs = missing_interest()
    for debt, expected in [(None, 'unknown'), (0, 'pass'), (-1, 'unknown')]:
        result = checks(interest_coverage=None, total_debt=debt, interest_inputs=inputs)
        assert result['checks']['interest cover'] == expected
        assert 'interest_cover_basis' not in result
    assert checks(interest_coverage=1.49, interest_inputs=inputs)['overall'] == 'fail'
    del inputs['interest_expense']
    assert checks(interest_coverage=None, interest_inputs=inputs)['overall'] == 'unknown'


def test_inference_at_threshold_uses_worse_debt_and_lower_profit():
    inputs = missing_interest(ebit=200, operating_income=155, ebit_gains_latest=5, prior_debt=600)
    result = checks(interest_coverage=None, interest_inputs=inputs)
    assert result['overall'] == result['checks']['interest cover'] == 'pass'
    assert result['interest_coverage'] is None
    assert result['interest_cover_basis'] == 'inferred'
    assert result['interest_cover_ebit'] == 150
    assert result['interest_cover_debt'] == 600
    assert result['interest_cover_rate'] == pytest.approx(1 / 6)
    assert not result['interest_cover_prior_debt_missing']
    assert result['total_debt'] == 500


@pytest.mark.usefixtures('good_company')
def test_estimate_reaches_verdict_without_overriding_other_checks():
    inputs = missing_interest(original_reporting_currency='GBp', prior_debt=None, operating_income=None)
    for normal, passed in [(200, True), (None, False)]:
        result = report(interest_coverage=None, interest_inputs=inputs, normal_ebitda=normal)
        gate = next(g for g in result.verdict_rationale['gates'] if g['gate'] == 'Survival')
        assert gate['passed'] is passed
        assert 'pass (estimated)' in gate['detail'] and 'latest debt only' in gate['detail']
        assert (result.verdict.value in ('BUY', 'STRONG BUY', 'ACCUMULATE')) is passed


@pytest.mark.usefixtures('good_company')
def test_direct_intelligence_uses_the_same_missing_interest_rule():
    metrics = dict(missing_interest(), earnings_equity=.2, eps=10, book_value_per_share=80,
                   owner_earnings_per_share=10, shares_outstanding=1, free_cash_flow=10,
                   total_debt=500, net_debt=500, current_ebitda=100, normal_ebitda=200)
    result = generate_mosee_intelligence('X', 1, metrics)
    assert result.verdict.value in ('BUY', 'STRONG BUY', 'ACCUMULATE')
    assert 'pass (estimated)' in str(result.verdict_rationale['gates'])
    metrics['interest_expense'] = 0
    assert generate_mosee_intelligence('X', 1, metrics).verdict.value == 'WATCHLIST'


@pytest.mark.usefixtures('good_company')
def test_direct_observed_cover_keeps_existing_survival_cap():
    metrics = dict(earnings_equity=.2, eps=10, book_value_per_share=80,
                   owner_earnings_per_share=10, shares_outstanding=1, free_cash_flow=10,
                   total_debt=500, net_debt=500, current_ebitda=100, normal_ebitda=200,
                   interest_expense=10, interest_coverage=12.5)
    result = generate_mosee_intelligence('X', 1, metrics)
    assert result.verdict.value == 'WATCHLIST'
    assert 'survival unknown: normal leverage' in result.recommendation


@pytest.mark.usefixtures('good_company')
def test_inferred_pass_never_lifts_unknown_interest_earnings_guard():
    dates = pd.date_range('2020-12-31', periods=6, freq='YE')
    frame = pd.DataFrame({'Net Income': [75.] * 5 + [20.], 'Total Revenue': 1000.,
                          'EBIT': 125., 'Gross Profit': 300.}, index=dates).T
    audit = {}
    amount, _, _ = _earnings_basis(income_statement_data_dic(frame), total_debt=500, audit=audit)
    assert amount == 20 and audit['guard'] == 'unknown interest'
    survival = checks(interest_coverage=None, interest_inputs=missing_interest())
    assert survival['overall'] == 'pass'
    result = generate_mosee_intelligence('X', 1, dict(
        earnings_equity=.2, eps=10, book_value_per_share=80, owner_earnings_per_share=10,
        shares_outstanding=1, free_cash_flow=10, earnings_audit=audit, survival_checks=survival))
    assert result.verdict.value == 'WATCHLIST' and result.verdict_rationale['research_cap']


@pytest.mark.parametrize('kind, basis', [('prepaid', 'reported'), ('prepaid_ceiling', 'ceiling')])
def test_customers_money_can_only_make_a_check_unknown(kind, basis):
    cash = dict(total_debt=501, net_debt=-499, liquid_assets=1000)
    result = checks(**cash, **{kind: 9999})  # never more than the cash there is
    assert result['net_debt'] == -499
    assert result['checks']['current leverage'] == 'unknown'  # 501 / 100 is over the limit: no fail, so no reason to sell
    assert result['checks']['normal leverage'] == 'pass'  # 501 / 200 is inside the limit anyway
    assert result['overall'] == 'unknown'
    assert result['customers_money'] == dict(amount=1000, basis=basis, doubtful=['current leverage'])
    assert checks(**cash, **{kind: 998})['overall'] == 'pass'
    # A check that already fails stays failed.
    failing = checks(total_debt=900, net_debt=600, liquid_assets=300, **{kind: 300})
    assert failing['checks']['current leverage'] == failing['overall'] == 'fail'


@pytest.mark.parametrize('kind', ['prepaid', 'prepaid_ceiling'])
def test_net_cash_that_may_be_customers_money_is_no_pass(kind):
    net_cash = dict(total_debt=500, net_debt=-500, normal_ebitda=None, liquid_assets=1000)
    assert checks(**net_cash)['normal_leverage_basis'] == 'net cash'
    result = checks(**net_cash, **{kind: 700})
    assert result['checks']['normal leverage'] == 'unknown' and 'normal_leverage_basis' not in result
    # Own cash equal to the debt still passes after a currency conversion.
    even = dict(total_debt=1e6 * 1.15, net_debt=1e6 * 1.15 - 3e6 * 1.15, normal_ebitda=None, liquid_assets=3e6 * 1.15)
    assert checks(**even, **{kind: 2e6 * 1.15})['checks']['normal leverage'] == 'pass'


@pytest.mark.parametrize('kind', ['prepaid', 'prepaid_ceiling'])
def test_runway_on_customers_money_is_not_proof(kind):
    burn = dict(total_debt=0, net_debt=-100, fcf_latest=-40, cash_latest=100, liquid_assets=100)
    assert checks(**burn)['checks']['cash runway'] == 'pass'
    assert checks(**burn, **{kind: 90})['checks']['cash runway'] == 'unknown'
    assert checks(**burn, **{kind: 40})['checks']['cash runway'] == 'pass'
    assert checks(**{**burn, 'cash_latest': 50}, **{kind: 90})['checks']['cash runway'] == 'fail'


@pytest.mark.parametrize('amount', [None, 0, float('nan'), -5])
def test_no_known_prepayments_changes_nothing(amount):
    assert checks(liquid_assets=100, prepaid=amount) == checks()
    assert checks(liquid_assets=None, prepaid=50) == checks()


@pytest.mark.usefixtures('good_company')
def test_customers_money_blocks_a_buy_and_says_why():
    cash = dict(total_debt=500, net_debt=-500, normal_ebitda=None, liquid_assets=1000)
    assert report(**cash).verdict.value in ('BUY', 'STRONG BUY', 'ACCUMULATE')
    for kind in ('prepaid', 'prepaid_ceiling'):
        held = report(**cash, **{kind: 800})
        assert held.verdict.value == 'WATCHLIST'
        assert "cash may be customers' money" in held.recommendation
        assert held.margin_of_safety == report(**cash).margin_of_safety


def sheet(**rows):
    return pd.DataFrame({pd.Timestamp('2025-03-31'): {k: 1. for k in rows}, pd.Timestamp('2026-03-31'): rows})


JET2 = {'Current Liabilities': 3149.7, 'Current Debt And Capital Lease Obligation': 288.6, 'Payables': 642.2,
        'Accounts Payable': 189.8, 'Current Provisions': 57.3, 'Current Debt': 47.8}


def test_customers_money_from_a_balance_sheet():
    assert customers_money(sheet(**JET2)) == (None, pytest.approx(2161.6))
    assert customers_money(sheet(**JET2, **{'Current Deferred Revenue': 900.})) == (900, None)
    # This line can hold deferred tax too, so it is not a figure for customers' money.
    assert customers_money(sheet(**JET2, **{'Current Deferred Liabilities': 800.})) == (None, pytest.approx(2161.6))
    # Leases count as debt wherever they are listed, and a negative line never raises the ceiling.
    short = {'Current Liabilities': 100., 'Payables': 30.}
    assert customers_money(sheet(**short, **{'Current Debt': 10., 'Current Capital Lease Obligation': 60.})) == (None, 0)
    assert customers_money(sheet(**short, **{'Current Accrued Expenses': -20.})) == (None, 70)
    assert customers_money(sheet(**short, **{'Short Term Debt': 25., 'Current Provisions': -500.})) == (None, 45)
    # An empty or zero label is no label, even with a figure the year before.
    for empty in (float('nan'), 0.):
        assert customers_money(sheet(**JET2, **{'Current Deferred Revenue': empty})) == (None, pytest.approx(2161.6))
    # The combined line already holds the accruals.
    assert customers_money(sheet(**{'Current Liabilities': 100., 'Payables': 30., 'Current Accrued Expenses': 20.})) == (None, 50)
    assert customers_money(sheet(**{'Current Liabilities': 100., 'Payables And Accrued Expenses': 50., 'Payables': 30.,
                                    'Current Accrued Expenses': 20.})) == (None, 50)


def test_customers_money_by_year_keeps_to_one_basis():
    def years(**rows):
        return customers_money_by_year(pd.DataFrame(rows, index=pd.to_datetime(['2024-03-31', '2025-03-31', '2026-03-31'])).T)
    lines = {'Current Liabilities': [100., 100., 100.], 'Payables': [30., 40., 50.]}
    nan = float('nan')
    assert years(**lines).tolist() == [70, 60, 50]
    assert years(**lines, **{'Current Deferred Revenue': [5., 6., 7.]}).tolist() == [5, 6, 7]
    # A reported figure and a ceiling do not compare, so the odd year out is not known.
    assert years(**lines, **{'Current Deferred Revenue': [nan, 6., 7.]}).fillna(-1).tolist() == [-1, 6, 7]
    assert years(**lines, **{'Current Deferred Revenue': [5., 6., nan]}).fillna(-1).tolist() == [-1, -1, 50]
    assert years(**{'Total Assets': [1., 2., 3.]}).isna().all()


@pytest.mark.parametrize('rows', [
    {'Payables': 30.}, {'Current Liabilities': 100.}, {'Current Liabilities': 30., 'Payables': 30.}, {'Total Assets': 5.},
])
def test_an_incomplete_balance_sheet_says_nothing(rows):
    assert customers_money(sheet(**rows)) == (None, None)
