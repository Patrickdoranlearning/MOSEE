"""A just-reported year that has EPS but no profit line yet."""
import numpy as np
import pandas as pd
import pytest

from MOSEE.data_retrieval.fundamental_data import fill_reported_eps_profit, income_statement_data_dic


def _income(eps, shares, net, common=None):
    rows = {'Total Revenue': [900., 1000., 1100.], 'Basic EPS': eps, 'Basic Average Shares': shares,
            'Net Income': net, 'EBIT': [150., 160., np.nan]}
    if common:
        rows['Net Income Common Stockholders'] = common
    return pd.DataFrame.from_dict(rows, orient='index', columns=pd.to_datetime(['2024-09-30', '2025-09-30', '2026-09-30']))


def test_profit_is_eps_times_shares_and_other_blanks_stay_unknown():
    before = _income([1., 1.1, 1.3], [100., 100., 100.], [100., 110., np.nan])
    after, filled = fill_reported_eps_profit(before)
    assert filled
    assert after.loc['Net Income'].tolist() == [100, 110, 130]
    assert np.isnan(before.loc['Net Income'].iloc[-1])
    income = income_statement_data_dic(after)
    assert income['net_income_latest'] == income['common_income_latest'] == 130
    assert income['ebit_latest'] is None


def test_a_new_loss_is_shown_not_hidden():
    after, filled = fill_reported_eps_profit(_income([1., 1.1, -.4], [100.] * 3, [100., 110., np.nan]))
    assert filled and after.loc['Net Income'].iloc[-1] == -40


def test_common_profit_is_the_match_when_there_are_preferred_dividends():
    after, filled = fill_reported_eps_profit(
        _income([.8, .8, .9], [100.] * 3, [100., 100., np.nan], common=[80., 80., np.nan]))
    assert filled and after.loc['Net Income Common Stockholders'].iloc[-1] == 90
    assert after.loc['Net Income'].iloc[-1] == pytest.approx(112.5)  # last year's ratio


def test_a_statement_with_only_the_common_profit_row_is_filled():
    before = _income([1., 1.1, -.04], [100.] * 3, [100., 110., np.nan]).rename(
        index={'Net Income': 'Net Income Common Stockholders'})
    after, filled = fill_reported_eps_profit(before)
    assert filled and after.loc['Net Income Common Stockholders'].iloc[-1] == -4


@pytest.mark.parametrize('row', ['Net Income From Continuing And Discontinued Operation',
                                 'Net Income From Continuing Operation Net Minority Interest',
                                 'Diluted NI Availto Com Stockholders'])
def test_a_profit_reported_under_another_name_wins(row):
    before = _income([1., 1.1, 1.3], [100.] * 3, [100., 110., np.nan])
    before.loc[row] = [100., 110., -9.]
    assert not fill_reported_eps_profit(before)[1]


def test_a_blank_last_common_profit_is_not_replaced_by_total_profit():
    before = _income([1., 1.1, 1.3], [100.] * 3, [100., 110., np.nan], common=[90., np.nan, np.nan])
    assert not fill_reported_eps_profit(before)[1]


def test_a_small_common_loss_is_not_shown_as_a_total_profit():
    after, filled = fill_reported_eps_profit(
        _income([.02, .02, -.01], [100.] * 3, [12., 12., np.nan], common=[2., 2., np.nan]))
    assert filled and after.loc['Net Income'].iloc[-1] < 0


def test_a_blank_last_total_profit_does_not_hide_a_new_common_loss():
    after, filled = fill_reported_eps_profit(
        _income([1.2, 1.2, -.04], [100.] * 3, [120., np.nan, np.nan], common=[120., 120., np.nan]))
    assert filled
    assert after.loc[['Net Income', 'Net Income Common Stockholders']].iloc[:, -1].tolist() == [-4, -4]


def test_a_zero_discontinued_line_is_not_a_reported_profit():
    before = _income([1., 1.1, 1.3], [100.] * 3, [100., 110., np.nan])
    before.loc['Net Income Discontinuous Operations'] = 0.
    assert fill_reported_eps_profit(before)[1]


def test_missing_values_of_any_kind_do_not_crash():
    before = _income([1., 1.1, 1.3], [100.] * 3, [100., 110., np.nan]).astype(object)
    before.iloc[before.index.get_loc('Basic Average Shares'), -1] = pd.NA
    assert not fill_reported_eps_profit(before)[1]


def test_the_check_year_must_be_the_year_before():
    before = _income([1., 1.1, 1.3], [100.] * 3, [100., 110., np.nan])
    before.columns = pd.to_datetime(['2022-09-30', '2023-09-30', '2026-09-30'])
    assert not fill_reported_eps_profit(before)[1]


