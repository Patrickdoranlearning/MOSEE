import assert from 'node:assert/strict'
import test from 'node:test'
import { fromColumns, toColumns, toTickerEntries } from '../src/lib/stock-list.ts'

const rows = [
  { ticker: 'AAPL', implied_annual_return: 0.14869999999999997, margin_of_safety: 0, has_margin_of_safety: false, return_screen: { short_history: false } },
  { ticker: '0001.HK', implied_annual_return: null, margin_of_safety: 1.0000000000000002, has_margin_of_safety: true, return_screen: null },
]

test('the list survives the trip to the browser with every figure exact', () => {
  assert.deepEqual(fromColumns(JSON.parse(JSON.stringify(toColumns(rows)))), rows)
})

test('an empty list stays empty', () => {
  assert.deepEqual(fromColumns(JSON.parse(JSON.stringify(toColumns([])))), [])
})

test('a stock MOSEE has not analysed never gains a rating or a price', () => {
  const [stock] = toTickerEntries({ analysed: [], pending: [{ ticker: 'NEW', company_name: 'New Co', industry: null, country: null, cap_size: null }] })
  assert.equal(stock.analyzed, false)
  for (const field of ['verdict', 'current_price', 'margin_of_safety', 'quality_grade', 'mosee_score']) assert.equal(stock[field], null, field)
})
