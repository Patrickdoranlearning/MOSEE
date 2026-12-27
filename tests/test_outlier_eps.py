"""One freak year must never set the P/E valuation (EXOR 2024, NELLY 2025)."""
import pandas as pd
import pytest

from MOSEE.analysis_runner import _earnings_basis
from MOSEE.data_retrieval.fundamental_data import income_statement_data_dic
from MOSEE.scoring.quality_capitulation import survival_checks
from MOSEE.mosee_intelligence import generate_mosee_intelligence
from MOSEE.valuation_range import create_earnings_range


def statement(values, ebit=100):
    return pd.DataFrame({'Net Income': values, 'EBIT': ebit, 'Total Revenue': 1000.,
                         'Gross Profit': 300.},
                        index=pd.date_range('2018-12-31', periods=len(values), freq='YE')).T


def test_no_gain_inferred_from_a_spike():
    # All EBIT estimates are 100, median conversion is 75/100.
    income = income_statement_data_dic(statement([75.] * 5 + [175.]))
    assert _earnings_basis(income) == (75, 'through cycle', 6)
    income['common_income_latest'] = None
    assert _earnings_basis(income)[0] is None


def test_nelly_outlier_remains_at_least_as_cautious():
    usd_per_sek = 16040896.55727148 / 168500000
    reported = statement([-71.7, -1.5, 83.4, 168.5]) * 1e6 * usd_per_sek
    amount, method, years = _earnings_basis(income_statement_data_dic(reported))
    assert amount == pytest.approx(44675000 * usd_per_sek)
    assert (method, years) == ('short history', 4)
    value = create_earnings_range(amount / 29293399, .15, 48.13)
    assert round(value.conservative, 2) == 1.75 <= 2.63


@pytest.mark.usefixtures('good_company')
@pytest.mark.parametrize('latest, expected', [(175, (4 * 75 + 175) / 5), (50, 50)])
def test_refusal_caps_buy_even_with_six_observations(latest, expected):
    income = income_statement_data_dic(statement([75.] * 5 + [latest], ebit=-1))
    amount, method, years = _earnings_basis(income)
    assert (amount, method, years) == (expected, 'normalisation refused', 5)
    checks = survival_checks(total_debt=0, net_debt=0, current_ebitda=1, normal_ebitda=1, fcf_latest=10)
    metrics = dict(survival_checks=checks, earnings_equity=.2, eps=amount/10, free_cash_flow=10, shares_outstanding=1,
                   owner_earnings_per_share=10, observed_income_years=6, normal_earnings_method=method)
    report = generate_mosee_intelligence('X', 1, metrics)
    assert report.verdict.value == 'WATCHLIST'
    assert 'normalisation refused' in report.recommendation


def test_gain_changes_short_history_base_without_changing_latest():
    reported = statement([75.] * 3 + [175.])
    reported.loc['Total Unusual Items'] = [0., 0., 0., 125.]
    reported.loc['Gain On Sale Of Business'] = [0., 0., 0., 125.]
    reported.loc['Tax Effect Of Unusual Items'] = [0., 0., 0., 25.]
    income = income_statement_data_dic(reported)
    assert _earnings_basis(income) == (75., 'short history', 4)
    assert income['net_income_latest'] == 175.


def test_growth_uses_a_decade_for_every_series(monkeypatch):
    from MOSEE import analysis_runner as runner
    growth = [1.08 ** year for year in range(20)]
    frame = statement([75 * g for g in growth], ebit=[100 * g for g in growth])
    frame.loc['Total Revenue'] = [1000 * g for g in growth]
    frame.loc['Gross Profit'] = [300 * g for g in growth]
    module = runner.calculate_normalized_earnings

    def check(statements):
        for series in statements['income_statement'].values():
            assert series.index.equals(frame.columns[-10:])
        return module(statements)

    monkeypatch.setattr(runner, 'calculate_normalized_earnings', check)
    income = income_statement_data_dic(frame)
    amount, method, years = _earnings_basis(income)
    assert (method, years) == ('through cycle', 10)
    assert income['net_income'].median() < 75 * growth[10] <= amount <= 75 * growth[-1]


