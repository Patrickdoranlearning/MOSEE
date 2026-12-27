"""Missing current financial inputs cannot create a cheap valuation."""
import numpy as np
import pandas as pd
import pytest

from MOSEE.analysis_runner import run_single_analysis
from MOSEE.data_retrieval import fundamental_data as fd, market_data as market
from MOSEE.fundamental_analysis.valuation import book_value
from MOSEE.scoring.quality_capitulation import survival_checks
from MOSEE.mosee_intelligence import _determine_verdict, InvestmentVerdict


real_stock_data = market.get_stock_data  # the `inputs` fixture replaces it


def frame(**rows):
    return pd.DataFrame.from_dict(
        {name.replace('_', ' '): [value] * 4 for name, value in rows.items()},
        orient='index', columns=pd.date_range('2021-12-31', periods=4, freq='YE'))


def test_book_requires_real_liabilities():
    bs = frame(Total_Assets=100, Total_Liabilities_And_Stockholders_Equity=100)
    assert book_value(fd.balance_sheet_data_dic(bs)) is None
    bs.loc['Total Liabilities'] = 70
    assert book_value(fd.balance_sheet_data_dic(bs)) == 30
    bs.iloc[-1, -1] = np.nan
    value, detail = book_value(fd.balance_sheet_data_dic(bs), detailed=True)
    assert value is None and detail['latest']['book_value'] is None
    assert detail['historical'][-2]['book_value'] == 30


def test_capex_must_be_reported_even_if_zero():
    cf = frame(Operating_Cash_Flow=20, Net_Income=12, Depreciation=2)
    assert fd.cash_flow_data_dic(cf)['fcf_latest'] is None
    assert fd.get_owners_earnings(None, cf)['owners_earnings_latest'] is None
    cf.loc['Capital Expenditure'] = 0
    assert fd.cash_flow_data_dic(cf)['fcf_latest'] == 20
    assert fd.get_owners_earnings(None, cf)['owners_earnings_latest'] == 14


def test_long_term_alone_is_not_total_debt():
    assert fd.balance_sheet_data_dic(frame(Long_Term_Debt=40))['total_debt'] is None


@pytest.fixture
def inputs(monkeypatch):
    data = dict(
        income_sheet_statements=frame(Net_Income=12., Total_Revenue=100., EBIT=20.,
                                      Gross_Profit=50., Interest_Expense=1.),
        balance_sheet_statements=frame(Total_Assets=100., Total_Liabilities=70.,
                                       Current_Assets=50., Current_Liabilities=20.,
                                       Stockholders_Equity=30., Long_Term_Debt=40.,
                                       Current_Debt=10., Cash_And_Cash_Equivalents=15.,
                                       Short_Term_Investments=5.),
        cash_flow_statements=frame(Operating_Cash_Flow=20., Net_Income=12.,
                                   Depreciation=2., Capital_Expenditure=-4.))
    prices = pd.DataFrame(dict(Close=[1., 1.], Low=[1., 1.], High=[1., 1.]),
                          index=pd.to_datetime(['2024-01-01', '2024-12-31']))
    monkeypatch.setattr(market, 'get_stock_data', lambda *_: (prices, 10, 'USD'))
    monkeypatch.setattr('MOSEE.data_retrieval.rate_limiter.get_ticker_info',
                        lambda _: {'financialCurrency': 'USD'})
    monkeypatch.setattr(market, 'get_scuttlebutt_info', lambda _: {'employee_count': 100})
    monkeypatch.setattr(fd, 'get_shares_outstanding', lambda _: 10)
    monkeypatch.setattr(fd, 'fundamental_downloads', lambda _, db_client: data)
    return data


def analyze():
    return run_single_analysis('TEST', '2024-01-01', '2024-12-31', {}, db_client=None)


