"""Steady growth uses the real dispersion refusal and the existing five-year valuation."""
import math
import random

import numpy as np
import pandas as pd
import pytest

from MOSEE.analysis_runner import _earnings_basis, run_single_analysis
from MOSEE.data_retrieval import fundamental_data as fd, market_data, sec_edgar
from MOSEE.fundamental_analysis.steady_growth import _growth_failure, steady_growth_failure
from MOSEE.mosee_intelligence import generate_mosee_intelligence, compute_implied_annual_return


DATES = pd.date_range('2016-12-31', periods=10, freq='YE')
YEARS = range(2016, 2026)
SHARES = 'Ordinary Shares Number'
ASSETS = 'Goodwill And Other Intangible Assets'


def example():
    scale = 1.24 ** np.arange(10)
    window = {key: pd.Series(amount * scale, index=DATES) for key, amount in
              [('revenue', 1000), ('ebit', 200), ('gross_profit', 550), ('net_income', 150),
               ('ebitda', 220), ('one_off_gains', 0)]}
    balance = pd.DataFrame({SHARES: 100., ASSETS: 20.}, index=DATES).T
    splits = pd.Series(0., index=DATES)
    return window, balance, splits


def basis(window, balance, splits, currency='USD'):
    net = window['net_income'].iloc[-1]
    audit = {}
    amount, method, count = _earnings_basis(
        dict(window, net_income_latest=net, common_income_latest=net), audit=audit,
        original_reporting_currency=currency, balance=balance, splits=splits)
    return amount, method, count, audit


def failure(window, balance, splits):
    return steady_growth_failure(window, YEARS, 'USD', balance, splits, None, {})


@pytest.mark.parametrize('currency,allowed', [('USD', True), ('GBp', True), ('BRL', False), (None, False)])
def test_dispersion_only_and_original_currency(currency, allowed):
    window, balance, splits = example()
    amount, method, count, audit = basis(window, balance, splits, currency)
    assert audit['refusal_code'] == 'dispersion'
    assert method == ('steady growth' if allowed else 'normalisation refused')
    assert count == 5 and amount == window['net_income'].tail(5).mean()
    if allowed:
        assert audit['normal_ebitda'] == pytest.approx(window['ebitda'].tail(5).mean())
    else:
        assert 'currency' in audit['steady_growth_block']
    window['ebit'] *= .01
    _, method, _, audit = basis(window, balance, splits)
    assert method == 'normalisation refused' and audit['refusal_code'] == 'near_zero_ebit'


@pytest.mark.parametrize('key', ['revenue', 'ebit', 'net_income'])
@pytest.mark.parametrize('gap,passes', [(1, True), (2, False), (9, False)])
def test_longest_consecutive_run(key, gap, passes):
    window, balance, splits = example()
    # Keep the independent acquisition test inside the known income span.
    balance = balance.iloc[:, -8:]
    window[key].iloc[gap] = np.nan
    assert (failure(window, balance, splits) is None) is passes
    window[key] = window[key].dropna()
    assert (failure(window, balance, splits) is None) is passes


@pytest.mark.parametrize('key', ['revenue', 'ebit', 'net_income'])
@pytest.mark.parametrize('bad', [0., -1., float('inf')])
def test_positive_finite_history(key, bad):
    window, balance, splits = example()
    window[key].iloc[5] = bad
    assert failure(window, balance, splits)


@pytest.mark.parametrize('key', ['revenue', 'ebit', 'net_income'])
def test_latest_may_be_flat_never_down(key):
    window, balance, splits = example()
    window[key].iloc[-1] = window[key].iloc[-2]
    assert failure(window, balance, splits) is None
    window[key].iloc[-1] -= .01
    assert 'latest' in failure(window, balance, splits)


def test_one_off_gains_removed_before_testing_income_and_valuing():
    window, balance, splits = example()
    net = window['net_income']
    gains = window['one_off_gains']
    gains.iloc[-1] = net.iloc[-1] - net.iloc[-2]
    amount, method, _, _ = basis(window, balance, splits)
    assert method == 'steady growth' and amount == (net - gains).tail(5).mean()
    gains.iloc[-1] += .01
    assert 'latest adjusted net income' in basis(window, balance, splits)[3]['steady_growth_block']


@pytest.mark.parametrize('name,limit', [('revenue', .05), ('ebit', .15)])
def test_one_decline_within_limit(name, limit):
    window, balance, splits = example()
    values = pd.Series([80., 100, 100 * (1 - limit), 120, 140, 160, 180, 200, 220, 240], index=DATES)
    window[name] = values
    other = 'revenue' if name == 'ebit' else 'ebit'
    window[other] = pd.Series([80., 100, 110, 120, 140, 160, 180, 200, 220, 240], index=DATES)
    assert failure(window, balance, splits) is None
    values.iloc[2] -= .01
    assert 'more than' in failure(window, balance, splits)
    values.iloc[2], values.iloc[5] = 99, 139
    assert 'more than once' in failure(window, balance, splits)


