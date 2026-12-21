"""Small synthetic freeze, using the real source chain and analysis runner."""
import json
import socket
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from scripts import replay_analysis as ra


SHARES = 9_007_199_254_740_993


def statements():
    def frame(**rows):
        return pd.DataFrame.from_dict(
            {name.replace('_', ' '): [value] * 4 for name, value in rows.items()},
            orient='index', columns=pd.date_range('2021-12-31', periods=4, freq='YE'))

    income = frame(Total_Revenue=1000., Net_Income=120., EBIT=150., EBITDA=160.,
                   Gross_Profit=500., Interest_Expense=10., Unmapped_Income=0.)
    income.iloc[-1, -1] = np.nan
    return dict(financials=income,
                balance_sheet=frame(Total_Assets=800., Total_Liabilities=300.,
                                    Stockholders_Equity=500., Current_Assets=250.,
                                    Current_Liabilities=100., Cash_And_Cash_Equivalents=75.,
                                    Total_Debt=200., Long_Term_Debt=190.),
                cashflow=frame(Net_Income=120., Operating_Cash_Flow=155.,
                               Capital_Expenditure=-20., Depreciation_And_Amortization=10.))


@pytest.fixture
def folder(tmp_path, monkeypatch):
    folder = tmp_path / 'freeze'
    prices = pd.DataFrame({'Close': [20., 21.], 'High': [21., 22.], 'Low': [19., 20.],
                           'Open': [19., 20.], 'Volume': [SHARES, 1]},
                          index=pd.date_range('2024-01-02', periods=2, tz='Europe/London', name='Date'))
    prices.columns = pd.MultiIndex.from_product([prices.columns, ['TEST']], names=['Price', 'Ticker'])
    info = dict(shares=SHARES, currency='GBp', financialCurrency='GBP',
                headers={'Authorization': 'private'}, apiKey='secret')
    yahoo = {'timeseries': {'result': [
        {'meta': {'type': ['annualNetIncome']},
         'annualNetIncome': [{'asOfDate': '2020-12-31', 'reportedValue': {'raw': 95}}]}]}}
    response = SimpleNamespace(status_code=200, json=lambda: yahoo, headers={'Cookie': 'private'})
    session = SimpleNamespace(get=lambda *a, **k: response)
    tick = SimpleNamespace(history=lambda **k: None, _data=SimpleNamespace(_session=session))

    def sec_get(url):
        if url.endswith('company_tickers.json'):
            return b'{"0":{"ticker":"TEST","cik_str":123}}'
        assert url.endswith('CIK0000000123.json')
        facts = {'NetIncomeLoss': {'units': {'USD': [
            {'end': '2019-12-31', 'form': '10-K', 'val': 90}]}}}
        return json.dumps({'facts': {'us-gaap': facts}}).encode()

    def download(symbol, **kwargs):
        if symbol == 'EMPTY':
            return pd.DataFrame()
        if symbol == 'BROKEN':
            return pd.DataFrame({'Open': [1.]})
        return prices.copy()

    with monkeypatch.context() as m:
        m.setattr(ra.market, 'rl_download_stock_data', download)
        m.setattr(ra.market, 'rl_get_fast_info', lambda symbol: info)
        fx = SimpleNamespace(history=lambda **k: pd.DataFrame({'Close': [1.25]}))
        m.setattr(ra.limiter, '_get_cached_ticker', lambda pair: fx)
        m.setattr(ra.limiter, '_wait_for_rate_limit', lambda: None)
        m.setattr(ra.limiter, 'get_ticker_info', lambda symbol: info)
        m.setattr(ra.fundamentals, 'get_financial_statements', lambda symbol: statements())
        m.setattr(ra.sec, '_rate_limited_get', sec_get)
        m.setattr(ra.yf, 'Ticker', lambda symbol: tick)
        m.setattr(ra.yahoo, '_MIN_INTERVAL', 0)
        m.setattr(ra.yahoo, '_last_request_time', 0)
        m.setenv('FMP_API_KEY', 'private-key')
        m.setattr(ra.fmp, '_rate_limited_get', lambda url: [
            dict(date='2018-12-31', netIncome=60, reportedCurrency='GBP')
        ] if '/income-statement?' in url else [])
        manifest = ra.main(['capture', 'TEST', 'EMPTY', 'BROKEN', '--out', str(folder),
                            '--industry', 'TEST=Auto Parts', '--country', 'TEST=United Kingdom'])
    assert [item['ticker'] for item in manifest['failures']] == ['EMPTY', 'BROKEN'], manifest
    return folder


