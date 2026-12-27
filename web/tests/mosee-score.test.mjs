import assert from 'node:assert/strict'
import test from 'node:test'
import { buyPriceBasis, compareValuation, formatMosee, moseeColor, moseeParts, OLD_RULES, plainMoseeText, rescaleMosee, withMosee } from '../src/types/mosee.ts'

const stock = (over = {}) => ({ industry: 'Airlines', verdict: 'HOLD', current_price: 100, valuation_base: 100, valuation_conservative: 50, ...over })
const near = (actual, expected) => assert.ok(Math.abs(actual - expected) < 1e-9, `${actual} is not ${expected}`)

test('1 is priced correctly: worth its price, at 15 times earnings', () => {
  const parts = moseeParts(stock(), 1 / 15)
  for (const part of ['score', 'safety', 'earnings']) near(parts[part], 1)
})

test('half the price is double the score, and a tenth is ten times', () => {
  // At a lower price the same earnings are a bigger share of it.
  for (const times of [2, 10]) near(moseeParts(stock({ current_price: 100 / times }), times / 15).score, times)
})

test('both halves count', () => {
  near(moseeParts(stock({ valuation_base: 400 }), 1 / 15).score, 2)
  near(moseeParts(stock(), 4 / 15).score, 2)
})

test('the cautious score is the engine\'s own check on the new scale', () => {
  const [ee, mos] = [0.08, 100 / 50]
  near(moseeParts(stock(), ee).cautious, rescaleMosee(ee / mos))
  assert.equal(formatMosee(rescaleMosee(0.05)), '0.87')
})

test('no score without a value MOSEE stands behind and real earnings', () => {
  for (const earnings of [0, -0.2, null, undefined, NaN, Infinity, '0.1']) assert.equal(moseeParts(stock(), earnings), null, String(earnings))
  for (const over of [
    { current_price: null }, { current_price: 0 }, { valuation_base: null }, { valuation_base: -5 },
    { industry: 'Insurance - Diversified' }, { verdict: OLD_RULES }, { verdict: 'INSUFFICIENT DATA' },
  ]) assert.equal(moseeParts(stock(over), 0.1), null, JSON.stringify(over))
  assert.equal(moseeParts(stock({ valuation_conservative: null }), 0.1).cautious, null)
  for (const raw of [null, 0, -1, NaN]) assert.equal(rescaleMosee(raw), null)
})

test('stored notes move to the new scale and quote the score on the page', () => {
  assert.equal(plainMoseeText('MOSEE score 0.030 < 0.05 threshold — poor earnings power'), 'Cautious MOSEE 0.67 is below the 0.87 needed — poor earnings power')
  assert.equal(plainMoseeText('MOSEE 0.072 >= 0.05, payback 9.0 yrs <= 50', 1.04), 'Cautious MOSEE 1.04 meets the 0.87 needed, payback 9.0 yrs <= 50')
  assert.equal(plainMoseeText('Negative average earnings; MOSEE score 0.030 < 0.05 threshold'), 'Negative average earnings; cautious MOSEE 0.67 is below the 0.87 needed')
  assert.equal(plainMoseeText('Excellent MOSEE score (0.150) - strong value and earnings'), 'Excellent cautious MOSEE (1.50) - strong value and earnings')
  for (const same of ['MOSEE score not tested: no cautious value', 'Strong ROE of 0.25']) assert.equal(plainMoseeText(same), same)
})

test('a row gains its score and keeps everything else, stored row untouched', () => {
  const row = {
    ...stock(), strengths: ['Good MOSEE score (0.120)'], concerns: [], pad_mosee: 0.1,
    all_metrics: { earnings_equity: 0.24, roe: 0.2, verdict_rationale: { summary: 'HOLD', thresholds: { mosee_min: 0.05 }, gates: [{ gate: 'Earnings Power', passed: true, detail: 'MOSEE 0.120 >= 0.05' }] } },
  }
  const before = structuredClone(row)
  const result = withMosee(row)
  assert.deepEqual(row, before)
  near(result.mosee_score, Math.sqrt(3.6))
  assert.equal(result.all_metrics.roe, 0.2)
  assert.equal(result.all_metrics.verdict_rationale.gates[0].detail, 'Cautious MOSEE 1.34 meets the 0.87 needed')
  assert.equal(result.strengths[0], 'Good cautious MOSEE (1.34)')
  // A list row carries the earnings figure on its own, and does not pass it on.
  const listed = withMosee({ ...stock(), earnings_equity: 1 / 15 })
  near(listed.mosee_score, 1)
  assert.equal('earnings_equity' in listed, false)
})

