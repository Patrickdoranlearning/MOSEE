import assert from 'node:assert/strict'
import test from 'node:test'
import { bestReturns, hundredBecomes } from '../src/lib/best-returns.ts'
import { OLD_RULES } from '../src/types/mosee.ts'

const CLEAR = { short_history: false, research_capped: false, survival_capped: false }
const stock = (ticker, implied_annual_return, over = {}) => ({
  ticker, implied_annual_return, verdict: 'HOLD', quality_grade: 'B', return_screen: CLEAR,
  valuation_conservative: 8, valuation_base: 30, margin_of_safety: 0.9, ...over,
})
const tickers = list => list.map(({ stock }) => stock.ticker)

test('20% a year is the floor, and the best return comes first', () => {
  const { proven } = bestReturns([stock('UNDER', 0.1999), stock('AT', 0.2), stock('BEST', 0.3), stock('NONE', null)])
  assert.deepEqual(tickers(proven), ['BEST', 'AT'])
})

test('an unproven return never sits with the proven ones, and says what is missing', () => {
  const { proven, unproven } = bestReturns([
    stock('TWO', 0.39, { return_screen: { ...CLEAR, survival_capped: true, short_history: true } }),
    stock('UNCHECKED', 0.25, { return_screen: null }),
    stock('GOOD', 0.21),
    stock('ONE', 0.22, { return_screen: { ...CLEAR, survival_capped: true } }),
  ])
  assert.deepEqual(tickers(proven), ['GOOD'])
  assert.deepEqual(tickers(unproven), ['UNCHECKED', 'ONE', 'TWO'])
  assert.deepEqual(unproven[2].doubts, ['survival not proven', 'short history'])
})

test('a stock MOSEE would sell, or has not rated under today\'s rules, is left out', () => {
  const left = ['REDUCE', 'SELL', 'AVOID', 'INSUFFICIENT DATA', OLD_RULES].map(verdict => stock(verdict, 0.3, { verdict }))
  const kept = ['STRONG BUY', 'BUY', 'ACCUMULATE', 'WATCHLIST', 'HOLD'].map(verdict => stock(verdict, 0.3, { verdict }))
  const { proven, unproven } = bestReturns([...left, ...kept])
  assert.deepEqual(new Set(tickers(proven)), new Set(kept.map(s => s.ticker)))
  assert.deepEqual(unproven, [])
})

test('the proven group needs grade C or better, the unproven group does not', () => {
  const grades = ['A+', 'A', 'B', 'C', 'D', 'F', null].map(grade => stock(String(grade), 0.3, { quality_grade: grade }))
  assert.deepEqual(new Set(tickers(bestReturns(grades).proven)), new Set(['A+', 'A', 'B', 'C']))
  assert.deepEqual(bestReturns(grades).unproven, [])
  const poor = stock('POOR', 0.3, { quality_grade: 'F', return_screen: null })
  assert.deepEqual(tickers(bestReturns([poor]).unproven), ['POOR'])
})

test('each group stops at the limit', () => {
  const many = Array.from({ length: 9 }, (_, i) => stock(`P${i}`, 0.2 + i / 100))
  assert.deepEqual(tickers(bestReturns(many, 2).proven), ['P8', 'P7'])
  assert.equal(bestReturns(many).proven.length, 6)
  const unchecked = many.map(s => ({ ...s, return_screen: null }))
  assert.deepEqual(tickers(bestReturns([...many, ...unchecked], 2).unproven), ['P8', 'P7'])
  assert.equal(bestReturns(unchecked).unproven.length, 6)
})

test('100 grows by the yearly return for 5 years', () => {
  assert.equal(hundredBecomes(0.2), 249)
  assert.equal(hundredBecomes(0.25), 305)
})