def test_a_blank_newest_price_rates_like_the_day_before(inputs, monkeypatch):
    # Through the real download code: the price and the market value must come from one close.
    def rate(closes):
        prices = pd.DataFrame({c: closes for c in ('Open', 'High', 'Low', 'Close')}, dtype=float,
                              index=pd.date_range('2024-12-20', periods=len(closes)))
        monkeypatch.setattr(market, 'get_stock_data', real_stock_data)
        monkeypatch.setattr(market, 'rl_download_stock_data', lambda *a, **k: prices)
        monkeypatch.setattr(market, 'rl_get_fast_info', lambda _: {'shares': 10, 'currency': 'USD', 'market_cap': 99.})
        return analyze()
    blank, before = rate([1., 2., None]), rate([1., 2.])
    metrics = blank['all_metrics']
    assert metrics['current_price'] == 2 and metrics['market_cap'] == 20
    assert metrics['earnings_equity'] == before['all_metrics']['earnings_equity'] == 12 / 20
    assert blank['intelligence_report']['verdict_rationale'] == before['intelligence_report']['verdict_rationale']


def test_prepaid_money_reaches_the_checks_and_net_cash(inputs):
    sheet = inputs['balance_sheet_statements']
    sheet.loc['Long Term Debt'], sheet.loc['Current Debt'] = 0., 5.
    before = analyze()['all_metrics']
    assert before['net_cash_per_share'] == 1.5 and 'customers_money' not in before['survival_checks']
    sheet.loc['Payables'] = 3.
    ceiling = analyze()['all_metrics']  # 20 less 3 less 5
    assert ceiling['survival_checks']['customers_money'] == dict(amount=12, basis='ceiling', doubtful=[])
    assert ceiling['net_cash_per_share'] == 1.5
    sheet.loc['Current Deferred Revenue'] = 8.
    reported = analyze()['all_metrics']
    assert reported['survival_checks']['customers_money'] == dict(amount=8, basis='reported', doubtful=[])
    assert reported['net_cash_per_share'] == pytest.approx(.7)
    assert reported['survival_checks']['net_debt'] == before['survival_checks']['net_debt'] == -15
    saved = [m['financial_statements']['balance_sheet']['customers_money'] for m in (before, ceiling, reported)]
    assert [[row['value'] for row in rows] for rows in saved] == [[], [12] * 4, [8] * 4]


def test_customers_money_is_saved_only_for_years_with_cash(inputs):
    sheet = inputs['balance_sheet_statements']
    sheet.loc['Current Deferred Revenue'] = 8.
    cash = [row for row in sheet.index if 'Cash' in row]
    assert cash
    sheet.loc[cash, sheet.columns[0]] = float('nan')
    saved = analyze()['all_metrics']['financial_statements']['balance_sheet']
    years = [row['year'] for row in saved['customers_money']]
    assert years == [row['year'] for row in saved['cash_and_investments']] and len(years) == 3


def test_a_banks_deferred_lines_are_not_saved_as_customers_money(inputs, monkeypatch):
    from MOSEE import analysis_runner
    inputs['balance_sheet_statements'].loc['Current Deferred Revenue'] = 8.
    monkeypatch.setattr(analysis_runner, '_is_unmodeled_financial', lambda *_: True)
    assert analyze()['all_metrics']['financial_statements']['balance_sheet']['customers_money'] == []


def test_same_year_debt_components_and_investments(inputs):
    metrics = analyze()['all_metrics']
    assert metrics['quality_capitulation']['normalisation']['net_debt'] == 30
    assert metrics['net_cash_per_share'] == -3
    assert metrics['normal_earnings_yield'] == 12 / 10
    assert metrics['earnings_yield'] == metrics['magic_formula_earnings_yield'] == 20 / (10 + 30)
    inputs['balance_sheet_statements'].loc['Total Debt'] = 250.
    leveraged = analyze()['all_metrics']
    assert leveraged['earnings_yield'] == 20 / (10 + 250 - 20) < metrics['earnings_yield']
    assert leveraged['normal_earnings_yield'] == metrics['normal_earnings_yield']


