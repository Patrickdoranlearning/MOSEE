import assert from 'node:assert/strict'
import test from 'node:test'
import { hideInsurerValue, insurerCaveat, isInsurer } from '../src/types/mosee.ts'

test('the caveat comes from the insurer method only', () => {
  const metrics = (method, caveat) => ({ valuation_range_details: { individual_valuations: [{ method, assumptions: { caveat } }] } })
  assert.equal(insurerCaveat(metrics('Insurer Book Value', 'not checked')), 'not checked')
  assert.equal(insurerCaveat(metrics('DCF', 'not checked')), null)
  for (const empty of [null, undefined, {}, { valuation_range_details: null }]) assert.equal(insurerCaveat(empty), null)
})

test('insurers are recognised by industry', () => {
  assert.equal(isInsurer('Insurance - Diversified'), true)
  assert.equal(isInsurer('Software - Application'), false)
  assert.equal(isInsurer(null), false)
})

test('lists never carry an insurer value or margin', () => {
  const row = { ticker: 'ACGL', industry: 'Insurance - Diversified', current_price: 101, margin_of_safety: 0.6, valuation_base: 97, valuation_conservative: 68 }
  assert.deepEqual(hideInsurerValue(row), { ...row, margin_of_safety: null, valuation_base: null, valuation_conservative: null })
  assert.equal('valuation_optimistic' in hideInsurerValue(row), false)
  const other = { ...row, industry: 'Software - Application' }
  assert.equal(hideInsurerValue(other), other)
})
