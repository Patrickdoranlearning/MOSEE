"""Phase 4 pricing, coverage and null-value contracts."""
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest

from MOSEE.analysis_runner import _book_retention_reason
from MOSEE.data_retrieval import fundamental_data as fd
from MOSEE.db_client import MOSEEDatabaseClient
from MOSEE.mosee_intelligence import (
    InvestmentVerdict, _determine_verdict, compute_implied_annual_return, generate_mosee_intelligence,
)
from MOSEE.profile import build_profile
from MOSEE.valuation_range import (
    CompositeValuationRange, ValuationRange, ValueConfidence, available_methods, build_composite_valuation,
)

H, M, L = ValueConfidence.HIGH, ValueConfidence.MEDIUM, ValueConfidence.LOW


@pytest.mark.parametrize('values, ratings, expected, ignored', [
    ([100, 60, 20], [M, M, M], 20, []),
    ([100, 60, 20], [H, M, L], 60, ['third']),
    ([100, 100, 10], [M, M, L], 82, ['third']),
    ([100, 60, 20], [H, L, L], 20, []),
    ([30], [M], 30, []),
])
def test_cautious_minimum_and_quality_cap(values, ratings, expected, ignored):
    methods = [ValuationRange(v, 100, 150, name, rating)
               for v, rating, name in zip(values, ratings, ['first', 'second', 'third'])]
    result = CompositeValuationRange('X', methods, 80)
    assert result.composite_conservative == expected
    assert result.composite_base == 100
    assert result.composite_optimistic == pytest.approx(115)
    assert result.ignored_methods == ignored


def statements():
    return pd.DataFrame({
        'Net PPE': 10., 'Inventory': 9., 'Total Assets': 100., 'Stockholders Equity': 40.,
        'Total Debt': 15., 'Current Debt': 5., 'Current Liabilities': 20.,
        'Cash And Cash Equivalents': 10., 'Net Income': 6., 'EBIT': 12.,
    }, index=pd.date_range('2023-12-31', periods=3, freq='YE')).T


def reason(frame):
    return _book_retention_reason(frame, fd.balance_sheet_data_dic(frame),
                                  fd.income_statement_data_dic(frame), fd.get_invested_capital(frame))


def build(**kwargs):
    metrics = dict(eps=10, book_value_per_share=10, free_cash_flow=5, shares_outstanding=1,
                   owner_earnings_per_share=5, earnings_growth=0, book_retention_reason=None)
    return build_composite_valuation('X', {**metrics, **kwargs}, 80)


def test_book_exclusion_needs_all_three_years_and_two_other_credible_methods():
    frame = statements()
    assert reason(frame) is None
    result = build(book_retention_reason=reason(frame))
    assert result.book_excluded
    assert all('Book' not in r.method for r in result.individual_ranges)
    assert result.composite_base == pytest.approx(sum(r.base for r in result.individual_ranges) / 3)
    assert reason(frame.iloc[:, 1:]) is not None
    assert not build(eps=None, owner_earnings_per_share=None).book_excluded
    assert not build(eps=None, free_cash_flow=-5, average_free_cash_flow=5).book_excluded
    metrics = dict(eps=5, free_cash_flow=5, shares_outstanding=1, book_value_per_share=1,
                   book_retention_reason=None)
    assert not build_composite_valuation('X', metrics, 45).book_excluded


@pytest.mark.parametrize('field,value', [
    ('Net PPE', 11), ('Inventory', 10), ('Total Assets', 95), ('Total Assets', 0),
    ('Stockholders Equity', 0), ('EBIT', 11.99), ('Net Income', 5.99),
    ('Cash And Cash Equivalents', 90),
])
def test_one_failing_year_keeps_book(field, value):
    frame = statements()
    frame.loc[field, frame.columns[0]] = value
    assert not build(book_retention_reason=reason(frame)).book_excluded


