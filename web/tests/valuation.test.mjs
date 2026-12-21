import assert from 'node:assert/strict'
import test from 'node:test'
import { compareValuation, formatMoS, formatValuation } from '../src/types/mosee.ts'

test('unvalued stocks sort after every observed value in either direction', () => {
  const values = [null, 10001, 0, null, -2]
  assert.deepEqual([...values].sort((a, b) => compareValuation(a, b, 'asc')), [-2, 0, 10001, null, null])
  assert.deepEqual([...values].sort((a, b) => compareValuation(a, b, 'desc')), [10001, 0, -2, null, null])
})

test('missing valuation and margin are distinct from real zeros', () => {
  assert.equal(formatMoS(null), '—')
  assert.equal(formatMoS(0), '0%')
  assert.equal(formatValuation(null), 'Not valued')
  assert.equal(formatValuation(0), '$0.00')
})
