"""No database or network. Exercise the warehouse read/write contract and join."""
from types import SimpleNamespace
from unittest.mock import Mock

import pandas as pd
import pytest

from MOSEE.data_retrieval import fundamental_data as fd, sec_edgar as sec
from MOSEE.db_client import MOSEEDatabaseClient
from MOSEE.financial_history import HISTORY_SOURCE, history_from_rows
from scripts.replay_analysis import MemoryWarehouse


def frame(date, **rows):
    return pd.DataFrame({pd.Timestamp(date): rows})


class HistoryCursor:
    """Single ticker/statement. Model same-day conflict handling in memory."""
    def __init__(self):
        self.rows = {
            2022: dict(source='yfinance', currency='USD', data={'Debt': 999}),
            2023: dict(source=HISTORY_SOURCE, currency='GBP', data={'Debt': 2}),
            2024: dict(source=HISTORY_SOURCE, currency='EUR', data={'Debt': 3}),
        }

    def execute(self, query, args):
        sql = ' '.join(query.split())
        if sql.startswith('SELECT'):
            assert 'fiscal_year, data, currency, source' in sql
            return
        assert 'ON CONFLICT (ticker, statement_type, fiscal_year) DO UPDATE' in sql
        assert 'currency = EXCLUDED.currency' in sql
        assert 'source = EXCLUDED.source' in sql
        assert 'stored.source IS DISTINCT FROM EXCLUDED.source' in sql
        assert 'stored.fiscal_year = %s' in sql and 'newer.fiscal_year > stored.fiscal_year' in sql
        assert "INTERVAL '1 day'" in sql and 'DELETE' not in sql
        ticker, kind, year, data, currency, source, marker, latest = args
        assert marker == HISTORY_SOURCE and latest == 2025
        old = self.rows.get(year)
        self.rowcount = 0
        if not old or (source == marker and old['source'] != marker):
            self.rows[year] = dict(data=data.adapted, source=source, currency=currency)
            self.rowcount = 1

    def fetchall(self):
        return [dict(fiscal_year=year, **row) for year, row in self.rows.items()]

    def close(self):
        pass


def test_read_currency_filter_and_one_time_replacement_sql(monkeypatch):
    cursor = HistoryCursor()
    db = MOSEEDatabaseClient()
    conn = SimpleNamespace(cursor=lambda: cursor, commit=Mock(), rollback=Mock())
    monkeypatch.setattr(db, '_get_conn', lambda: conn)
    key = ('TEST', 'balance_sheet')
    history = db.get_financial_history(*key, 'GBp')
    assert history['ignored'] == {'old source': 1, 'currency mismatch': 1}
    assert history['years'] == ['2023']
    data = pd.DataFrame([[1, 200, 300, 4]], index=['Debt'],
                        columns=pd.to_datetime(['2022-09-30', '2023-09-30', '2024-09-30', '2025-09-30']))
    saved = fd.dataframe_to_json(data)
    assert db.save_financial_history(*key, saved, 'GBP', HISTORY_SOURCE) == 2
    assert cursor.rows[2022]['currency'] == 'GBP'
    assert cursor.rows[2022]['source'] == HISTORY_SOURCE
    assert cursor.rows[2023]['data']['Debt'] == 2
    assert cursor.rows[2024]['currency'] == 'EUR'
    assert db.save_financial_history(*key, saved, 'GBP', HISTORY_SOURCE) == 0
    assert db.save_financial_history(*key, saved, 'USD', 'legacy') == 0
    history = db.get_financial_history(*key, 'GBP')
    assert history['years'] == ['2022', '2023', '2025']
    assert history['line_items']['Debt']['2022'] == 1
    assert history['period_ends']['2022'] == '2022-09-30'
    conn.rollback.assert_not_called()


