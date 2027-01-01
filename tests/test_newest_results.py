"""What has been reported since the accounts? For the page and FAF only: never a rating."""
import json
import math
from datetime import date, datetime, timezone

import pytest

from MOSEE.newest_results import MAX_SUMMARY, business_summary, newest_results

TODAY = date(2027, 1, 1)
YEAR_END = date(2026, 3, 31)


def info(as_of=date(2026, 9, 30), **over):
    when = datetime(as_of.year, as_of.month, as_of.day, tzinfo=timezone.utc).timestamp()
    return {'mostRecentQuarter': int(when), 'revenueGrowth': -.097, 'earningsQuarterlyGrowth': -.399,
            'netIncomeToCommon': 3000., 'totalRevenue': 23000., 'totalCash': 11000., 'totalDebt': 1000.,
            'financialCurrency': 'CNY', **over}


def read(data, accounts_end=YEAR_END, currency='CNY', rate=.14):
    result = newest_results(data, accounts_end, currency, rate, TODAY)
    json.dumps(result, allow_nan=False)
    return result


def test_a_newer_half_year():
    r = read(info())
    assert r['as_of'] == '2026-09-30' and r['accounts_to'] == '2026-03-31' and r['newer']
    assert r['sales_growth'] == -.097 and r['profit_growth'] == -.399
    assert r['profit_12m'] == pytest.approx(420) and r['net_cash'] == pytest.approx(1400)


@pytest.mark.parametrize('as_of,accounts_end,newer', [
    (date(2026, 3, 31), YEAR_END, False),
    (date(2026, 10, 25), date(2026, 10, 31), False),  # a 52-week year, written two ways
    (date(2026, 6, 30), YEAR_END, True),
])
def test_newer_only_when_a_period_has_passed(as_of, accounts_end, newer):
    assert read(info(as_of), accounts_end)['newer'] is newer


@pytest.mark.parametrize('data', [
    None, {}, info(mostRecentQuarter=None), info(mostRecentQuarter='soon'), info(mostRecentQuarter=math.nan),
    info(date(2027, 3, 31)), info(date(2024, 12, 31)),
])
def test_no_usable_date_means_no_answer(data):
    assert read(data) is None


def test_yahoo_behind_the_accounts_says_nothing():
    assert read(info(date(2025, 12, 31))) is None


def test_another_currency_gives_growth_but_no_amounts():
    r = read(info(financialCurrency='USD'))
    assert r['profit_12m'] is None and r['net_cash'] is None and r['sales_growth'] == -.097
    assert read(info(financialCurrency=None))['sales_12m'] is None
    assert read(info(financialCurrency='GBp'), currency='GBP')['sales_12m'] is not None


@pytest.mark.parametrize('rate', [0, -1, math.nan, None])
def test_no_rate_means_no_amounts(rate):
    assert read(info(), rate=rate)['profit_12m'] is None


def test_unknown_is_never_zero():
    r = read(info(revenueGrowth=math.inf, earningsQuarterlyGrowth=48., netIncomeToCommon=None, totalDebt=None))
    assert r['sales_growth'] is r['profit_growth'] is r['profit_12m'] is r['net_cash'] is None
    assert read(info(netIncomeToCommon=-500.))['profit_12m'] == pytest.approx(-70)


def test_the_description_is_tidied_and_cut_at_a_sentence():
    assert business_summary(' Makes\n bears. ') == 'Makes bears.'
    assert business_summary('') is business_summary(None) is business_summary(7) is None
    cut = business_summary('It makes bears. ' * 200)
    assert len(cut) <= MAX_SUMMARY and cut.endswith('bears.')