@pytest.mark.parametrize('middle,outside', [(2., 1.999), (4., 4.001)])
def test_thirds_of_log_growth_and_midpoint(middle, outside):
    for n in (9, 10):
        values = [1.] * 4 + [middle] * (n - 8) + [8.] * 4
        assert _growth_failure(values, 'ebit') is None
        values[4:-4] = [outside] * (n - 8)
        assert 'third' in _growth_failure(values, 'ebit')
    assert 'did not grow' in _growth_failure([1.] * 10, 'ebit')
    assert 'did not grow' in _growth_failure([1.] * 9 + [.99], 'ebit')


def test_margin_limit():
    window, balance, splits = example()
    window['ebit'].iloc[-1] = .25 * window['revenue'].iloc[-1]
    assert failure(window, balance, splits) is None
    window['ebit'].iloc[-1] += .01
    assert 'margin' in failure(window, balance, splits)


@pytest.mark.parametrize('key', [SHARES, ASSETS])
def test_held_endpoints_must_span_three_years(key):
    window, balance, splits = example()
    balance.loc[key] = np.nan
    balance.loc[key, DATES[[2, 5]]] = 100.
    assert failure(window, balance, splits) is None
    balance.loc[key, DATES[2:4]] = [np.nan, 100.]
    assert 'three years' in failure(window, balance, splits)
    assert failure(window, balance.drop(index=key), splits)


def test_no_split_guessing_and_share_cagr():
    window, balance, splits = example()
    balance.loc[SHARES, DATES[:2]] = np.nan
    balance.loc[SHARES, DATES[-1]] = 100 * 1.02 ** 7
    splits.iloc[1] = 2.
    assert failure(window, balance, splits) is None
    balance.loc[SHARES, DATES[-1]] += .001
    assert '2%' in failure(window, balance, splits)
    for events in [None, splits.iloc[3:], splits.iloc[:-1]]:
        assert 'split history' in failure(window, balance, events)
    for event in [2., .5, np.nan]:
        splits.iloc[3] = event
        assert 'split' in failure(window, balance, splits)


def test_acquisition_growth_only_counts_income_between_closes():
    window, balance, splits = example()
    window['net_income'][:] = 100
    balance.loc[ASSETS] = np.nan
    balance.loc[ASSETS, DATES[[1, 4]]] = [10., 85.]
    assert failure(window, balance, splits) is None
    balance.loc[ASSETS, DATES[4]] += .01
    assert '25%' in failure(window, balance, splits)
    balance.loc[ASSETS, DATES[4]] = 85.
    balance.loc[ASSETS, DATES[0]] = 10.
    window['net_income'].iloc[1] = np.nan
    assert 'missing adjusted net income' in failure(window, balance, splits)
    balance.attrs['unverified_intangibles'] = [2016, 2017]
    assert 'three years' in failure(example()[0], balance, splits)


def test_ebitda_lower_latest_and_missing_year():
    window, balance, splits = example()
    window['ebitda'].iloc[-1] = 50
    assert basis(window, balance, splits)[3]['normal_ebitda'] == 50
    window['ebitda'].iloc[-2] = np.nan
    _, method, _, audit = basis(window, balance, splits)
    assert method == 'normalisation refused' and 'EBITDA' in audit['steady_growth_block']
    assert audit.get('normal_ebitda') is None


@pytest.fixture
def runner(monkeypatch):
    window, balance, _ = example()
    inc = pd.DataFrame({'Net Income': window['net_income'], 'Total Revenue': window['revenue'],
                        'EBIT': window['ebit'], 'Gross Profit': window['gross_profit'],
                        'EBITDA': window['ebitda'], 'Interest Expense': 1.}).T
    for name, value in {'Total Assets': 800., 'Total Liabilities': 200., 'Current Assets': 400.,
                        'Current Liabilities': 100., 'Total Debt': 50., 'Stockholders Equity': 600.,
                        'Cash And Cash Equivalents': 30., 'Short Term Investments': 5.}.items():
        balance.loc[name] = value
    cf = pd.DataFrame({'Net Income': window['net_income'], 'Operating Cash Flow': window['ebit'],
                       'Capital Expenditure': -20., 'Depreciation': 20.}).T
    data = dict(income_sheet_statements=inc, balance_sheet_statements=balance, cash_flow_statements=cf)
    prices = pd.DataFrame({'Close': 1., 'High': 1., 'Low': 1., 'Stock Splits': 0.}, index=DATES)
    monkeypatch.setattr(market_data, 'get_stock_data', lambda *_: (prices, 100, 'USD'))
    monkeypatch.setattr(sec_edgar, 'resolve_cik', lambda _: None)
    monkeypatch.setattr(fd, 'fundamental_downloads', lambda *a, **k: data)
    monkeypatch.setattr(fd, 'get_shares_outstanding', lambda _: 100)
    monkeypatch.setattr('MOSEE.data_retrieval.rate_limiter.get_ticker_info',
                        lambda _: {'financialCurrency': 'USD'})

    def analyze():
        return run_single_analysis('TEST', '2016-01-01', '2026-01-01', {}, include_scuttlebutt=False)

    return analyze, inc, balance, prices