@pytest.mark.parametrize('statement,row,label', [
    ('balance_sheet', 'Total Liabilities', 'total_liabilities'),
    ('balance_sheet', 'Total Debt', 'total_debt'),
    ('balance_sheet', 'Current Assets', 'current_assets'),
    ('balance_sheet', 'Stockholders Equity', 'stockholders_equity'),
    ('income_sheet', 'Total Revenue', 'revenue'),
    ('income_sheet', 'Net Income', 'net_income'),
    ('income_sheet', 'EBIT', 'ebit'),
    ('cash_flow', 'Capital Expenditure', 'capex'),
    ('cash_flow', 'Operating Cash Flow', 'operating_cash_flow'),
    ('cash_flow', 'Depreciation', 'depreciation'),
    ('cash_flow', 'Net Income', 'cash_flow_net_income'),
])
def test_blank_latest_is_unknown_and_penalized(inputs, statement, row, label):
    df = inputs[statement + '_statements']
    if row == 'Total Debt':
        df.loc[row] = 50.
    df.loc[row, df.columns[-1]] = np.nan
    result = analyze()
    metrics = result['all_metrics']
    assert metrics['missing_critical_rows'] == [label]
    assert result['confidence']['details']['data_quality']['missing_critical_row_penalty'] == 8
    if label == 'total_liabilities':
        assert result['Book Value'] is None and result['Book MoS'] is None
    if label == 'capex':
        assert metrics['free_cash_flow'] is None and metrics['owner_earnings_yield'] is None
    if label == 'total_debt':
        assert metrics['debt_to_equity'] is None and metrics['earnings_yield'] is None
        assert metrics['magic_formula_earnings_yield'] is None
        assert metrics['quality_capitulation']['normalisation']['debt_unknown']
    if label in {'total_liabilities', 'capex', 'total_debt', 'operating_cash_flow',
                 'cash_flow_net_income', 'depreciation', 'net_income'}:
        gates = metrics['verdict_rationale']['gates']
        assert any(g['gate'] == 'Missing valuation inputs' and not g['passed'] for g in gates)
        assert result['intelligence_report']['verdict'] == 'WATCHLIST'
        methods = {v['method'] for v in metrics['valuation_range_details']['individual_valuations']}
        assert metrics['dropped_methods'] and not methods.intersection(metrics['dropped_methods'])


@pytest.mark.parametrize('ratio,expected', [(0.4, InvestmentVerdict.WATCHLIST),
                                            (3, InvestmentVerdict.SELL)])
def test_missing_method_caps_only_buy_side(ratio, expected):
    verdict, rationale = _determine_verdict(
        ratio <= 0.5, 60, ratio, 'HIGH', value_ratio=ratio, mosee_score=.2, years_to_payback=5,
        earnings_equity=.2, num_valuation_methods=2, dropped_methods={'DCF': ['capex']},
        survival=survival_checks(total_debt=0, net_debt=0, current_ebitda=1, normal_ebitda=1, fcf_latest=1))
    assert verdict == expected
    assert 'capex' in next(g['detail'] for g in rationale['gates']
                           if g['gate'] == 'Missing valuation inputs')


def test_blank_debt_in_dated_history_never_reuses_previous_year():
    from MOSEE.fundamental_analysis.normalized_earnings import calculate_normalized_earnings
    debt = [{'year': 2024, 'value': 9}, {'year': 2025, 'value': None}]
    norm = calculate_normalized_earnings({'balance_sheet': {'total_debt': debt}})
    assert norm.debt_unknown and norm.net_debt is None


def test_no_methods_is_insufficient_and_each_loss_is_disclosed(inputs):
    inputs['balance_sheet_statements'].drop(index='Total Liabilities', inplace=True)
    inputs['cash_flow_statements'].drop(index='Capital Expenditure', inplace=True)
    inputs['income_sheet_statements'].loc['Net Income'] = np.nan
    result = analyze()
    intel = result['intelligence_report']
    assert intel['verdict'] == 'INSUFFICIENT DATA'
    assert intel['valuation']['individual_valuations'] == []
    assert result['all_metrics']['pad_projections'] == []
    assert 'Quality-Adjusted P/E' in result['all_metrics']['dropped_methods']


