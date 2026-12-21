import pandas as pd
import pytest

from MOSEE.analysis_runner import _earnings_basis
from MOSEE.data_retrieval.fundamental_data import income_statement_data_dic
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
    for price in (good.valuation.composite_conservative * .95, 10000):
        assert report(price, interest_coverage=cover).verdict == report(price).verdict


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
