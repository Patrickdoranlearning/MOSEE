import assert from 'node:assert/strict'
import test from 'node:test'
import { compareValuation, formatMoS, formatValuation, hideOldRating, meetsDoubler, meetsMinimumReturn, OLD_RULES } from '../src/types/mosee.ts'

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

test('both return screens require valued stocks with each research and survival check cleared', () => {
  const clean = { short_history: false, research_capped: false, survival_capped: false }
  const row = {
    return_screen: clean, implied_annual_return: 0.1487, confidence_score: 50,
    valuation_confidence: 'MEDIUM', margin_of_safety: 1, valuation_base: 120, valuation_conservative: 100,
  }
  for (const screen of [meetsDoubler, s => meetsMinimumReturn(s, 0.1487)]) {
    assert.equal(screen(row), true)
    for (const flag of Object.keys(clean)) {
      assert.equal(screen({ ...row, return_screen: { ...clean, [flag]: true } }), false, flag)
    }
    for (const field of ['return_screen', 'valuation_base', 'valuation_conservative', 'margin_of_safety', 'implied_annual_return']) {
      assert.equal(screen({ ...row, [field]: null }), false, field)
    }
    assert.equal(screen({ ...row, implied_annual_return: 0.1486 }), false)
  }
  assert.equal(meetsDoubler({ ...row, confidence_score: 49 }), false)
  assert.equal(meetsDoubler({ ...row, valuation_confidence: 'LOW' }), false)
  assert.equal(meetsDoubler({ ...row, margin_of_safety: 1.01 }), false)
})

test('a rating from the old rules loses every piece of advice and keeps its figures', () => {
  const stored = {
    ticker: 'OLD', verdict: 'STRONG BUY', old_rules: true, current_price: 10,
    has_margin_of_safety: true, buy_below_price: 12, perspectives: [{ verdict: 'BUY' }],
    strengths: ['Trading with margin of safety'], concerns: ['High debt'],
    action_items: ['Consider buying'],
    all_metrics: { verdict_rationale: {}, recommendation_text: 'Buy', revenue: 5 },
  }
  const shown = hideOldRating(stored)
  assert.equal(shown.verdict, OLD_RULES)
  assert.equal(shown.has_margin_of_safety, false)
  assert.equal(shown.buy_below_price, null)
  for (const list of ['perspectives', 'strengths', 'concerns']) assert.deepEqual(shown[list], [], list)
  assert.match(shown.action_items[0], /Do not act/)
  assert.deepEqual(shown.all_metrics, { revenue: 5 })
  assert.equal(shown.current_price, 10)
  assert.equal(stored.verdict, 'STRONG BUY')
})

test('a current rating is left alone, and list rows gain no extra fields', () => {
  assert.deepEqual(hideOldRating({ verdict: 'BUY', old_rules: false, buy_below_price: 12 }), { verdict: 'BUY', buy_below_price: 12 })
  assert.deepEqual(hideOldRating({ verdict: OLD_RULES, current_price: 1 }), { verdict: OLD_RULES, current_price: 1 })
})