@pytest.mark.parametrize('field', statements().index)
@pytest.mark.parametrize('gap', [None, 1, 2])
def test_each_missing_row_or_cell_keeps_book(field, gap):
    frame = statements()
    if gap is None:
        frame = frame.drop(index=field)
    else:
        frame.loc[field, frame.columns[gap]] = np.nan
    assert not build(book_retention_reason=reason(frame)).book_excluded


def cash(values):
    data = fd.cash_flow_data_dic(pd.DataFrame([values, [0.] * len(values)],
                                             index=['Operating Cash Flow', 'Capital Expenditure']))
    return dict(free_cash_flow=data['fcf_latest'], average_free_cash_flow=data['fcf_avg'])


@pytest.mark.usefixtures('good_company')
def test_average_skips_gaps_does_not_count_and_caps_buy():
    for values in ([10, 10, -5], [10, np.nan, 10, -5]):
        data = cash(values)
        result = build(**data, eps=None, book_value_per_share=None)
        assert result.averaged_fcf and result.individual_ranges[0].assumptions['base_cashflow'] == 5
        assert result.method_count == 1 and result.composite_confidence == ValueConfidence.SPECULATIVE
        assert 'free_cash_flow' not in available_methods(dict(data, shares_outstanding=1))
        metrics = dict(data, eps=10, book_value_per_share=10, owner_earnings_per_share=5,
                       shares_outstanding=1, earnings_equity=.2)
        report = generate_mosee_intelligence('X', 1, metrics)
        assert report.verdict == InvestmentVerdict.WATCHLIST
        assert report.valuation.method_count == 3
        assert 'average' in report.recommendation.lower()
    assert cash([10, 10, np.nan]) == dict(free_cash_flow=None, average_free_cash_flow=10)


def test_unknown_cash_is_not_cash_burn():
    cf = fd.cash_flow_data_dic(pd.DataFrame({'year': {'Capital Expenditure': 10}}))
    result = build(free_cash_flow=cf['fcf_latest'], average_free_cash_flow=cf['fcf_avg'])
    assert not result.burns_cash and not result.averaged_fcf
    assert result.composite_conservative > 0


def burner(**kwargs):
    metrics = dict(cash([2, -5, -9]), eps=10, book_value_per_share=10, owner_earnings_per_share=5,
                   shares_outstanding=1, earnings_equity=.2, net_income_latest=5)
    return generate_mosee_intelligence('X', 1, {**metrics, **kwargs})


def test_profitable_burner_has_no_cautious_price_or_alert(monkeypatch):
    report = burner()
    assert report.verdict == InvestmentVerdict.WATCHLIST
    assert 'investing heavily: research only' in report.recommendation
    assert '$' not in report.recommendation and not report.action_items
    assert 'burns cash' in report.summary()
    assert report.valuation.get_verdict(1)['buy_below_price'] is None
    assert compute_implied_annual_return(report, {}) is None
    intel = report.to_dict()
    assert intel['margin_of_safety'] == dict(ratio=None, has_mos=False, buy_below=None)
    composite = intel['valuation']['composite_range']
    assert all(v is None for v in composite.values())
    assert 'MOSEE score not tested' in str(intel['verdict_rationale'])
    assert 'Quality-Adjusted P/E' in str(intel['verdict_rationale'])
    db = MOSEEDatabaseClient()
    conn = Mock()
    monkeypatch.setattr(db, '_get_conn', lambda: conn)
    assert db.save_analysis_result('run', {'intelligence_report': intel})
    params = conn.cursor.return_value.execute.call_args.args[1]
    assert params[11:15] == (None, False, None, None)
    assert params[15] is None


def test_cash_gate_order_and_reasons():
    assert burner(net_income_latest=-1).verdict == InvestmentVerdict.INSUFFICIENT_DATA
    assert burner(industry='Banks - Regional').valuation is None
    scarce = burner(eps=None, book_value_per_share=None, owner_earnings_per_share=None)
    assert scarce.verdict == InvestmentVerdict.INSUFFICIENT_DATA
    assert 'burns cash' in scarce.recommendation
    assert all(v is None for v in scarce.to_dict()['valuation']['composite_range'].values())
    verdict, _ = _determine_verdict(False, 45, 2, 'MEDIUM', earnings_equity=-.1,
                                    burns_cash=True, profitable=True, num_valuation_methods=2)
    assert verdict == InvestmentVerdict.SELL


