import assert from 'node:assert/strict'
import test from 'node:test'
import { brokerPrice, mergePosition, paidLooksWrong, convert, toMajorUnits, valueHolding } from '../src/lib/holdings.ts'
import { datesDue, laterThisMonth, perMonth } from '../src/lib/recurring.ts'
import { formatMoney, formatWealthCurrency } from '../src/types/wealth-tree.ts'
import { readAmount } from '../src/lib/read-amount.ts'

const rates = new Map([['USD', 1], ['EUR', 1.25], ['GBP', 1.5]])
const shares = { ticker: 'VOD.L', quantity: 100, purchase_price: 1, current_value: null, currency: 'GBP' }

test('London pence become pounds', () => {
  assert.deepEqual(toMajorUnits(127.05, 'GBp'), { price: 1.2705, currency: 'GBP' })
  assert.deepEqual(toMajorUnits(109.5, 'GBP'), { price: 109.5, currency: 'GBP' })
  assert.deepEqual(toMajorUnits(776, 'KWF'), { price: 0.776, currency: 'KWD' })
})

test('a holding is worth price x shares in the own currency, and its gain ignores the exchange rate', () => {
  const { value, cost, gain } = valueHolding(shares, { price: 1.25, currency: 'GBP', day: '2026-12-24' }, rates, 'EUR')
  assert.equal(value, 150) // 125 pounds x 1.5 / 1.25
  assert.equal(cost, 120)
  assert.equal(gain, 0.25)
})

test('no price or no exchange rate is unknown, never zero or one to one', () => {
  assert.deepEqual(valueHolding(shares, undefined, rates, 'EUR'), { value: null, cost: 120, gain: null })
  const quote = { price: 1.25, currency: 'GBP', day: '2026-12-24' }
  assert.deepEqual(valueHolding(shares, quote, new Map([['USD', 1]]), 'EUR'), { value: null, cost: null, gain: 0.25 })
  assert.equal(convert(10, 'SEK', 'EUR', rates), null)
  assert.equal(convert(10, 'SEK', 'SEK', rates), 10)
})

test('no price paid: a value, but no gain', () => {
  const { value, gain } = valueHolding({ ...shares, purchase_price: null }, { price: 1, currency: 'GBP', day: '2026-12-24' }, rates, 'EUR')
  assert.equal(value, 120)
  assert.equal(gain, null)
})

test('something without a ticker keeps its typed value', () => {
  const home = { ticker: null, quantity: null, purchase_price: null, current_value: 5000, currency: null }
  assert.deepEqual(valueHolding(home, undefined, rates, 'EUR'), { value: 5000, cost: null, gain: null })
})

test('monthly repeats stay on their day and return to it after a short month', () => {
  assert.deepEqual(datesDue('2026-01-31', 'monthly', '2026-01-31', '2026-04-30'), ['2026-02-28', '2026-03-31', '2026-04-30'])
  assert.deepEqual(datesDue('2026-01-01', 'monthly', '2026-11-01', '2027-01-01'), ['2026-12-01', '2027-01-01'])
  assert.deepEqual(datesDue('2026-12-01', 'monthly', '2026-12-01', '2026-12-31'), [])
})

test('a payment of the 31st goes back to the 31st when its amount was changed in February', () => {
  assert.deepEqual(datesDue('2026-02-28', 'monthly', '2026-02-28', '2026-04-30', 31), ['2026-03-31', '2026-04-30'])
})

test('a payment still to come this month is not mistaken for last month\'s', () => {
  assert.equal(laterThisMonth('2026-01-30', '2026-11-30', '2026-12-27', 30), '2026-12-30')
  assert.equal(laterThisMonth('2026-01-31', '2026-05-31', '2026-06-29', 31), '2026-06-30')
  assert.equal(laterThisMonth('2026-01-01', '2026-12-01', '2026-12-27', 1), null)
  assert.equal(laterThisMonth('2027-02-10', '2027-02-10', '2026-12-27', 10), null)
})

test('weekly repeats do not move when the clocks change', () => {
  assert.deepEqual(datesDue('2026-03-20', 'weekly', '2026-03-20', '2026-04-05'), ['2026-03-27', '2026-04-03'])
  assert.deepEqual(datesDue('2026-10-23', 'biweekly', '2026-10-23', '2026-11-20'), ['2026-11-06', '2026-11-20'])
})

test('weekly pay is 52 weeks spread over 12 months', () => {
  assert.equal(perMonth(1200, 'weekly'), 5200)
  assert.equal(perMonth(1200, 'biweekly'), 2600)
  assert.equal(perMonth(1200, 'monthly'), 1200)
})

test('amounts show in the currency they are in', () => {
  assert.equal(formatWealthCurrency(12345, 'EUR'), '€12.3K')
  assert.equal(formatWealthCurrency(-50, 'GBP'), '-£50.00')
  assert.equal(formatMoney(1234.5, 'EUR'), '€1,234.50')
})

test('typed amounts: thousands and signs are read, anything doubtful is refused', () => {
  assert.equal(readAmount('1,234.50'), 1234.5)
  assert.equal(readAmount(' €2500 '), 2500)
  assert.equal(readAmount('1,234,567'), 1234567)
  for (const doubtful of ['', '12,50', '1.234,50', '-5', '1e5', 'abc', '1,23,456']) assert.equal(readAmount(doubtful), null, doubtful)
})

test('a broker file: pence become pounds, and what is there is replaced or added to', () => {
  assert.deepEqual(brokerPrice(72.5, 'GBX'), { price: 0.725, currency: 'GBP' })
  assert.deepEqual(brokerPrice(72.5, 'EUR'), { price: 72.5, currency: 'EUR' })
  const file = { quantity: 30, paid: 20, currency: 'EUR' }
  const there = { quantity: 10, paid: 40, currency: 'EUR' }
  assert.deepEqual(mergePosition(file, null, 'replace'), file)
  assert.deepEqual(mergePosition(file, there, 'replace'), file)
  assert.deepEqual(mergePosition({ ...file, paid: null }, there, 'replace'), { quantity: 30, paid: 40, currency: 'EUR' })
  assert.deepEqual(mergePosition(file, there, 'add'), { quantity: 40, paid: 25, currency: 'EUR' })
  assert.equal(mergePosition({ ...file, currency: 'USD' }, there, 'add').paid, null)
})

test('a price paid in the wrong unit is noticed', () => {
  const quote = { price: 0.8, currency: 'GBP', day: '2026-12-24' }
  assert.equal(paidLooksWrong({ quantity: 1, paid: 72.5, currency: 'GBP' }, quote), true)
  assert.equal(paidLooksWrong({ quantity: 1, paid: 0.7, currency: 'GBP' }, quote), false)
  assert.equal(paidLooksWrong({ quantity: 1, paid: 72.5, currency: 'EUR' }, quote), false)
})