def test_end_to_end_buy_ceiling_and_no_implied_return(runner):
    analyze, inc, balance, prices = runner
    result = analyze()
    metrics = result['all_metrics']
    assert metrics['normal_earnings_method'] == 'steady growth'
    assert metrics['survival_checks']['overall'] == 'pass'
    assert not metrics['return_screen']['research_capped']
    assert result['intelligence_report']['verdict'] == 'BUY'
    assert result['intelligence_report']['valuation']['confidence'] == 'LOW'
    assert result['implied_annual_return'] is metrics['implied_annual_return'] is None
    ordinary = dict(metrics, normal_earnings_method='through cycle')
    assert generate_mosee_intelligence('TEST', 1., ordinary).verdict.value == 'STRONG BUY'
    # Use the base price to keep the separate 40% return ceiling out of this check.
    price = metrics['valuation_range_details']['composite_range']['base']
    report = generate_mosee_intelligence('TEST', price, ordinary)
    assert compute_implied_annual_return(report, ordinary) is not None
    assert compute_implied_annual_return(report, metrics) is None

    prices.loc[DATES[4], 'Stock Splits'] = 2.
    blocked = analyze()['all_metrics']
    assert blocked['normal_earnings_method'] == 'normalisation refused'
    assert blocked['return_screen']['research_capped'] and blocked['verdict_rationale']['research_cap']
    assert 'split' in blocked['earnings_audit']['steady_growth_block']


def test_not_both_and_normal_leverage(runner):
    analyze, inc, balance, _ = runner
    inc.drop(index='Interest Expense', inplace=True)
    result = analyze()
    metrics = result['all_metrics']
    assert metrics['survival_checks']['interest_cover_basis'] == 'inferred'
    assert metrics['survival_checks']['overall'] == 'pass'
    assert metrics['return_screen']['research_capped'] and metrics['verdict_rationale']['research_cap']
    assert result['intelligence_report']['verdict'] == 'WATCHLIST'
    assert 'estimated interest cover' in metrics['recommendation_text']
    inc.loc['Interest Expense'] = 1.
    inc.loc['EBITDA'] = 100.
    balance.loc['Total Debt'] = 385.
    assert analyze()['all_metrics']['survival_checks']['normal_leverage'] == 3.5
    balance.loc['Total Debt'] = 386.
    high = analyze()
    assert high['all_metrics']['survival_checks']['checks']['normal leverage'] == 'fail'
    assert high['intelligence_report']['verdict'] == 'WATCHLIST'


def test_goodwill_alone_cannot_backfill_the_combined_row(monkeypatch):
    facts = {'facts': {'us-gaap': {'Goodwill': {'units': {'USD': [
        {'form': '10-K', 'end': d.date().isoformat(), 'val': 10} for d in DATES]}}}}}
    monkeypatch.setattr(sec_edgar, 'get_company_facts', lambda _: facts)
    window, balance, splits = example()
    monkeypatch.setattr(fd, 'get_financial_statements', lambda _: {'balance_sheet': balance.drop(index=ASSETS)})
    monkeypatch.setattr(fd, 'fmp_get_extended_financials', lambda _: None)
    monkeypatch.setattr(fd, 'yahoo_ts_get_extended_financials', lambda _: None)
    joined = fd.fundamental_downloads('TEST')['balance_sheet_statements']
    assert 'goodwill' in failure(window, joined, splits)


