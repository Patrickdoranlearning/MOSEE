"""Shared warehouse row contract for PostgreSQL and offline replay."""

# Only statements produced by the fiscal-period-aware join are safe to reuse.
HISTORY_SOURCE = 'mosee-fiscal-join-v1'
_PERIOD_END = '__period_end'


def statement_rows(statement, currency, source):
    """Preserve the actual close inside the existing per-year JSON object."""
    for year in statement.get('years', []):
        data = {field: values[year] for field, values in statement['line_items'].items()
                if values.get(year) is not None}
        if not data:
            continue
        end = statement.get('period_ends', {}).get(year)
        if end:
            data[_PERIOD_END] = end
        yield dict(fiscal_year=int(year), data=data, currency=currency, source=source)


def history_from_rows(rows, reporting_currency):
    from MOSEE.data_retrieval.market_data import normalize_currency_code

    currency = normalize_currency_code(reporting_currency)
    ignored = {'old source': 0, 'currency mismatch': 0}
    items, ends, years = {}, {}, []
    for row in rows:
        if row.get('source') != HISTORY_SOURCE:
            ignored['old source'] += 1
            continue
        if not currency or normalize_currency_code(row.get('currency')) != currency:
            ignored['currency mismatch'] += 1
            continue
        year = str(row['fiscal_year'])
        years.append(year)
        for key, value in row['data'].items():
            if key == _PERIOD_END:
                ends[year] = value
            else:
                items.setdefault(key, {})[year] = value
    return dict(years=sorted(years), line_items=items, period_ends=ends, ignored=ignored)