def test_split_and_common_income_use_current_shares_throughout(inputs, monkeypatch):
    from MOSEE.fundamental_analysis import indicators
    # Filing EPS of $12 on ten old shares. A 10-for-1 split leaves 100 shares.
    income = inputs['income_sheet_statements']
    income.loc['Basic EPS'] = 12.
    income.loc['Net Income'] = [100., 110., 130., 150.]
    income.loc['Net Income Common Stockholders'] = [80., 90., 100., 120.]
    monkeypatch.setattr(fd, 'get_shares_outstanding', lambda _: 100)
    graham = indicators.calculate_graham_defensive_criteria
    seen = {}

    def record(**kwargs):
        seen.update(kwargs)
        return graham(**kwargs)

    monkeypatch.setattr(indicators, 'calculate_graham_defensive_criteria', record)
    metrics = analyze()['all_metrics']
    assert metrics['latest_eps'] == 1.2
    assert metrics['eps'] == seen['eps_current'] == .98
    assert metrics['roe'] == 98 / 30
    assert metrics['normal_earnings_yield'] == metrics['earnings_equity'] == 98 / 10
    assert metrics['owner_earnings_per_share'] == (98 + 2 - 4) / 100
    assert metrics['valuation_basis']['pad']['inputs']['net_income_average'] == 98
    assert seen['net_income_history'].tolist() == [.8, .9, 1., 1.2]
    income.iloc[-1, -1] = np.nan
    assert analyze()['all_metrics']['eps'] is None
    income.drop(index='Net Income Common Stockholders', inplace=True)
    metrics = analyze()['all_metrics']
    assert metrics['latest_eps'] == 1.5
    assert metrics['eps'] == 1.225
    income.loc['Net Income'] = [-150., -140., -130., 20.]
    assert analyze()['all_metrics']['eps'] == -1


def test_recovery_caps_scored_roe_and_valuation_confidence(inputs):
    inputs['income_sheet_statements'] = pd.DataFrame({
        'Net Income': [75.] * 5 + [20.], 'EBIT': 100., 'Total Revenue': 1000.,
        'Interest Expense': 30., 'Tax Provision': 17.5, 'Gross Profit': 300.,
    }, index=pd.date_range('2019-12-31', periods=6, freq='YE')).T
    inputs['balance_sheet_statements'].loc['Stockholders Equity'] = 500.
    result = analyze()
    metrics = result['all_metrics']
    assert metrics['normal_earnings'] == 52.5
    assert metrics['normal_roe'] == 52.5 / 500
    assert metrics['roe'] == metrics['latest_roe'] == 20 / 500
    assert result['intelligence_report']['valuation']['confidence'] == 'LOW'


def test_latest_loss_and_negative_cash_flow_remain_insufficient(inputs):
    inputs['income_sheet_statements'] = pd.DataFrame({
        'Net Income': [50.] * 11 + [-10.], 'EBIT': 100., 'Total Revenue': 1000.,
        'Interest Expense': 10., 'Gross Profit': 300.,
    }, index=pd.date_range('2013-12-31', periods=12, freq='YE')).T
    inputs['cash_flow_statements'].loc['Operating Cash Flow'] = -5.
    result = analyze()
    metrics = result['all_metrics']
    assert metrics['earnings_audit']['through_cycle_common'] == 50.
    assert metrics['normal_earnings'] == -10.
    assert result['intelligence_report']['verdict'] == 'INSUFFICIENT DATA'


def test_missing_method_loses_agreement_credit_and_caps_valuation(inputs):
    from MOSEE.valuation_range import build_composite_valuation, ValueConfidence
    baseline = analyze()
    inputs['balance_sheet_statements'].drop(index='Total Liabilities', inplace=True)
    row = analyze()
    confidence = row['confidence']
    assert confidence['metric_consistency_score'] == 0
    assert confidence['score'] <= confidence['data_quality_score'] * .5
    assert confidence['score'] < baseline['confidence']['score']
    assert row['intelligence_report']['verdict'] == 'WATCHLIST'
    args = dict(eps=1, book_value_per_share=10, roe=.1, free_cash_flow=100,
                shares_outstanding=100, owner_earnings_per_share=1, earnings_growth=0)
    assert build_composite_valuation('TEST', args, 100).composite_confidence == ValueConfidence.HIGH
    args['dropped_methods'] = {'Magic Formula earnings yield': ['total_debt']}
    assert build_composite_valuation('TEST', args, 100).composite_confidence == ValueConfidence.MEDIUM