def test_fixed_seed_admission_rates():
    """Run with -s. Count actual releases among all draws, including non-refusals."""
    rng = random.Random(20261222)
    trials = 200
    for scenario in ('cyclical peak', 'one-off step', 'late boom', 'growth then drop',
                     'high inflation', 'long upswing', 'steady control'):
        admitted = refused = 0
        for _ in range(trials):
            window, balance, splits = example()
            rate = rng.uniform(.16, .32)
            t = np.arange(10)
            if scenario == 'cyclical peak':
                cycle = rng.uniform(4, 8)
                scale = 1.06 ** t * np.exp(.65 * np.cos(2 * math.pi * (9 - t) / cycle))
            elif scenario == 'one-off step':
                scale = np.where(t >= rng.randint(2, 8), rng.uniform(3, 6), 1.)
            elif scenario == 'late boom':
                scale = 1.02 ** t * 1.6 ** np.maximum(0, t - rng.randint(5, 7))
            elif scenario == 'growth then drop':
                scale = (1 + rate) ** t
                scale[-1] = scale[-2] * rng.uniform(.5, .99)
            elif scenario == 'long upswing':
                scale = np.exp(rng.uniform(1.3, 2.5) * (t / 9) ** rng.uniform(.5, 2))
            else:
                scale = (1 + rate) ** t
            currency = 'TRY' if scenario == 'high inflation' else 'USD'
            for key, base in [('revenue', 1000), ('ebit', 200), ('gross_profit', 550),
                              ('net_income', 150), ('ebitda', 220)]:
                window[key] = pd.Series(base * scale, index=DATES)
            _, method, _, audit = basis(window, balance, splits, currency)
            refused += audit.get('refusal_code') == 'dispersion'
            admitted += method == 'steady growth'
        print(f'{scenario}: {admitted}/{trials} ({admitted / trials:.1%}), {refused} dispersion refusals')
        assert admitted <= refused
        if scenario in ('cyclical peak', 'one-off step', 'late boom', 'growth then drop', 'high inflation'):
            assert admitted == 0
        if scenario == 'steady control':
            assert admitted == trials


def test_operating_income_alias_cannot_stand_in_for_ebit(runner):
    analyze, inc, _, _ = runner
    inc.rename(index={'EBIT': 'Operating Income'}, inplace=True)
    metrics = analyze()['all_metrics']
    assert metrics['normal_earnings_method'] == 'normalisation refused'
    assert 'EBIT' in metrics['earnings_audit']['steady_growth_block']


def test_missing_ebitda_is_built_from_its_parts_never_an_adjusted_line(runner):
    analyze, inc, _, _ = runner
    inc.rename(index={'EBITDA': 'Normalized EBITDA'}, inplace=True)
    inc.loc['Normalized EBITDA'] = 1e6
    metrics = analyze()['all_metrics']
    assert metrics['normal_earnings_method'] == 'steady growth'
    parts = inc.loc['EBIT'].tail(5) + 20.
    assert metrics['earnings_audit']['normal_ebitda'] == pytest.approx(min(parts.iloc[-1], parts.mean()))


def test_ebitda_stays_unknown_when_a_part_is_missing():
    window, balance, splits = example()
    stated = window['ebitda'].copy()
    window['ebitda'].iloc[-2] = np.nan
    net = window['net_income'].iloc[-1]
    for gap, method in [(None, 'steady growth'), (-2, 'normalisation refused')]:
        depreciation = pd.Series(20., index=DATES)
        if gap:
            depreciation.iloc[gap] = np.nan
        audit = {}
        result = _earnings_basis(dict(window, net_income_latest=net, common_income_latest=net), audit=audit,
                                 depreciation=depreciation, original_reporting_currency='USD',
                                 balance=balance, splits=splits)
        assert result[1] == method
        if gap is None:
            filled = stated.copy()
            filled.iloc[-2] = window['ebit'].iloc[-2] + 20.
            assert audit['normal_ebitda'] == pytest.approx(filled.tail(5).mean())


def test_window_ignores_older_history_and_uses_lower_latest_income():
    window, balance, splits = example()
    window['net_income'][:] = [150.] * 8 + [50., 50.]
    for values in window.values():
        values.loc[pd.Timestamp('2015-12-31')] = -1.
        values.sort_index(inplace=True)
    balance[pd.Timestamp('2015-12-31')] = 1.
    amount, method, _, audit = basis(window, balance, splits)
    assert method == 'steady growth' and amount == 50.
    assert audit['steady_growth_years'] == list(YEARS)
    assert audit['share_span'] == [2016, 2025]


def test_short_dispersion_history_and_first_block():
    window, balance, splits = example()
    for count, expected in [(7, 'normalisation refused'), (8, 'steady growth')]:
        short = {key: values.tail(count) for key, values in window.items()}
        _, method, _, audit = basis(short, balance.iloc[:, -count:], splits)
        assert method == expected and audit['refusal_code'] == 'dispersion'
    assert 'currency' in basis(short, None, None, None)[3]['steady_growth_block']


def test_partial_history_cannot_establish_steady_growth():
    window, balance, splits = example()
    del window['one_off_gains']
    assert 'one-off' in basis(window, balance, splits)[3]['steady_growth_block']
