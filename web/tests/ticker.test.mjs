import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { parseTicker } from '../src/lib/ticker.ts'

test('every stock in the universe is accepted unchanged, plain or encoded', () => {
  const csv = readFileSync(new URL('../../data/ticker_data_enhanced.csv', import.meta.url), 'utf-8')
  const tickers = csv.trim().split('\n').slice(1).map(line => line.split(',')[0])
  assert.ok(tickers.length > 7000 && tickers.includes('M&M.NS') && tickers.includes('BHARTIARTL.NS'))
  for (const ticker of tickers) {
    assert.equal(parseTicker(ticker), ticker)
    assert.equal(parseTicker(encodeURIComponent(ticker)), ticker)
  }
})

test('anything else is refused, never altered into another ticker', () => {
  assert.equal(parseTicker(' brk-b '), 'BRK-B')
  for (const bad of ['', ' ', 'AA PL', 'AAPL;ls', '../etc', '-rf', '%', 'A"B', 'A\nB', 'A'.repeat(16)]) {
    assert.equal(parseTicker(bad), null, bad)
  }
})