@pytest.mark.parametrize('industry', ['Banks - Regional', 'Insurance - Life', 'REIT - Retail',
                                      'Real Estate - Diversified', 'Real Estate Services', 'Credit Services'])
def test_unmodelled_row_survives_without_prices_or_valuation_legs(inputs, industry):
    from MOSEE.profile import IntelligenceData
    row = run_single_analysis('TEST', '2024-01-01', '2024-12-31', {'industry': industry})
    intel = row['intelligence_report']
    metrics = row['all_metrics']
    assert intel['verdict'] == 'WATCHLIST'
    assert 'sector not modelled' in intel['recommendation'].lower()
    assert intel['valuation'] is None and row['implied_annual_return'] is None
    assert intel['margin_of_safety'] == dict(ratio=None, has_mos=False, buy_below=None)
    assert metrics['valuation_range_details'] is metrics['valuation_basis'] is None
    assert not metrics['pad_projections'] and not metrics['dcf_projections']
    assert not intel['action_items'] and not intel['perspectives']
    for method in ('Market', 'PAD', 'DCF', 'Book', 'Pad Dividend'):
        assert row[method + ' MoS'] is row[method + ' MOSEE'] is None
    for method in ('PAD', 'DCF', 'Book', 'PAD Dividend'):
        assert row[method + ' Value'] is None
    qc = metrics['quality_capitulation']
    assert not qc['legs'] and qc['qc_mechanical'] is None
    assert qc['capitulation']['band_unavailable_reason'] == 'sector not modelled'
    profile = IntelligenceData.from_dict(intel).to_dict()
    assert profile['valuation_range']['base'] is profile['margin_of_safety'] is profile['buy_below_price'] is None


def test_unmodelled_insufficient_data_and_software_control(inputs):
    from MOSEE.mosee_intelligence import generate_mosee_intelligence
    report = generate_mosee_intelligence('X', 1, {'industry': 'REIT - Retail'})
    assert report.verdict == InvestmentVerdict.INSUFFICIENT_DATA
    assert 'Not valued' in report.summary()
    software = run_single_analysis('TEST', '2024-01-01', '2024-12-31', {'industry': 'Software - Application'})
    assert software['intelligence_report']['valuation'] == analyze()['intelligence_report']['valuation']
    assert software['intelligence_report']['margin_of_safety']['ratio'] is not None


def test_gain_removed_once_before_common_earnings_and_growth(inputs):
    columns = pd.date_range('2019-12-31', periods=6, freq='YE')
    income = pd.DataFrame({
        'Net Income': [75.] * 5 + [175.], 'EBIT': 100., 'Total Revenue': 1000.,
        'Gross Profit': 300., 'Interest Expense': 1., 'Pretax Income': 200., 'Tax Provision': 20.,
        'Total Unusual Items': [0.] * 5 + [125.],
        'Total Unusual Items Excluding Goodwill': [0.] * 5 + [125.],
        'Gain On Sale Of Business': [0.] * 5 + [125.],
        'Tax Effect Of Unusual Items': [0.] * 5 + [25.],
    }, index=columns).T
    inputs['income_sheet_statements'] = income
    inputs['balance_sheet_statements'].loc['Stockholders Equity'] = 500.
    metrics = analyze()['all_metrics']
    assert metrics['one_off_gains'] == {'2024': 100.}
    assert metrics['normal_earnings'] == 75
    assert metrics['normal_earnings_method'] == 'through cycle'
    assert metrics['eps'] == 7.5 and metrics['roe'] == .15
    assert metrics['latest_eps'] == 17.5 and metrics['latest_roe'] == .35
    assert metrics['earnings_growth'] == pytest.approx(0)
    assert metrics['historical_earnings'][-1]['net_income'] == 175.
    assert metrics['owner_earnings_per_share'] == (75 + 2 - 4) / 10
    assert metrics['valuation_basis']['pad']['inputs']['net_income_average'] == 75
    income.loc['Net Income Common Stockholders'] = income.loc['Net Income'] * .8
    assert analyze()['all_metrics']['eps'] == 6.