def test_deep_warehouse_is_last_and_rejections_logged_once(monkeypatch, capsys):
    db = MemoryWarehouse()
    data = pd.DataFrame([[300] * 15, [4] * 15, [8] * 15], index=['Yahoo', 'SEC', 'stored'],
                        columns=pd.date_range('2011-12-31', periods=15, freq='YE'))
    db.save_financial_history('X', 'income_statement', fd.dataframe_to_json(data), 'USD', HISTORY_SOURCE)
    db.rows['income_statement', 2011]['source'] = 'old'
    db.rows['income_statement', 2012]['currency'] = 'EUR'
    db.rows['balance_sheet', 2026] = dict(source='old', currency='USD', fiscal_year=2026, data={'Debt': 40})
    monkeypatch.setattr('MOSEE.data_retrieval.rate_limiter.get_ticker_info',
                        lambda _: {'financialCurrency': 'USD'})
    monkeypatch.setattr(fd, 'get_financial_statements',
                        lambda _: {'financials': frame('2025-12-31', Yahoo=0)})
    monkeypatch.setattr(fd, 'yahoo_ts_get_extended_financials', lambda _: None)
    fetch = Mock(return_value={'financials': frame('2025-12-29', Yahoo=1, SEC=2)})
    monkeypatch.setattr(fd, 'edgar_get_extended_financials', fetch)
    monkeypatch.setattr(fd, 'fmp_get_extended_financials', lambda _: None)
    result = fd.fundamental_downloads('X', db_client=db)
    fetch.assert_called_once_with('X')
    inc = result['income_sheet_statements']
    assert inc.shape == (3, 13)
    assert inc.iloc[:, -1].to_dict() == {'Yahoo': 0, 'SEC': 2, 'stored': 8}
    assert result['balance_sheet_statements'].empty
    log = capsys.readouterr().out
    assert log.count('ignored') == 1
    assert 'ignored 3 rows (2 old source, 1 currency mismatch)' in log


def test_phantom_january_and_actual_period_end_round_trip():
    original = frame('2026-01-03', Income=5)
    saved = fd.dataframe_to_json(original)
    assert saved['years'] == ['2025']
    assert saved['period_ends'] == {'2025': '2026-01-03'}
    pd.testing.assert_frame_equal(fd.json_to_dataframe(saved), original, check_dtype=False)
    assert not history_from_rows([dict(fiscal_year=2026, data={}, source='yfinance',
                                       currency='USD')], 'USD')['years']


@pytest.mark.parametrize('days,fill', [(9, True), (10, True), (11, False), (90, False)])
def test_end_distance(days, fill):
    day = pd.Timestamp('2025-12-31')
    primary = frame(day, X=float('nan'), Y=0)
    extra = frame(day - pd.Timedelta(days=days), X=15, Y=16)
    result = sec.merge_with_yfinance({'financials': primary}, {'financials': extra})['financials']
    assert len(result.columns) == 1 and result.loc['Y', day] == 0
    assert (result.loc['X', day] == 15) == fill


def test_january_normalization_does_not_shorten_distance():
    a = frame('2025-12-23', X=float('nan'))
    b = frame('2026-01-03', X=17)
    merged = sec.merge_with_yfinance({'financials': a}, {'financials': b})['financials']
    assert merged.shape == (1, 1) and pd.isna(merged.iloc[0, 0])


def test_later_close_whole_no_same_source_fusion():
    data = pd.concat([frame('2025-12-29', X=3, Y=1), frame('2025-12-31', X=None, Y=2)], axis=1)
    result = sec.merge_with_yfinance({'financials': data}, {})['financials']
    assert list(result.columns) == [pd.Timestamp('2025-12-31')]
    assert pd.isna(result.iloc[0, 0]) and result.iloc[1, 0] == 2
    assert fd.dataframe_to_json(data)['line_items']['X'] == {'2025': None}


def test_edgar_cash_includes_investments_once_and_ppe_is_not_capex(monkeypatch):
    def fact(value):
        return {'units': {'USD': [{'form': '10-K', 'end': '2024-12-31', 'val': value}]}}
    facts = {'CashCashEquivalentsAndShortTermInvestments': fact(20),
             'PaymentsToAcquirePropertyPlantAndEquipment': fact(5)}
    monkeypatch.setattr(sec, 'get_company_facts', lambda _: {'facts': {'us-gaap': facts}})
    raw = sec.get_extended_financials('X')
    raw['balance_sheet'].loc['Short Term Investments'] = 5
    assert fd.balance_sheet_data_dic(raw['balance_sheet'])['cash_and_investments'].iloc[0] == 20
    assert raw['cashflow'].loc['Purchase Of PPE'].iloc[0] == -5
    assert fd.cash_flow_data_dic(raw['cashflow'])['capex_latest'] is None