@pytest.mark.parametrize('eps,shares,net', [
    ([100., 110., 130.], [100.] * 3, [100., 110., np.nan]),       # EPS in cents
    ([1., 1.1, 1.3], [100., 100., np.nan], [100., 110., np.nan]),  # no share count
    ([1., np.nan, 1.3], [100.] * 3, [100., 110., np.nan]),         # nothing to check against
    ([1., 1.1, 1.3], [100.] * 3, [100., 110., 125.]),              # already reported
    ([1., 0., 1200.], [100.] * 3, [100., 0., np.nan]),             # zero proves no share basis
    ([1., 1.1, -1.3], [100., 100., -100.], [100., 110., np.nan]),  # impossible share count
    ([1., 1.1, 0.], [100.] * 3, [100., 110., np.nan]),             # zero is not a reported result
])
def test_unverifiable_or_reported_profit_is_left_alone(eps, shares, net):
    before = _income(eps, shares, net)
    after, filled = fill_reported_eps_profit(before)
    assert not filled
    pd.testing.assert_frame_equal(after, before)


def _retention(profit_2026, sheet_ends=('2023', '2024', '2025'), ebit=np.nan, profit_from_eps=True):
    """Asset-light company with a 2026 profit but no 2026 balance sheet or EBIT."""
    from MOSEE.analysis_runner import _book_retention_reason

    ends = pd.to_datetime([f'{y}-09-30' for y in sheet_ends])
    income_ends = pd.to_datetime(['2023-09-30', '2024-09-30', '2025-09-30', '2026-09-30'])
    balance = pd.DataFrame([[10.] * len(ends), [5.] * len(ends), [100.] * len(ends)],
                           index=['Net PPE', 'Inventory', 'Total Assets'], columns=ends)
    flat = lambda value: pd.Series(value, index=ends)
    return _book_retention_reason(
        balance, {'stockholders_equity': flat(50.), 'total_debt': flat(10.)},
        {'ebit': pd.Series([20., 20., 20., ebit], index=income_ends),
         'net_income': pd.Series([15., 15., 15., profit_2026], index=income_ends)},
        {'invested_capital': flat(60.)}, profit_from_eps)


def test_missing_balance_sheet_for_the_newest_year_does_not_fail_asset_light():
    assert _retention(16.) is None


@pytest.mark.parametrize('profit,reason', [
    (np.nan, '2026 missing net income'), (-5., '2026 ROE below 15%'), (5., '2026 ROE below 15%')])
def test_the_newest_profit_must_still_qualify(profit, reason):
    assert _retention(profit) == reason


def test_a_balance_sheet_two_years_behind_is_not_accepted():
    assert _retention(16., ('2022', '2023', '2024')) is not None


def test_a_known_newest_ebit_must_also_qualify():
    assert _retention(16., ebit=20.) is None
    assert _retention(16., ebit=-50.) == '2026 ROIC below 12% or undefined'


def test_a_reported_profit_without_a_balance_sheet_is_judged_as_before():
    assert _retention(16., profit_from_eps=False) == '2026 missing net PPE'


@pytest.fixture
def cheap(monkeypatch):
    """Twelve full years of a cheap, sound company that earns a BUY-side verdict."""
    from MOSEE.data_retrieval import fundamental_data as fd, market_data as market

    ends = pd.date_range('2014-12-31', periods=12, freq='YE')
    growth = np.array([1., 1.05, 1.02, 1.1, 1.08, 1.15, 1.12, 1.2, 1.18, 1.25, 1.22, 1.3])

    def frame(**rows):
        return pd.DataFrame.from_dict({k.replace('_', ' '): v * growth for k, v in rows.items()},
                                      orient='index', columns=ends)

    data = dict(
        income_sheet_statements=frame(Net_Income=12., Total_Revenue=100., EBIT=20., Gross_Profit=50.,
                                      Interest_Expense=1., Tax_Provision=5., Basic_EPS=1.2),
        balance_sheet_statements=frame(Total_Assets=100., Total_Liabilities=40., Current_Assets=50.,
                                       Current_Liabilities=20., Stockholders_Equity=60., Total_Debt=10.,
                                       Cash_And_Cash_Equivalents=15., Net_PPE=5., Inventory=2.),
        cash_flow_statements=frame(Operating_Cash_Flow=18., Net_Income=12., Depreciation=2.,
                                   Capital_Expenditure=-3.),
        reporting_currency='USD', original_reporting_currency='USD', currency_verified=True)
    data['income_sheet_statements'].loc['Basic Average Shares'] = 10.
    prices = pd.DataFrame(dict(Close=[3., 3.], Low=[3., 3.], High=[3., 3.]),
                          index=pd.to_datetime(['2025-01-01', '2025-12-31']))
    monkeypatch.setattr(market, 'get_stock_data', lambda *_: (prices, 30., 'USD'))
    monkeypatch.setattr('MOSEE.data_retrieval.rate_limiter.get_ticker_info', lambda _: {'financialCurrency': 'USD'})
    monkeypatch.setattr(market, 'get_scuttlebutt_info', lambda _: {'employee_count': 100})
    monkeypatch.setattr(fd, 'get_shares_outstanding', lambda _: 10)
    monkeypatch.setattr(fd, 'fundamental_downloads', lambda _, db_client: data)
    return data


def _analyze():
    from MOSEE.analysis_runner import run_single_analysis
    result = run_single_analysis('TEST', '2025-01-01', '2025-12-31', {}, db_client=None)
    return result['intelligence_report'], result['all_metrics']