def test_component_tax_uses_same_year_bounded_rate_and_never_adds_charges():
    income = frame(Net_Income=200., Pretax_Income=100., Gain_On_Sale_Of_Ppe=100.)
    income.loc['Tax Provision'] = [20., 150., -10., 20.]
    income.loc['Gain On Sale Of Ppe', income.columns[-1]] = -100.
    assert fd._one_off_gains(income).tolist() == [80., 60., 100., 0.]
    income.drop(index='Tax Provision', inplace=True)
    income.loc['Tax Rate For Calcs'] = .25
    income = market.convert_dataframe_to_usd(income, 'EUR', 2.)
    assert fd._one_off_gains(income).tolist() == [150., 150., 150., 0.]
    income.loc['Total Unusual Items'] = -100.
    income.loc['Tax Effect Of Unusual Items'] = -25.
    assert fd._one_off_gains(income).iloc[-1] == 0.


def test_gain_tax_relief_is_bounded_for_both_sources():
    income = frame(Total_Unusual_Items=100., Pretax_Income=10., Tax_Provision=12.)
    income.loc['Tax Effect Of Unusual Items'] = [np.nan, 130., 25., -10.]
    assert fd._one_off_gains(income).tolist() == [60., 60., 75., 100.]


def test_normal_roe_matches_equity_to_observed_income_years(inputs):
    inputs['balance_sheet_statements'].loc['Stockholders Equity'] = [10., 20., 30., 40.]
    metrics = analyze()['all_metrics']
    assert metrics['mean_equity'] == 25
    assert metrics['normal_roe'] == 12 / 25
    assert metrics['roe'] == 12 / 40
    assert metrics['return_screen'] == dict(short_history=True, research_capped=False, survival_capped=True)
    inputs['income_sheet_statements'].loc['Net Income'] = [np.nan, 12., 12., 12.]
    assert analyze()['all_metrics']['normal_roe'] == 12 / 30


@pytest.mark.parametrize('equity,expected', [
    ([10., 20., 30., 40.], 8 / 40),
    ([40., 30., 20., 10.], 8 / 25),
])
def test_score_and_book_use_lower_roe_after_gains(inputs, equity, expected):
    inputs['balance_sheet_statements'].loc['Stockholders Equity'] = equity
    inputs['income_sheet_statements'].loc['Net Income Discontinuous Operations'] = [0., 0., 0., 4.]
    metrics = analyze()['all_metrics']
    assert 'guard' not in metrics['earnings_audit']
    assert metrics['latest_roe'] == 12 / equity[-1]
    assert metrics['normal_roe'] == 8 / 25
    assert metrics['roe'] == expected
    book = next(v for v in metrics['valuation_range_details']['individual_valuations']
                if v['method'] == 'Quality-Adjusted Book Value')
    assert book['assumptions']['roe'] == expected


def test_discontinued_profit_is_separate_and_already_after_tax():
    income = frame(Tax_Rate_For_Calcs=.25)
    income.loc['Net Income Discontinuous Operations'] = [40., -40., 40., 40.]
    income.loc['Total Unusual Items'] = [np.nan, np.nan, 100., np.nan]
    income.loc['Gain On Sale Of Business'] = [np.nan, np.nan, 100., np.nan]
    income.loc['Extraordinary Item Net Of Tax'] = [np.nan, np.nan, np.nan, 10.]
    assert fd._one_off_gains(income).tolist() == [40., 0., 40. + 75., 40. + 10.]