def test_fallback_does_not_reach_past_a_gap():
    frame = statement([1000., 1000., 10., 20., float('nan'), 40., 50.], ebit=-1)
    amount, method, years = _earnings_basis(income_statement_data_dic(frame))
    assert method == 'normalisation refused'
    assert years == 4 and amount == (10 + 20 + 40 + 50) / 4


@pytest.mark.usefixtures('good_company')
def test_recovery_interest_guard_and_research_cap():
    frame = statement([75.] * 5 + [20.])
    frame.loc['Interest Expense'] = 30.
    frame.loc['Tax Provision'] = 17.5
    audit = {}
    amount, _, _ = _earnings_basis(income_statement_data_dic(frame), audit=audit)
    assert audit['through_cycle_common'] == 75
    assert amount == (100 - 30) * (1 - 17.5 / 70) == 52.5
    checks = survival_checks(total_debt=0, net_debt=0, current_ebitda=1, normal_ebitda=1, fcf_latest=10)
    metrics = dict(survival_checks=checks, earnings_equity=.2, eps=amount/10, free_cash_flow=10, shares_outstanding=1,
                   owner_earnings_per_share=10, observed_income_years=6)
    assert generate_mosee_intelligence('X', 1, metrics).verdict.value in ('BUY', 'STRONG BUY', 'ACCUMULATE')
    report = generate_mosee_intelligence('X', 1, dict(metrics, earnings_audit=audit))
    assert report.verdict.value == 'WATCHLIST'
    assert report.confidence == audit['module_confidence'] == 'LOW'
    assert 'normal earnings above latest year: research only' in report.recommendation
    frame.loc['Interest Expense', frame.columns[-1]] = float('nan')
    income = income_statement_data_dic(frame)
    assert _earnings_basis(income)[0] == 20
    assert _earnings_basis(income, total_debt=0)[0] == 75


@pytest.mark.parametrize('latest', [-10., 0.])
def test_nonpositive_latest_overrides_positive_through_cycle(latest):
    income = income_statement_data_dic(statement([50.] * 9 + [latest]))
    audit = {}
    amount, _, _ = _earnings_basis(income, total_debt=0, audit=audit)
    assert audit['through_cycle_common'] == 50.
    assert amount == latest


def test_guard_compares_common_income_after_gains():
    frame = statement([50.] * 9 + [90.])
    frame.loc['Net Income Common Stockholders'] = frame.loc['Net Income'] * .8
    frame.loc['Extraordinary Item Net Of Tax'] = [0.] * 9 + [100.]
    audit = {}
    amount, _, _ = _earnings_basis(income_statement_data_dic(frame), total_debt=0, audit=audit)
    assert audit['through_cycle_common'] == 40
    assert audit['latest_after_gains'] == amount == -8


def test_tax_credit_cannot_lift_the_ceiling_and_guarded_earnings_give_no_return():
    from MOSEE.mosee_intelligence import compute_implied_annual_return
    frame = statement([75.] * 5 + [20.])
    frame.loc['Interest Expense'] = 30.
    frame.loc['Tax Provision'] = [17.5] * 5 + [-10.]
    audit = {}
    amount, _, _ = _earnings_basis(income_statement_data_dic(frame), audit=audit)
    assert audit['tax_rate'] == .25 and amount == 52.5
    checks = survival_checks(total_debt=0, net_debt=0, current_ebitda=1, normal_ebitda=1, fcf_latest=10)
    metrics = dict(survival_checks=checks, earnings_equity=.2, eps=amount / 10, free_cash_flow=10, shares_outstanding=1,
                   owner_earnings_per_share=10, observed_income_years=6)
    report = generate_mosee_intelligence('X', 40, metrics)
    alone = compute_implied_annual_return(report, metrics)
    assert alone is not None
    paid = dict(metrics, dividend_yield=.09, dividends=dict(status='pays', checked=True, yield_now=.03))
    assert compute_implied_annual_return(report, paid) == pytest.approx(alone + .03)
    assert compute_implied_annual_return(report, dict(metrics, earnings_audit=audit)) is None
