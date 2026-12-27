import pandas as pd
import pytest

from MOSEE.analysis_runner import _observed_income_years
from MOSEE.scoring.quality_capitulation import survival_checks
from MOSEE.mosee_intelligence import generate_mosee_intelligence


@pytest.mark.usefixtures('good_company')
@pytest.mark.parametrize('values,years', [
    ([10.] * 5, 5), ([10.] * 6, 6), ([10.] * 5 + [float('nan')], 5),
])
def test_short_history_counts_observed_income(values, years):
    series = pd.Series(values, index=pd.date_range('2018-12-31', periods=len(values), freq='YE'))
    observed = _observed_income_years(series)
    assert observed == years
    checks = survival_checks(total_debt=0, net_debt=0, current_ebitda=1, normal_ebitda=1, fcf_latest=10)
    metrics = dict(survival_checks=checks, earnings_equity=.2, eps=10, free_cash_flow=10, shares_outstanding=1,
                   owner_earnings_per_share=10, observed_income_years=observed)
    report = generate_mosee_intelligence('X', 1, metrics)
    assert report.margin_of_safety > 0 and report.valuation.composite_conservative > 0
    if years < 6:
        assert report.verdict.value == 'WATCHLIST'
        assert 'short history: research only' in report.recommendation
        assert 'buy' not in str(report.action_items).lower()
    else:
        assert report.verdict.value in ('BUY', 'STRONG BUY', 'ACCUMULATE')
    assert generate_mosee_intelligence('X', 10000, metrics).verdict.value in ('REDUCE', 'SELL')


def test_short_history_uses_fiscal_dates_even_with_gaps():
    dates = pd.to_datetime(['2014', '2015', '2016', '2017', '2020', '2022', '2024', '2026'])
    history = pd.Series(10., index=dates)
    assert _observed_income_years(history) == 5
    history.loc[pd.Timestamp('2018')] = 10.
    assert _observed_income_years(history) == 6


def test_refusal_audit_preserves_text_and_code():
    from MOSEE.analysis_runner import _earnings_basis

    dates = pd.date_range('2019-12-31', periods=6, freq='YE')
    income = dict(net_income_latest=75, common_income_latest=75,
                  net_income=pd.Series(75, index=dates), ebit=pd.Series(100, index=dates),
                  gross_profit=pd.Series([200] * 5 + [400], index=dates))
    audit = {}
    assert _earnings_basis(income, audit=audit) == (75, 'normalisation refused', 5)
    assert audit['refusal_code'] == 'dispersion'
    assert 'estimators disagree' in audit['refusal']