def test_profile_preserves_insufficient_data():
    row = {'PAD MoS': .2, 'DCF MoS': .2, 'Earnings per Dollar Equity': .2,
           'intelligence_report': burner(net_income_latest=0).to_dict()}
    profile = build_profile('X', row, confidence_info={'level': 'HIGH', 'score': 95})
    assert profile.recommendation == 'INSUFFICIENT DATA'
    assert profile.intelligence.to_dict()['margin_of_safety'] is None


def test_recent_positive_year_does_not_override_longer_cash_burn():
    flows = cash([-10, np.nan, 2])
    assert flows['average_free_cash_flow'] == -4
    assert 'free_cash_flow' not in available_methods(dict(flows, shares_outstanding=1))
    report = burner(**flows)
    assert report.valuation.burns_cash and report.margin_of_safety is None
    assert all(r.method != 'DCF' for r in report.valuation.individual_ranges)
    assert 'DCF excluded' in str(report.verdict_rationale)


def test_averaged_dcf_cannot_supply_a_second_credible_method():
    methods = [ValuationRange(60, 100, 150, 'book', M),
               ValuationRange(100, 100, 150, 'DCF', M, {'averaged_fcf': True}),
               ValuationRange(20, 100, 150, 'P/E', L)]
    result = CompositeValuationRange('X', methods, 50)
    assert result.composite_conservative == 20
    assert result.method_count == 2


def test_book_exclusion_is_disclosed_and_never_uses_price():
    metrics = dict(book_value_per_share=3, free_cash_flow=10, owner_earnings_per_share=10,
                   shares_outstanding=1, book_retention_reason=reason(statements()), earnings_equity=.1)
    for price in (1, 1000):
        report = generate_mosee_intelligence('X', price, metrics)
        assert report.valuation.book_excluded
        assert 'Quality-Adjusted Book Value excluded' in str(report.verdict_rationale)


def test_cash_burn_uses_the_same_recent_window_everywhere():
    assert cash([-100] * 10 + [10] * 5)['average_free_cash_flow'] == 10
    assert cash([100] * 10 + [-10] * 5)['average_free_cash_flow'] == -10
    assert cash([5] + [np.nan] * 5) == dict(free_cash_flow=None, average_free_cash_flow=None)


def test_averaged_cash_flow_gives_no_implied_return():
    metrics = dict(eps=10, book_value_per_share=80, owner_earnings_per_share=10,
                   shares_outstanding=1, earnings_equity=.2)
    normal = generate_mosee_intelligence('X', 20, {**metrics, **cash([10, 10, 10])})
    averaged = generate_mosee_intelligence('X', 20, {**metrics, **cash([10, 10, -5])})
    assert compute_implied_annual_return(normal, {}) is not None
    assert averaged.valuation.averaged_fcf and compute_implied_annual_return(averaged, {}) is None


@pytest.mark.parametrize('quality', [50, 67, 80])
def test_removing_a_method_never_raises_confidence(quality):
    order = [ValueConfidence.SPECULATIVE, L, M, H]
    metrics = dict(eps=10, book_value_per_share=1, free_cash_flow=10, owner_earnings_per_share=10,
                   shares_outstanding=1, earnings_growth=0)
    kept = build_composite_valuation('X', metrics, quality)
    dropped = build_composite_valuation('X', {**metrics, 'book_retention_reason': None}, quality)
    assert dropped.book_excluded and not kept.book_excluded
    assert order.index(dropped.composite_confidence) <= order.index(kept.composite_confidence)
    burning = build_composite_valuation('X', {**metrics, 'average_free_cash_flow': -1}, quality)
    assert burning.composite_confidence != H
