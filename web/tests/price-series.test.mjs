import assert from 'node:assert/strict'
import test from 'node:test'
import { lastMonths, thin, toPoints } from '../src/lib/price-series.ts'

test('days of the year become dates, oldest first, also in a leap year', () => {
  assert.deepEqual(toPoints([{ year: 2025, days: [2], closes: [11] }, { year: 2024, days: [1, 60, 366], closes: [8, 9, 10] }]), [
    { date: '2024-01-01', price: 8 }, { date: '2024-02-29', price: 9 }, { date: '2024-12-31', price: 10 }, { date: '2025-01-02', price: 11 },
  ])
})

test('a price that is missing or zero is left out', () => {
  assert.deepEqual(toPoints([{ year: 2025, days: [1, 2, 3], closes: [0, null, 5] }]), [{ date: '2025-01-03', price: 5 }])
})

test('a period counts back from the newest price', () => {
  const points = ['2025-02-27', '2025-02-28', '2025-03-15', '2025-03-31'].map(date => ({ date, price: 1 }))
  assert.deepEqual(lastMonths(points, 1).map(p => p.date), ['2025-02-28', '2025-03-15', '2025-03-31'])
  assert.equal(lastMonths(points, null).length, 4)
  assert.deepEqual(lastMonths([], 1), [])
})

test('monthly prices can be cut the same way', () => {
  const points = ['2024-02', '2024-03', '2025-03'].map(date => ({ date, price: 1 }))
  assert.deepEqual(lastMonths(points, 12).map(p => p.date), ['2024-03', '2025-03'])
})

test('thinning keeps the first and the newest price', () => {
  const points = Array.from({ length: 4001 }, (_, i) => ({ date: String(i), price: i + 1 }))
  const thinned = thin(points, 300)
  assert.ok(thinned.length <= 302)
  assert.equal(thinned[0], points[0])
  assert.equal(thinned.at(-1), points.at(-1))
  assert.equal(thin(points.slice(0, 250)).length, 250)
})

test('thinning keeps a one-day peak and a one-day low', () => {
  const points = Array.from({ length: 4001 }, (_, i) => ({ date: String(i), price: i === 1234 ? 150 : i === 2345 ? 20 : 100 }))
  const prices = thin(points, 400).map(p => p.price)
  assert.equal(Math.max(...prices), 150)
  assert.equal(Math.min(...prices), 20)
})
