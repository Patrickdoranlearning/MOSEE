import assert from 'node:assert/strict'
import test from 'node:test'
import { searchStocks, searchStocksAndIndustries } from '../src/lib/search.ts'

const stocks = [
  { ticker: 'BOURSA.KW', company_name: 'Boursa Kuwait Securities Company K.P.S.C.' },
  { ticker: 'BRKR', company_name: 'Bruker Corporation' },
  { ticker: 'BRK-B', company_name: 'Berkshire Hathaway Inc.' },
  { ticker: 'NOVT', company_name: 'Novanta Inc.' },
  { ticker: 'NOV', company_name: 'NOV Inc.' },
  { ticker: 'NVO', company_name: 'Novo Nordisk A/S' },
  { ticker: 'NVS', company_name: 'Novartis AG' },
  { ticker: 'NESN.SW', company_name: 'Nestlé S.A.' },
  { ticker: 'MCD', company_name: "McDonald's Corporation" },
  { ticker: 'S68.SI', company_name: null },
]
const find = text => searchStocks(stocks, text).map(s => s.ticker)

test('a company is found by its name, part of it, or a word inside it', () => {
  assert.deepEqual(find('berkshire'), ['BRK-B'])
  assert.deepEqual(find('berk'), ['BRK-B'])
  assert.deepEqual(find('hathaway'), ['BRK-B'])
  assert.deepEqual(find('novartis'), ['NVS'])
})

test('small typos are forgiven, short words are not guessed at', () => {
  assert.deepEqual(find('novatis'), ['NVS'])
  assert.deepEqual(find('berkshir hathway'), ['BRK-B'])
  assert.deepEqual(find('nvx'), [])
})

test('an exact ticker comes first, with or without its exchange or dash', () => {
  assert.equal(find('nov')[0], 'NOV')
  assert.equal(find('nesn')[0], 'NESN.SW')
  assert.equal(find('brk b')[0], 'BRK-B')
  assert.equal(find('BRK.B')[0], 'BRK-B')
})

test('accents and apostrophes do not matter', () => {
  assert.deepEqual(find('nestle'), ['NESN.SW'])
  assert.deepEqual(find('mcdonalds'), ['MCD'])
})

test('an empty search keeps every stock in order; a nameless stock is safe', () => {
  assert.equal(searchStocks(stocks, '  ').length, stocks.length)
  assert.deepEqual(find('s68'), ['S68.SI'])
  assert.deepEqual(find('zzzzzzz'), [])
  assert.deepEqual(find('...'), [])
})

test('table search lists name matches before industry matches', () => {
  const rows = [
    { ticker: 'NOV', company_name: 'NOV Inc.', industry: 'Oil & Gas Equipment' },
    { ticker: 'OIL', company_name: 'Oil Corp', industry: 'Energy' },
  ]
  assert.deepEqual(searchStocksAndIndustries(rows, 'oil').map(s => s.ticker), ['OIL', 'NOV'])
  assert.deepEqual(searchStocksAndIndustries(rows, 'oil & gas').map(s => s.ticker), ['NOV'])
  assert.equal(searchStocksAndIndustries(rows, '').length, 2)
})
