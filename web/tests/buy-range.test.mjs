import assert from 'node:assert/strict'
import test from 'node:test'
import { buyRange, costColor, costPerOne, fallNeeded, formatCost } from '../src/lib/buy-range.ts'
import { OLD_RULES } from '../src/types/mosee.ts'

const stock = over => ({
  industry: 'Drugs', verdict: 'HOLD', quality_grade: 'B', current_price: 146.72, valuation_base: 149.23, valuation_conservative: 51.8, buy_below_price: 74.61, ...over,
})
const NOW = { thresholds: { buy_price_fraction: 0.5, deep_discount_fraction: 0.35 } }
const BEFORE = { thresholds: { buy_mos: 0.7, strong_buy_mos: 0.5 } }
const near = (got, want) => assert.ok(Math.abs(got - want) < 0.01, `${got} is not ${want}`)

test('the cost is the price for each 1 of middle value', () => {
  near(costPerOne(stock()), 0.983)
  assert.equal(formatCost(costPerOne(stock())), '98.4c')
  assert.equal(formatCost(2.8325), '€2.84')
  assert.equal(formatCost(null), '—')
})

test('just over the 50c limit never reads as 50c', () => {
  assert.equal(formatCost(0.5), '50.0c')
  assert.equal(formatCost(0.5001), '50.1c')
})

test('no cost where MOSEE does not stand behind a value', () => {
  for (const over of [{ verdict: OLD_RULES }, { verdict: 'INSUFFICIENT DATA' }, { industry: 'Insurance - Life' },
    { valuation_base: null }, { valuation_base: -5 }, { current_price: null }, { current_price: NaN }]) {
    assert.equal(costPerOne(stock(over)), null, JSON.stringify(over))
  }
})

test('the buy range uses the limits its own rating was made with', () => {
  const now = buyRange(stock(), NOW)
  near(now.strong, 52.23)
  near(now.top, 74.61)
  const before = buyRange(stock({ buy_below_price: 36.26 }), BEFORE)
  near(before.strong, 25.9)
  near(before.top, 36.26)
})

test('a strong buy price never passes the buy price', () => {
  assert.deepEqual(buyRange(stock({ buy_below_price: 40 }), NOW), { strong: 40, top: 40 })
})

test('no buy range without a buy price or limits', () => {
  assert.equal(buyRange(stock({ buy_below_price: null }), NOW), null)
  assert.equal(buyRange(stock(), undefined), null)
  assert.equal(buyRange(stock(), { thresholds: {} }), null)
})

test('the fall needed stops at the buy range', () => {
  assert.equal(fallNeeded(100, 75), 25)
  assert.equal(fallNeeded(70, 75), 0)
  assert.equal(fallNeeded(null, 75), null)
})

test('green is only for a price at or below the buy price', () => {
  assert.match(costColor(stock({ current_price: 74 })), /green/)
  assert.doesNotMatch(costColor(stock({ current_price: 74, buy_below_price: 60 })), /green|orange/)
  assert.match(costColor(stock({ current_price: 160 })), /orange/)
  for (const warned of [{ quality_grade: 'F' }, { verdict: 'SELL' }]) assert.doesNotMatch(costColor(stock({ current_price: 1, ...warned })), /green/)
})

test('a value saved too coarsely gives no cost and no range', () => {
  assert.equal(costPerOne(stock({ current_price: 0.01, valuation_base: 0.02 })), null)
  assert.equal(buyRange(stock({ valuation_base: 0.02, buy_below_price: 0.01 }), NOW), null)
})

test('the fall is not rounded up by a computer error', () => {
  assert.equal(fallNeeded(100, 70), 30)
  assert.equal(fallNeeded(100, 69.9), 31)
})