def test_replay_is_repeatable_and_keeps_failures(folder, tmp_path):
    a, b = tmp_path / 'a.json', tmp_path / 'b.json'
    ra.main(['replay', '--in', str(folder), '--out', str(a)])
    ra.replay(folder, b)
    assert a.read_bytes() == b.read_bytes()
    rows = json.loads(a.read_text())
    assert 'No price data' in rows['EMPTY']['error']
    assert "KeyError: 'Close'" in rows['BROKEN']['error']
    row = rows['TEST']
    assert row['error'] is None, row
    assert row['verdict'] and row['gates'] and row['methods']
    assert row['years_of_history'] == 7
    assert row['shares_outstanding'] == SHARES
    assert row['survival']['free_cash_flow'] == 135 * 1.25
    assert 'data_quality_score' in row['confidence']
    assert all('confidence' in v for v in row['methods'].values())


def test_lossless_inputs_and_no_secrets(folder):
    record = ra._read(folder / '000.json')
    assert record['args']['ticker_info'] == {'industry': 'Auto Parts', 'country': 'United Kingdom'}
    raw = record['raw']
    saved = raw['get_financial_statements'][0]['value']['financials']
    pd.testing.assert_frame_equal(saved, statements()['financials'], check_freq=False)
    assert pd.isna(saved.loc['Unmapped Income'].iloc[-1])
    assert 'Tax Provision' not in saved.index
    assert saved.iloc[-1, 0] == 0
    prices = raw['rl_download_stock_data'][0]['value']
    assert prices.index[0] == pd.Timestamp('2024-01-02', tz='Europe/London')
    assert prices['Volume', 'TEST'].iloc[0] == SHARES
    assert prices['Close', 'TEST'].iloc[0] == 20
    assert [r['value'] for r in raw['fx:GBP']] == [1.25, 1.25]
    assert raw['fx:GBP'][0]['history'].iloc[0, 0] == 1.25
    assert record['observed']['get_shares_outstanding'][0]['value'] == SHARES
    for path in folder.iterdir():
        assert not any(token in path.read_text() for token in ('private', 'secret', 'headers', 'apikey='))


def test_raw_parsers_and_pinned_clock(folder, tmp_path, monkeypatch):
    record = ra._read(folder / '000.json')
    record['captured_at'] = '2031-02-01T04:05:06+00:00'
    raw = record['raw']
    series = raw['timeseries']['body']['timeseries']['result'][0]
    series['annualNetIncome'][0]['reportedValue']['raw'] = 81
    raw['companyfacts']['facts']['us-gaap']['NetIncomeLoss']['units']['USD'][0]['val'] = 72
    raw['fmp:income-statement'][0]['value'] = [
        dict(date='2018-12-31', netIncome=61, reportedCurrency='GBP')]
    ra._write(folder / '000.json', record)
    download = ra.fundamentals.fundamental_downloads
    seen = []

    def spy(*args, **kwargs):
        assert kwargs['db_client'] is None
        result = download(*args, **kwargs)
        seen.append((ra.runner.datetime.now().year,
                     result['income_sheet_statements'].loc['Net Income'].tolist()))
        return result

    monkeypatch.setattr(ra.fundamentals, 'fundamental_downloads', spy)
    ra.replay(folder, tmp_path / 'result.json')
    assert seen == [(2031, [61, 72, 81, 120, 120, 120, 120])]


def test_live_call_names_function_even_when_swallowed(folder, tmp_path, monkeypatch):
    def bad(*args, **kwargs):
        socket.create_connection(('example.invalid', 443))

    monkeypatch.setattr(ra.market, 'get_scuttlebutt_info', bad)
    with pytest.raises(ra.OfflineError, match='socket.create_connection'):
        ra.replay(folder, tmp_path / 'result.json')


def test_compare_every_leaf(tmp_path, capsys):
    a, b = tmp_path / 'a.json', tmp_path / 'b.json'
    ra._write(a, {'A': {'gates': [{'passed': False}], 'same': 1, 'extra': None}})
    ra._write(b, {'A': {'gates': [{'passed': True}], 'same': 1}, 'B': {'error': 'a|b'}})
    ra.main(['compare', str(a), str(b)])
    table = capsys.readouterr().out
    assert 'gates[0].passed | false | true' in table
    assert 'extra | null | (missing)' in table
    assert 'B | error' in table and r'a\|b' in table
    assert 'same' not in table


def test_warehouse_modes_and_process_order(folder, tmp_path):
    expected = tmp_path / 'none.json'
    ra.replay(folder, expected)
    for mode, workers in [('old', 1), ('new', 3)]:
        path = tmp_path / (mode + '.json')
        ra.main(['replay', '--in', str(folder), '--out', str(path),
                 '--warehouse', mode, '--workers', str(workers)])
        assert path.read_bytes() == expected.read_bytes()
