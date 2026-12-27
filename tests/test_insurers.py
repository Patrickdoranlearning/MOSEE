import math

import pytest

from MOSEE.insurers import CONGLOMERATE_NOTE, value_insurer

YEARS = range(2016, 2026)


def rows(values):
    return [{'year': y, 'value': v} for y, v in values.items()]


def insurer(roe=0.12, industry='Insurance - Property & Casualty', **changes):
    """Ten steady years: book grows 5% a year and the rest of the profit is paid out."""
    returns = roe if isinstance(roe, dict) else {y: roe + (0.01 if y % 2 else -0.01) for y in YEARS}
    equity = {2015: 1000.0}
    for y in YEARS:
        equity[y] = equity[y - 1] * 1.05
    income = {y: returns[y] * (equity[y] + equity[y - 1]) / 2 for y in YEARS}
    inputs = {
        'equity': equity, 'net_income': income, 'common_equity': dict(equity),
        'tangible_book': {y: v * 0.9 for y, v in equity.items()},
        'dividends': {y: -(income[y] - equity[y] + equity[y - 1]) for y in YEARS},
        'buybacks': {y: 0.0 for y in YEARS},
        'shares': {y: 100.0 for y in [2015, *YEARS]},
    }
    for name, edit in changes.pop('edit', {}).items():
        edit(inputs[name])
    return {'ticker': 'TEST', 'industry': industry, 'current_price': 10.0, 'insurer_as_of_year': 2026,
            'shares_outstanding': 100.0, 'insurer_inputs': {k: rows(v) for k, v in inputs.items()}, **changes}


def test_value_is_book_times_normal_return():
    v = value_insurer(insurer())
    book = 1000 * 1.05 ** 10 / 100
    error = 0.01 * math.sqrt(10 / 9) / math.sqrt(10)
    assert v['status'] == 'valued'
    assert v['base'] == pytest.approx(book * 0.12 / 0.10)
    assert v['conservative'] == pytest.approx(book * (0.12 - error) / 0.12)
    assert v['optimistic'] == pytest.approx(book * (0.12 + error) / 0.10)


def test_range_order_holds_when_the_return_is_capped_or_skewed():
    skewed = {y: 0.08 for y in YEARS}
    skewed[2020] = 0.60
    for roe in (0.12, 0.45, skewed):
        v = value_insurer(insurer(roe=roe))
        assert 0 < v['conservative'] <= v['base'] <= v['optimistic']
    assert value_insurer(insurer(roe=0.45))['normal_roe'] == 0.20


@pytest.mark.parametrize('industry', [
    'Insurance - Life', 'Insurance - Specialty', 'Insurance Brokers', 'Banks - Regional', None, float('nan')])
def test_other_industries_are_not_touched(industry):
    assert value_insurer(insurer(industry=industry)) is None


def drop(*years):
    return lambda values: [values.pop(y, None) for y in years]


def put(**values):
    return lambda target: target.update({int(k[1:]): v for k, v in values.items()})


@pytest.mark.parametrize('edit, reason', [
    ({'net_income': drop(2018)}, 'has 7'),
    ({'net_income': put(y2018=float('nan'))}, 'has 7'),
    ({'net_income': drop(2025)}, '2025 accounts are not complete yet'),
    ({'equity': put(y2019=-5.0)}, 'negative equity in 2019'),
    ({'equity': put(y2019=0.0)}, 'negative equity in 2019'),
    ({'tangible_book': drop(2025)}, 'tangible book value unknown'),
    ({'tangible_book': put(y2025=100.0)}, 'mostly goodwill'),
    ({'equity': put(y2020=2500.0)}, 'in 2020: accounts not comparable'),
    ({'net_income': put(y2025=20.0)}, 'far below normal'),
    ({'dividends': put(**{f'y{y}': 0.0 for y in YEARS})}, 'did not reach book value'),
    ({'common_equity': drop(2025)}, 'book value per share unknown'),
    ({'shares': drop(2025)}, 'book value per share unknown'),
    ({'shares': put(y2025=50.0)}, 'does not match the accounts'),
    ({'equity': drop(2025)}, '2025 accounts are not complete yet'),
    ({'net_income': put(y2026=200.0)}, '2026 accounts are not complete yet'),
])
def test_refusals_name_the_reason(edit, reason):
    v = value_insurer(insurer(edit=edit))
    assert v['status'] == 'refused' and reason in v['reason']


def test_negative_equity_times_negative_return_is_never_a_value():
    v = value_insurer(insurer(roe=-0.24, edit={'equity': lambda e: e.update({y: -v for y, v in e.items()})}))
    assert v['status'] == 'refused'


def test_uneven_returns_are_refused():
    assert 'uneven' in value_insurer(insurer(roe={y: 0.30 if y % 2 else -0.28 for y in YEARS}))['reason']


def test_missing_payouts_are_unknown_not_zero():
    gaps = {'dividends': lambda d: d.clear()}
    v = value_insurer(insurer(edit=gaps))
    assert v['status'] == 'valued' and v['profit_check'].startswith('not possible')


