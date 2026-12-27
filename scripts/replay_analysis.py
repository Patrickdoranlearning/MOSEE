#!/usr/bin/env python3
"""Freeze one live analysis per symbol, replay offline, or diff two reports.

Each numbered JSON file contains the runner arguments, observed outputs and
raw inputs. The SEC symbol directory is shared. Only response data is saved,
never request objects. yfinance exposes frames and info, not wire payloads.
Run in a dedicated process because patches, caches and stdout are process-wide.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
import csv
import io
import json
import math
import os
from pathlib import Path
import re
import socket
import sys
import traceback
import urllib.request
from contextlib import ExitStack, contextmanager, redirect_stdout, redirect_stderr
from datetime import date, datetime
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlsplit

import numpy as np
import pandas as pd
import requests
import yfinance as yf
import yfinance.cache as yf_cache

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from MOSEE import analysis_runner as runner
from MOSEE.constants import price_history_start_date
from MOSEE.financial_history import HISTORY_SOURCE, history_from_rows, statement_rows
from MOSEE.data_retrieval import (
    fmp_client as fmp, fundamental_data as fundamentals, market_data as market,
    rate_limiter as limiter, sec_edgar as sec, yahoo_timeseries as yahoo,
)
from MOSEE.scoring.quality_capitulation import _yearly_values


def _axis(axis):
    return dict(labels=axis.tolist(), names=axis.names,
                multi=isinstance(axis, pd.MultiIndex),
                tz=str(axis.tz) if getattr(axis, 'tz', None) else None)


def _encode(value):
    # Preserve column types independently. A mixed float/int matrix coerces
    # large share counts to float before JSON ever sees them.
    if isinstance(value, pd.DataFrame):
        splits = {day.isoformat(): f for day, f in value.attrs.get('splits', {}).items()}
        paid = value.attrs.get('dividends')
        notes = {**({'splits': splits} if splits else {}),
                 **({'dividends': {day.isoformat(): p for day, p in paid.items()}} if paid is not None else {})}
        return {'$frame': True, **notes, 'index': _encode(_axis(value.index)),
                'columns': _encode(_axis(value.columns)),
                'data': [_encode(col.tolist()) for _, col in value.items()],
                'dtypes': list(map(str, value.dtypes))}
    if isinstance(value, (datetime, pd.Timestamp)):
        return {'$timestamp': value.isoformat()}
    if value is pd.NA:
        return {'$na': True}
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return {'$float': str(value)}
    if isinstance(value, (list, tuple)):
        return [_encode(v) for v in value]
    if isinstance(value, dict):
        return {k: _encode(v) for k, v in value.items()
                if re.sub('[^a-z]', '', str(k).lower()) not in
                {'apikey', 'headers', 'requestheaders', 'authorization', 'cookie', 'crumb'}}
    return value


def _index(spec):
    labels = spec['labels']
    if spec['multi']:
        return pd.MultiIndex.from_tuples(list(map(tuple, labels)), names=spec['names'])
    if spec['tz']:
        labels = pd.to_datetime(labels, utc=True).tz_convert(spec['tz'])
    return pd.Index(labels, name=spec['names'][0])


def _decode(obj):
    if '$timestamp' in obj:
        return pd.Timestamp(obj['$timestamp'])
    if '$na' in obj:
        return pd.NA
    if '$float' in obj:
        return float(obj['$float'])
    if '$frame' in obj:
        data = {i: pd.array(col, dtype=dtype) for i, (col, dtype)
                in enumerate(zip(obj['data'], obj['dtypes']))}
        frame = pd.DataFrame(data, index=_index(obj['index']))
        frame.columns = _index(obj['columns'])
        for note in ('splits', 'dividends'):
            if note in obj:
                frame.attrs[note] = {date.fromisoformat(day): f for day, f in obj[note].items()}
        return frame
    return obj


def _write(path, data):
    body = json.dumps(_encode(data), ensure_ascii=False, allow_nan=False)
    key = os.getenv('FMP_API_KEY')
    if key:
        body = body.replace(json.dumps(key)[1:-1], '[redacted]')
    path.write_text(body + '\n', encoding='utf-8')


def _read(path):
    return json.loads(path.read_text(encoding='utf-8'), object_hook=_decode)


def _error(exc):
    msg = str(exc)
    if re.search(r'(?i)https?://|api[_-]?key|header|authorization|cookie|bearer |crumb', msg):
        msg = 'request details redacted'
    return f'{type(exc).__name__}: {msg}'


class OfflineError(RuntimeError):
    """A missing recording or an attempted external request."""


@contextmanager
def offline():
    # The runner and source chain catch Exception. Re-raise violations even
    # when one of those handlers would otherwise turn them into missing data.
    attempts = []

    def block(name):
        def denied(*args, **kwargs):
            error = OfflineError(f'Offline replay blocked {name}')
            attempts.append(error)
            raise error
        return denied

    with ExitStack() as stack:
        for module, names in (
            (socket, ('create_connection', 'getaddrinfo', 'gethostbyname')),
            (socket.socket, ('connect', 'connect_ex', 'sendto')),
            (urllib.request, ('urlopen',)),
            (requests.Session, ('request',)),
            (yf, ('Ticker', 'download')),
            (limiter, ('_get_cached_ticker',)),
        ):
            for name in names:
                stack.enter_context(patch.object(module, name, block(module.__name__ + '.' + name)))
        try:
            from curl_cffi.requests import Session
        except ImportError:
            pass
        else:
            stack.enter_context(patch.object(Session, 'request', block('curl_cffi.Session.request')))
        try:
            yield block
        finally:
            if attempts:
                raise attempts[0]


def _yahoo_fetch(raw, block):
    """Keep the real _fetch_timeseries JSON parser behind a tiny session proxy."""
    fetch = yahoo._fetch_timeseries
    ticker_factory = yf.Ticker

    def wrapped(symbol, types):
        if block:
            if 'timeseries' not in raw:
                block('yahoo_timeseries._fetch_timeseries')()
            response = raw['timeseries']
            if response is None:  # no response reached the parser
                return {}

            def get(*args, **kwargs):
                return SimpleNamespace(status_code=response['status'], json=lambda: response['body'])

            tick = SimpleNamespace(history=lambda **kwargs: None)
        else:
            raw['timeseries'] = None
            try:
                tick = ticker_factory(symbol)
            except Exception:
                return {}

            def get(*args, **kwargs):
                resp = tick._data._session.get(*args, **kwargs)
                raw['timeseries'] = {'status': resp.status_code, 'body': None}
                try:
                    raw['timeseries']['body'] = resp.json()
                except ValueError:
                    pass
                return resp

        proxy = SimpleNamespace(history=tick.history,
                                _data=SimpleNamespace(_session=SimpleNamespace(get=get)))
        with patch.object(yf, 'Ticker', return_value=proxy):
            return fetch(symbol, types)
    return wrapped


def _fx_fetch(raw, block):
    """Keep the one-day FX history where available, including failed lookups."""
    get_rate = market.get_exchange_rate_to_usd
    cached_ticker = limiter._get_cached_ticker

    def rate(currency):
        label = 'fx:' + currency
        if block:
            if not raw.get(label):
                block('get_exchange_rate_to_usd ' + currency)()
            entry = raw[label].pop(0)
            if 'history' not in entry:  # in-process rate cache, or no response
                return entry['value']
        else:
            entry = {}
            raw.setdefault(label, []).append(entry)

        def ticker(pair):
            def history(**kwargs):
                if not block:
                    entry['history'] = cached_ticker(pair).history(**kwargs)
                return entry['history']
            return SimpleNamespace(history=history)

        with patch.object(limiter, '_get_cached_ticker', ticker):
            entry['value'] = get_rate(currency)
        return entry['value']
    return rate


@contextmanager
def _sources(record, shared, block=None):
    """Observe high-level calls and substitute only the underlying data on replay."""
    raw, observed = record['raw'], record['observed']
    with ExitStack() as stack:
        def replace(module, name, value):
            stack.enter_context(patch.object(module, name, value))

        for module, name in ((yahoo, '_cache'), (sec, '_facts_cache'), (sec, '_cik_cache'),
                             (fmp, '_CACHE')):
            replace(module, name, {})
        if block:
            replace(sec, '_ticker_map', None)
            replace(market, '_exchange_rate_cache', {})
            replace(limiter, '_cache', {})
            replace(limiter, '_wait_for_rate_limit', lambda: None)
            replace(yahoo, '_MIN_INTERVAL', 0)
            replace(yahoo, '_last_request_time', 0)

        def bind(module, name, *, parsed=False, alias=None, key=None):
            original = getattr(module, name)

            def call(*args, **kwargs):
                label = key(*args, **kwargs) if key else name
                if block:
                    if parsed:
                        return original(*args, **kwargs)
                    if not raw.get(label):
                        block(f'{module.__name__}.{name} ({label})')()
                    item = raw[label].pop(0)
                    if 'error' in item:
                        raise RuntimeError(item['error'])
                    return item['value']
                entries = (observed if parsed else raw).setdefault(label, [])
                try:
                    result = original(*args, **kwargs)
                except Exception as exc:
                    entries.append({'error': _error(exc)})
                    raise
                # get_stock_data can divide the downloaded frame in place.
                entries.append({'value': result.copy() if isinstance(result, pd.DataFrame) else result})
                return result

            replace(module, name, call)
            if alias:
                replace(fundamentals, alias, call)

        bind(market, 'get_stock_data', parsed=True)
        bind(fundamentals, 'fundamental_downloads', parsed=True)
        bind(sec, 'resolve_cik', parsed=True)
        bind(market, 'get_reporting_currency', parsed=True, alias='get_reporting_currency')
        bind(fundamentals, 'get_shares_outstanding', parsed=True)
        bind(market, 'get_scuttlebutt_info', parsed=True)
        replace(market, 'get_exchange_rate_to_usd', _fx_fetch(raw, block))
        bind(market, 'rl_download_stock_data')
        bind(market, 'rl_get_fast_info')
        bind(limiter, 'get_ticker_info', alias='get_ticker_info')
        bind(fundamentals, 'get_financial_statements')
        bind(fmp, '_rate_limited_get', key=lambda url: 'fmp:' + urlsplit(url).path.split('/')[-1])
        if block:
            replace(fmp, '_get_api_key', lambda: 'offline' if any(k.startswith('fmp:') for k in raw) else None)
        replace(yahoo, '_fetch_timeseries', _yahoo_fetch(raw, block))

        # Run SEC's real CIK resolver, companyfacts decoder and concept maps.
        sec_get = sec._rate_limited_get

        def edgar(url):
            directory = url.endswith('/company_tickers.json')
            store, key = (shared, 'company_tickers') if directory else (raw, 'companyfacts')
            if block:
                if directory and raw.get('directory_failed'):
                    return None
                if key not in store:
                    block('sec_edgar._rate_limited_get ' + key)()
                return json.dumps(store[key]).encode() if store[key] is not None else None
            data = sec_get(url)
            if directory and not data:
                raw['directory_failed'] = True
            store[key] = json.loads(data) if data else None
            return data

        replace(sec, '_rate_limited_get', edgar)
        yield


def _run(record, warehouse=None):
    captured = datetime.fromisoformat(record['captured_at'])

    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return captured.astimezone(tz) if tz else captured.replace(tzinfo=None)

    output = io.StringIO()
    errors = []

    def swallowed(*args, **kwargs):
        errors.append(_error(sys.exc_info()[1]))

    with patch.object(runner, 'datetime', Frozen), patch.object(yahoo, 'datetime', Frozen), \
            patch.object(traceback, 'print_exc', swallowed), redirect_stdout(output), redirect_stderr(io.StringIO()):
        try:
            result = runner.run_single_analysis(**record['args'], db_client=warehouse)
        except Exception as exc:
            return None, _error(exc)
    if result is not None:
        return result, None
    if errors:
        return None, errors[-1]
    reason = output.getvalue().rpartition('✗')[2].strip() if '✗' in output.getvalue() else ''
    return None, 'run_single_analysis returned None' + (f' ({reason})' if reason else '')


def capture(tickers, out, industry=(), country=()):
    with (ROOT / 'data/ticker_data_enhanced.csv').open(encoding='utf-8-sig') as file:
        metadata = {row['ticker']: row for row in csv.DictReader(file)}
    for field, overrides in [('industry', industry), ('country', country)]:
        for symbol, value in overrides:
            metadata.setdefault(symbol, {})[field] = value

    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise ValueError(f'Choose an empty capture folder ({out})')
    manifest = {'tickers': {}, 'failures': []}
    shared = {}
    with ExitStack() as stack:
        # Even with db_client=None, yfinance defaults to local SQLite caches.
        disabled = SimpleNamespace(lookup=lambda *_: None, store=lambda *_: None)
        for name in ('tz', 'cookie', 'isin'):
            stack.enter_context(patch.object(yf_cache, f'get_{name}_cache', lambda: disabled))
        stack.enter_context(patch.object(sec, '_ticker_map', None))
        stack.enter_context(patch.object(market, '_exchange_rate_cache', {}))
        stack.enter_context(patch.object(limiter, '_cache', {}))
        stack.enter_context(patch.object(limiter, '_ticker_cache', {}))
        for symbol in dict.fromkeys(tickers):
            now = datetime.now().astimezone()
            end = now.date().isoformat()
            record = {'captured_at': now.isoformat(), 'raw': {}, 'observed': {},
                      'args': dict(ticker=symbol, ticker_info=metadata.get(symbol, {}),
                                   start_date=price_history_start_date(end), end_date=end)}
            filename = f'{len(manifest["tickers"]):03}.json'
            manifest['tickers'][symbol] = filename
            try:
                with _sources(record, shared):
                    _, error = _run(record)
                _write(out / filename, record)
            except Exception as exc:
                error = _error(exc)
                manifest['tickers'][symbol] = None
            if error:
                manifest['failures'].append(dict(ticker=symbol, reason=error))
            print(symbol, error or 'captured', flush=True)
            _write(out / 'manifest.json', manifest)
        _write(out / 'shared.json', shared)
    return manifest


def _report(result):
    intel, metrics = result['intelligence_report'], result['all_metrics']
    valuation = intel.get('valuation') or {}
    composite = valuation.get('composite_range') or {}
    margin = intel.get('margin_of_safety') or {}
    qc = metrics.get('quality_capitulation') or {}
    norm = qc.get('normalisation') or {}
    balance = metrics['financial_statements']['balance_sheet']
    cash = _yearly_values(balance.get('cash_and_equivalents'))
    survival = {k: norm.get(k) for k in (
        'current_ebit', 'current_ebitda', 'normalized_ebitda', 'net_debt', 'debt_unknown',
        'net_debt_to_ebitda', 'net_debt_to_normalized_ebitda')}
    survival.update(interest_coverage=metrics.get('interest_coverage'),
                    free_cash_flow=metrics.get('free_cash_flow'),
                    cash_latest=cash[-1] if cash else balance.get('cash_on_hand'),
                    survival_factor=qc.get('survival_factor'))
    return dict(
        error=None, verdict=intel['verdict'], gates=intel['verdict_rationale']['gates'],
        thresholds=intel['verdict_rationale'].get('thresholds'),
        book_excluded=metrics.get('book_excluded', False),
        book_retention_reason=metrics.get('book_retention_reason'),
        average_free_cash_flow=metrics.get('average_free_cash_flow'),
        burns_cash=valuation.get('burns_cash', False),
        averaged_fcf=valuation.get('averaged_fcf', False),
        net_income_latest=metrics.get('net_income_latest'),
        country=result.get('country'), observed_income_years=metrics.get('observed_income_years'),
        return_screen=metrics.get('return_screen'), mean_equity=metrics.get('mean_equity'),
        litigation_skips=metrics.get('litigation_skips'),
        buy_survival=metrics.get('survival_checks'),
        survival_cap=intel['verdict_rationale'].get('survival_cap', False),
        research_cap=intel['verdict_rationale'].get('research_cap', False),
        normal_earnings=metrics.get('normal_earnings'), latest_common_income=metrics.get('latest_common_income'),
        one_off_gains=metrics.get('one_off_gains'),
        earnings_audit=metrics.get('earnings_audit'), normal_roe=metrics.get('normal_roe'),
        latest_roe=metrics.get('latest_roe'), scored_yield=metrics.get('earnings_yield'),
        normal_method=metrics.get('normal_earnings_method'), normal_years=metrics.get('normal_years'),
        latest_eps=metrics.get('latest_eps'), eps=metrics.get('eps'),
        component_scores={c['name']: c['weighted_score']
                          for c in intel.get('quality_breakdown', {}).get('components', [])},
        composite_score=metrics.get('composite_score'), roe=metrics.get('roe'),
        capitulation={k: qc.get(k) for k in ('qc_mechanical', 'qc_low', 'qc_high', 'qc_total',
                                             'qc_status', 'qc_band', 'survival_factor', 'legs')},
        margin_ratio=margin.get('ratio'), buy_below=margin.get('buy_below'),
        conservative=composite.get('conservative'), base=composite.get('base'),
        optimistic=composite.get('optimistic'),
        methods={v['method']: {k: v.get(k) for k in ('conservative', 'base', 'optimistic', 'confidence')}
                 for v in valuation.get('individual_valuations', [])},
        confidence=result['confidence'], valuation_confidence=valuation.get('confidence'),
        verdict_confidence=intel.get('confidence'), quality=intel.get('quality'),
        implied_annual_return=result.get('implied_annual_return'), survival=survival,
        missing_critical_rows=metrics.get('missing_critical_rows'),
        shares_outstanding=result['Shares Outstanding'], years_of_history=metrics['years_of_history'],
    )


class MemoryWarehouse:
    """One ticker per replay. No database sockets, credentials or side effects."""

    def __init__(self):
        self.rows = {}

    def seed_old(self, record):
        # The freeze recorded the actual pre-fix joined frames, including blank
        # cells and bogus debt. The old writer used calendar years, even for FLO.
        observed = record['observed']
        if not observed.get('get_reporting_currency'):
            return
        currency = observed['get_reporting_currency'][-1].get('value')
        frames = observed['fundamental_downloads'][0].get('value', {})
        for kind, key in [('income_statement', 'income_sheet_statements'),
                          ('balance_sheet', 'balance_sheet_statements'),
                          ('cash_flow', 'cash_flow_statements')]:
            if key not in frames:
                continue
            for date, col in frames[key].items():
                data = col.dropna().to_dict()
                if data:
                    self.rows[kind, date.year] = dict(fiscal_year=date.year, currency=currency,
                                                      source='yfinance', data=data)

    def get_financial_history(self, ticker, kind, currency):
        rows = [r for (stmt, _), r in self.rows.items() if stmt == kind]
        return history_from_rows(rows, currency)

    def save_financial_history(self, ticker, kind, statement, currency, source):
        saved = 0
        for row in statement_rows(statement, currency, source):
            key = kind, row['fiscal_year']
            if self.rows.get(key, {}).get('source') != HISTORY_SOURCE:
                self.rows[key] = row
                saved += 1
        return saved

    def save_price_history(self, *args):
        return True

    def get_qc_assessment(self, ticker):
        return None


@lru_cache(maxsize=1)
def _directory(path, mtime):
    return _read(path)


def _replay_one(job):
    folder, filename, mode, failure = job
    if filename is None:
        return dict(error=failure)
    try:
        with offline() as block:
            path = folder / 'shared.json'
            shared = _directory(path, path.stat().st_mtime_ns)
            record = _read(folder / filename)
            db = None if mode == 'none' else MemoryWarehouse()
            if mode == 'old':
                db.seed_old(record)
            if mode == 'new':
                # Populate via the real runner's save calls. Re-read all raw
                # inputs because individual recordings are consumed in order.
                with _sources(record, shared, block):
                    _, error = _run(record, db)
                if error:
                    return dict(error=error)
                record = _read(folder / filename)
            with _sources(record, shared, block):
                result, error = _run(record, db)
            return dict(error=error) if error else _report(result)
    except OfflineError:
        raise
    except Exception as exc:
        return dict(error=_error(exc))


def replay(folder, out, warehouse='none', workers=1):
    manifest = _read(folder / 'manifest.json')
    failures = {item['ticker']: item['reason'] for item in manifest['failures']}
    tickers = manifest['tickers']
    jobs = [(folder, f, warehouse, failures.get(t)) for t, f in tickers.items()]
    if workers == 1:
        rows = dict(zip(tickers, map(_replay_one, jobs)))
    else:
        # Source patches are process-global. Ordered map preserves the manifest
        # order even when large companyfacts files finish last.
        with ProcessPoolExecutor(max_workers=workers) as pool:
            rows = dict(zip(tickers, pool.map(_replay_one, jobs)))
    _write(out, rows)
    return rows


def _fields(value, path=''):
    if isinstance(value, dict) and value:
        for k, v in value.items():
            yield from _fields(v, f'{path}.{k}' if path else k)
    elif isinstance(value, list) and value:
        for i, v in enumerate(value):
            yield from _fields(v, f'{path}[{i}]')
    else:
        yield path, json.dumps(value, ensure_ascii=False)


def compare(a, b):
    before, after = [json.loads(p.read_text(encoding='utf-8')) for p in (a, b)]
    print('| Ticker | Field | Before | After |')
    print('|---|---|---|---|')
    for symbol in sorted(before.keys() | after.keys()):
        left, right = [dict(_fields(r[symbol])) if symbol in r else {} for r in (before, after)]
        for field in sorted(left.keys() | right.keys()):
            old, new = left.get(field, '(missing)'), right.get(field, '(missing)')
            if old != new:
                cells = [v.replace('|', r'\|').replace('\n', '<br>') for v in (symbol, field, old, new)]
                print('| ' + ' | '.join(cells) + ' |')


def _override(text):
    symbol, _, name = text.partition('=')
    if not symbol.strip() or not name.strip():
        raise argparse.ArgumentTypeError('Expected TICKER=NAME')
    return symbol.strip().upper(), name.strip()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    live = commands.add_parser('capture')
    live.set_defaults(action=capture)
    live.add_argument('tickers', nargs='+', type=str.upper)
    live.add_argument('--out', required=True, type=Path)
    for name in ('industry', 'country'):
        live.add_argument('--' + name, type=_override, action='append', default=[])
    frozen = commands.add_parser('replay')
    frozen.set_defaults(action=replay)
    frozen.add_argument('--in', dest='folder', type=Path, required=True)
    frozen.add_argument('--out', type=Path, required=True)
    frozen.add_argument('--warehouse', choices=['none', 'old', 'new'], default='none')
    frozen.add_argument('--workers', type=int, choices=[1, 2, 3, 4], default=1)
    diff = commands.add_parser('compare')
    diff.set_defaults(action=compare)
    diff.add_argument('a', type=Path)
    diff.add_argument('b', type=Path)
    args = vars(parser.parse_args(argv))
    return args.pop('action')(**args)


if __name__ == '__main__':
    main()