test('a rating under the 50c buy price quotes the score on the page, not the cautious one', () => {
  const gates = [{ gate: 'Earnings Power', passed: true, detail: 'MOSEE 0.240 >= 0.05' }]
  const rated = thresholds => withMosee({
    ...stock(), strengths: ['Excellent MOSEE score (0.240)'],
    all_metrics: { earnings_equity: 0.24, verdict_rationale: { summary: '', gates, thresholds } },
  })
  const now = rated({ mosee_min: 0.05, buy_price_fraction: 0.5 })
  assert.equal(now.all_metrics.verdict_rationale.gates[0].detail, 'MOSEE score 1.90 meets the 0.87 needed')
  assert.equal(now.strengths[0], 'Excellent MOSEE score (1.90)')
  assert.equal(formatMosee(now.mosee_score), '1.90')
  assert.equal(rated({ mosee_min: 0.05, mos_required: 0.7 }).strengths[0], 'Excellent cautious MOSEE (1.34)')
  // Home cards carry no rating reasons, only the flag.
  const card = half_value => withMosee({ ...stock(), earnings_equity: 0.24, half_value, strengths: ['Good MOSEE score (0.240)'] })
  assert.deepEqual([card(true).strengths[0], card(false).strengths[0]], ['Good MOSEE score (1.90)', 'Good cautious MOSEE (1.34)'])
  assert.equal('half_value' in card(true), false)
})

test('a stock with no score shows none anywhere: not by method, not in its notes', () => {
  const row = { ...stock({ verdict: 'INSUFFICIENT DATA' }), pad_mosee: 0.1, dcf_mosee: 0.2, book_mosee: null, strengths: ['Good MOSEE score (0.120)', 'Strong ROE'], concerns: ['Low MOSEE score (0.010) - poor'], all_metrics: { earnings_equity: 0.1 } }
  const result = withMosee(row)
  for (const field of ['mosee_score', 'pad_mosee', 'dcf_mosee', 'book_mosee']) assert.equal(result[field], null, field)
  assert.deepEqual([result.strengths, result.concerns], [['Strong ROE'], []])
})

test('a near miss is never explained as 0.87 being below 0.87', () => {
  assert.equal(plainMoseeText('MOSEE score 0.050 < 0.05 threshold', rescaleMosee(0.04995)), 'Cautious MOSEE is just below the 0.87 needed')
})

test('green needs a score of 1 and nothing warning against the stock', () => {
  assert.match(moseeColor(2, 'HOLD', 'B'), /green/)
  for (const [verdict, grade] of [['SELL', 'A'], ['WATCHLIST', 'A'], ['HOLD', 'F']]) assert.doesNotMatch(moseeColor(12, verdict, grade), /green/)
  assert.doesNotMatch(moseeColor(0.9, 'HOLD', 'A'), /green/)
})

test('stocks with no score sort last both ways', () => {
  for (const direction of ['asc', 'desc']) assert.equal([null, 2, 0.5].sort((a, b) => compareValuation(a, b, direction)).at(-1), null)
})

test('the buy price says which limit set it, and older ratings keep theirs', () => {
  const thresholds = { buy_price_fraction: 0.5, max_buy_over_cautious: 1.5 }
  // Rounded for storage, 60 and 20 no longer show which limit was lower. The saved answer does.
  const basis = saved => buyPriceBasis({ valuation_base: 60, valuation_conservative: 20 }, { summary: '', gates: [], thresholds, ...saved })
  assert.equal(basis({ buy_price_basis: 'cautious' }), '1.5 times the cautious value ($20.00)')
  assert.equal(basis({ buy_price_basis: 'middle' }), 'Half the middle value ($60.00)')
  assert.equal(basis({ thresholds: { buy_price_fraction: 0.5 } }), 'Half the middle value ($60.00)')
})