def test_discontinued_edgar_matches_yahoo_and_prefers_parent_per_year(monkeypatch):
    from MOSEE.data_retrieval import sec_edgar as sec

    def facts(*values):
        return {'units': {'USD': [
            dict(form='10-K', start=f'{year}-01-01', end=f'{year}-12-31', val=value)
            for year, value in enumerate(values, 2021)]}}

    concept = 'IncomeLossFromDiscontinuedOperationsNetOfTax'
    gaap = {'NetIncomeLoss': facts(100, 100, 100, 100), concept: facts(60, 30, -10, 0),
            concept + 'AttributableToReportingEntity': facts(40)}
    monkeypatch.setattr(sec, 'get_company_facts', lambda _: {'facts': {'us-gaap': gaap}})
    edgar = sec.get_extended_financials('X')['financials']
    yahoo = frame(Net_Income=100.)
    yahoo.loc['Net Income Discontinuous Operations'] = [40., 30., -10., 0.]
    assert fd._one_off_gains(edgar).tolist() == fd._one_off_gains(yahoo).tolist() == [40., 30., 0., 0.]


def test_litigation_needs_same_year_sign_confirmation():
    statement = frame(Gain_On_Litigation_Settlement=100., Tax_Rate_For_Calcs=.25)
    statement.loc['Total Unusual Items'] = [np.nan, -20., 0., 100.]
    skips = {}
    assert fd._one_off_gains(statement, skips).tolist() == [0, 0, 0, 75]
    assert skips == {'2021': 'missing unusual-items total',
                     '2022': 'unusual-items total disagrees in sign',
                     '2023': 'unusual-items total disagrees in sign'}
    statement.loc['Gain On Sale Of Assets'] = 40.
    assert fd._one_off_gains(statement).tolist() == [30, 30, 30, 75]


def test_runner_inferred_cover_does_not_change_capitulation_or_scores(inputs, monkeypatch):
    inc = inputs['income_sheet_statements']
    inc.drop(index='Interest Expense', inplace=True)
    inc.loc['Operating Income'] = 16.
    inc.loc['Total Unusual Items'] = 1.
    inc.loc['Tax Effect Of Unusual Items'] = .25
    bs = inputs['balance_sheet_statements']
    bs.loc['Total Debt'] = [500., 500., 60., 50.]
    metrics = analyze()['all_metrics']
    survival = metrics['survival_checks']
    assert survival['interest_cover_basis'] == 'inferred'
    assert survival['interest_cover_ebit'] == 15
    assert survival['interest_cover_debt'] == 60
    assert survival['interest_coverage'] is metrics['interest_coverage'] is None
    assert 'pass (estimated)' in str(metrics['verdict_rationale']['gates'])

    # Trading currency alone does not establish the statement currency: no analysis.
    monkeypatch.setattr('MOSEE.data_retrieval.rate_limiter.get_ticker_info', lambda _: {'currency': 'USD'})
    assert analyze() is None

    # Same USD conversion, but an ineligible original currency changes interest cover only.
    inputs.update(reporting_currency='USD', original_reporting_currency='BRL', currency_verified=True)
    unknown = analyze()['all_metrics']
    assert unknown['survival_checks']['checks']['interest cover'] == 'unknown'
    for field in ('quality_capitulation', 'business_quality_breakdown', 'composite_score', 'earnings_audit'):
        assert unknown[field] == metrics[field]


def test_runner_does_not_backfill_prior_debt_or_substitute_operating_income(inputs):
    inc = inputs['income_sheet_statements']
    inc.loc['Interest Expense'] = 0.
    bs = inputs['balance_sheet_statements']
    bs.loc['Total Debt'] = [500., 500., np.nan, 50.]
    assert analyze()['all_metrics']['survival_checks']['checks']['interest cover'] == 'unknown'
    inc.loc['Interest Expense'] = np.nan
    survival = analyze()['all_metrics']['survival_checks']
    assert survival['interest_cover_prior_debt_missing'] and survival['interest_cover_debt'] == 50
    inc.loc['Operating Income'] = 20.
    inc.drop(index='EBIT', inplace=True)
    assert analyze()['all_metrics']['survival_checks']['checks']['interest cover'] == 'unknown'