def test_worked_out_profit_never_reaches_a_buy(cheap):
    income = cheap['income_sheet_statements']
    report, metrics = _analyze()
    assert report['verdict'] in ('BUY', 'STRONG BUY', 'ACCUMULATE')  # the control: nothing else blocks it
    assert metrics['profit_from_eps'] is False
    assert not any(metrics['return_screen'].values())

    income.loc['Net Income', income.columns[-1]] = np.nan
    report, metrics = _analyze()
    assert metrics['profit_from_eps'] is True
    assert metrics['survival_checks']['overall'] == 'pass'  # so only the new rule can block it
    assert report['verdict'] == 'WATCHLIST'
    assert 'worked out from EPS' in str(metrics['verdict_rationale'])
    assert metrics['return_screen']['research_capped'] is True


def test_a_jump_in_worked_out_profit_does_not_raise_normal_earnings_but_a_fall_lowers_them(cheap):
    income = cheap['income_sheet_statements']
    newest = income.columns[-1]
    income.loc['Net Income', newest] = np.nan
    income.loc['Basic EPS', newest] = income.loc['Basic EPS'].iloc[-2]
    level = _analyze()[1]
    income.loc['Basic EPS', newest] = 6.  # say, a disposal gain
    jump = _analyze()[1]
    assert jump['latest_common_income'] == 60
    assert jump['normal_earnings'] == pytest.approx(level['normal_earnings'])
    assert jump['one_off_gains'] == level['one_off_gains']
    income.loc['Basic EPS', newest] = -1.
    assert _analyze()[1]['normal_earnings'] <= -10


@pytest.mark.parametrize('years,common_share,new_eps', [
    (12, 1., 6.), (12, .2, 6.),          # through-cycle history; mostly preferred
    (4, 1., 6.), (4, .2, 6.), (4, 1., 1.6),  # short history, where the average itself moves
])
def test_normal_earnings_never_exceed_what_they_were_without_the_new_year(cheap, years, common_share, new_eps):
    for key in ('income_sheet_statements', 'balance_sheet_statements', 'cash_flow_statements'):
        cheap[key] = cheap[key].iloc[:, -years:].copy()
    income = cheap['income_sheet_statements']
    income.loc['Net Income'] = [5.] * (years - 2) + [15., np.nan]
    income.loc['Net Income Common Stockholders'] = income.loc['Net Income'] * common_share
    income.loc['Basic EPS'] = income.loc['Net Income Common Stockholders'] / 10
    income.loc['Basic EPS', income.columns[-1]] = new_eps
    after = _analyze()[1]
    assert after['profit_from_eps'] is True
    cheap['income_sheet_statements'] = income.iloc[:, :-1]
    assert after['normal_earnings'] <= _analyze()[1]['normal_earnings'] + 1e-9


def test_the_cap_judges_last_year_on_its_own_debt(cheap):
    """Debt cleared this year does not settle last year's unknown interest."""
    income, balance = cheap['income_sheet_statements'], cheap['balance_sheet_statements']
    newest, last = income.columns[-1], income.columns[-2]
    income.loc['Net Income', last], income.loc['Basic EPS', last] = 2., .2
    income.loc['Net Income', newest], income.loc['Basic EPS', newest] = np.nan, 6.
    income.loc['Interest Expense', [last, newest]] = np.nan
    balance.loc['Total Debt', last], balance.loc['Total Debt', newest] = 10., 0.
    metrics = _analyze()[1]
    assert metrics['profit_from_eps'] is True
    assert metrics['normal_earnings'] <= 2


@pytest.mark.parametrize('result', [dict(status='weaker', signs=[], worse=3), RuntimeError('broken')])
def test_the_weaker_than_its_past_warning_changes_nothing_else(cheap, monkeypatch, result):
    from MOSEE import analysis_runner
    report, metrics = _analyze()
    assert metrics.pop('deterioration')['status'] == 'no signs'

    def loud(_):
        if isinstance(result, Exception):
            raise result
        return result
    monkeypatch.setattr(analysis_runner, 'check_deterioration', loud)
    other_report, other = _analyze()
    assert other.pop('deterioration') == (None if isinstance(result, Exception) else result)
    assert repr(other_report) == repr(report) and repr(other) == repr(metrics)


@pytest.mark.parametrize('result', [dict(status='stopped'), RuntimeError('broken')])
def test_the_dividend_check_changes_nothing_else(cheap, monkeypatch, result):
    from MOSEE import analysis_runner
    report, metrics = _analyze()
    assert metrics.pop('dividends')['status'] in ('not known', 'never', 'no record')

    def loud(*_):
        if isinstance(result, Exception):
            raise result
        return result
    monkeypatch.setattr(analysis_runner, 'check_dividends', loud)
    other_report, other = _analyze()
    assert metrics['return_dividend_yield'] == other['return_dividend_yield'] == 0  # no yield in either
    assert other.pop('dividends') == (None if isinstance(result, Exception) else result)
    assert repr(other_report) == repr(report) and repr(other) == repr(metrics)