@pytest.mark.parametrize('change', [
    {'shares_outstanding': None}, {'shares_outstanding': 0}, {'shares_outstanding': float('nan')},
    {'shares_outstanding': 50.0}, {'shares_outstanding': 200.0}, {'insurer_inputs': None},
    {'current_price': None}, {'current_price': 0}, {'current_price': float('nan')}])
def test_bad_share_count_price_or_no_inputs_is_refused(change):
    assert value_insurer({**insurer(), **change})['status'] == 'refused'


def test_old_accounts_are_refused():
    assert value_insurer(insurer(insurer_as_of_year=2027))['status'] == 'valued'      # 2026 not filed yet
    for year in (2028, 2032, None):
        assert value_insurer(insurer(insurer_as_of_year=year))['reason'] == 'latest accounts are from 2025'


def test_the_profit_check_does_not_claim_to_have_seen_new_shares():
    assert 'new share issues are not checked' in value_insurer(insurer())['profit_check']


def test_a_loss_making_decade_is_refused():
    loss = {y: -0.012 if y % 2 else 0.01 for y in YEARS}
    assert value_insurer(insurer(roe=loss))['status'] == 'refused'


def test_the_same_year_twice_with_different_figures_is_unknown():
    metrics = insurer()
    metrics['insurer_inputs']['common_equity'].append({'year': 2025, 'value': 800.0})
    assert value_insurer(metrics)['reason'] == 'book value per share unknown'
    metrics = insurer()
    metrics['insurer_inputs']['common_equity'] *= 2      # the same figure twice is fine
    assert value_insurer(metrics)['status'] == 'valued'


def test_a_buyback_since_the_accounts_does_not_raise_the_value():
    assert value_insurer(insurer(shares_outstanding=87.0))['base'] == value_insurer(insurer())['base']


def test_berkshire_counts_a_shares_and_trades_in_b_shares():
    berkshire = dict(ticker='BRK-B', industry='Insurance - Diversified')
    v = value_insurer(insurer(**berkshire, shares_outstanding=150_000.0))
    assert v['base'] == pytest.approx(value_insurer(insurer())['base'] / 1500)
    assert value_insurer(insurer(**berkshire, shares_outstanding=100.0))['status'] == 'refused'


def test_berkshire_carries_the_conglomerate_note():
    v = value_insurer(insurer(ticker='BRK-B', industry='Insurance - Diversified', shares_outstanding=150_000.0))
    assert CONGLOMERATE_NOTE in v['caveat'] and 'never a BUY' in v['caveat']


# ---- Through the verdict engine ----

def report(metrics, price=10.0):
    from MOSEE.mosee_intelligence import generate_mosee_intelligence
    engine = {'eps': 1.9, 'book_value_per_share': 16.0, 'roe': 0.12, 'net_income': 190.0,
              'earnings_equity': 0.19, 'is_unmodeled_financial': True, **metrics}
    return engine, generate_mosee_intelligence('TEST', price, engine)


@pytest.mark.parametrize('price', [0.5, 10.0, 500.0])
def test_a_valued_insurer_is_watchlist_at_any_price(price):
    from MOSEE.mosee_intelligence import compute_implied_annual_return
    metrics, r = report(insurer(), price)
    assert r.verdict.value == 'WATCHLIST'
    assert r.margin_of_safety == pytest.approx(price / r.valuation.composite_conservative)
    assert (r.has_margin_of_safety, r.buy_below_price, r.confidence) == (False, None, 'LOW')
    assert compute_implied_annual_return(r, metrics) is None
    failed = [g['gate'] for g in r.verdict_rationale['gates'] if not g['passed']]
    assert 'Reserves and solvency' in failed      # keeps it out of "Closest to a buy"
    assert 'never a BUY' in r.recommendation and r.summary()
    direct = r.valuation.get_verdict(price)
    assert direct['recommendation'] == 'Research only' and direct['buy_below_price'] is None


def test_the_range_is_the_method_unclipped_by_the_quality_score():
    metrics = insurer()
    value = value_insurer(metrics)
    _, r = report(metrics)
    assert r.valuation.composite_optimistic == value['optimistic']
    assert r.to_dict()['valuation']['individual_valuations'][0]['method'] == 'Insurer Book Value'


def test_a_refused_insurer_says_why_and_has_no_value():
    _, r = report(insurer(edit={'net_income': drop(2018)}))
    assert r.verdict.value == 'WATCHLIST' and r.valuation is None and r.margin_of_safety is None
    assert 'Insurer not valued: needs 8 years' in r.recommendation


def test_too_little_data_still_wins():
    _, r = report({**insurer(), 'eps': None, 'book_value_per_share': None})
    assert r.verdict.value == 'INSUFFICIENT DATA' and r.valuation is None


@pytest.mark.parametrize('industry', ['Insurance - Life', 'Banks - Regional', 'REIT - Retail'])
def test_other_financials_read_as_before(industry):
    _, r = report(insurer(industry=industry))
    assert r.valuation is None and r.recommendation == f'WATCHLIST: Sector not modelled — {industry}'
