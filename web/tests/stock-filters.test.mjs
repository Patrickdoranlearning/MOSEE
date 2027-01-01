import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { activeQuick, applyFilters, CHOICES, extraFields, GRADE_STEPS, isFiltered, NO_FILTERS, NUMBER_LIMITS, optionsFor, QUICK, readFilters, sortFor, STEPS, writeFilters } from '../src/lib/stock-filters.ts'
import { bestFirst, sortStocks } from '../src/lib/stock-sort.ts'
import { sectorOf, UNKNOWN } from '../src/lib/sectors.ts'
import { toTickerEntries } from '../src/lib/stock-list.ts'

const CLEAR = { short_history: false, research_capped: false, survival_capped: false }
const stock = (ticker, over = {}) => ({
  ticker, company_name: ticker, industry: 'Airlines', country: 'Ireland', cap_size: 'medium', analyzed: true,
  verdict: 'HOLD', quality_grade: 'B', quality_score: 60, current_price: 10, mosee_score: 1, margin_of_safety: 1.2,
  has_margin_of_safety: false, buy_below_price: 5, valuation_conservative: 8, valuation_base: 12, valuation_confidence: 'HIGH',
  confidence_score: 80, confidence_level: 'HIGH', implied_annual_return: 0.1, return_screen: CLEAR, analysis_date: '2026-12-26',
  qc_status: null, qc_low: null, qc_mechanical: null, qc_total: null, qc_band: null, qc_drawdown: null, qc_statement_years: null, ...over,
})
const filters = (over = {}) => ({ ...NO_FILTERS, ...over })
const tickers = (stocks, over) => applyFilters(stocks, filters(over)).matches.map(s => s.ticker)

test('limits include their own edge, and a missing figure never passes', () => {
  const stocks = [stock('AT', { mosee_score: 1.5 }), stock('UNDER', { mosee_score: 1.49 }), stock('NONE', { mosee_score: null })]
  assert.deepEqual(tickers(stocks, { mosee: 1.5 }), ['AT'])
  assert.deepEqual(tickers([stock('AT', { valuation_base: 20 }), stock('OVER', { valuation_base: 19.9 }), stock('NEG', { valuation_base: -1 }), stock('NONE', { valuation_base: null })], { mos: 50 }), ['AT'])
  assert.deepEqual(tickers([stock('NONE', { confidence_score: null }), stock('AT', { confidence_score: 50 })], { confidence: 50 }), ['AT'])
})

test('a grade means that grade or better', () => {
  const stocks = ['A+', 'A', 'B', 'C', 'F', null].map(grade => stock(String(grade), { quality_grade: grade }))
  assert.deepEqual(tickers(stocks, { grade: 'B' }), ['A+', 'A', 'B'])
})

test('choices in one filter add up, and separate filters narrow', () => {
  const stocks = [stock('IE'), stock('UK', { country: 'United Kingdom' }), stock('US', { country: 'United States' }), stock('UKBANK', { country: 'United Kingdom', industry: 'Banks - Regional' })]
  assert.deepEqual(tickers(stocks, { country: ['Ireland', 'United Kingdom'] }), ['IE', 'UK', 'UKBANK'])
  assert.deepEqual(tickers(stocks, { country: ['Ireland', 'United Kingdom'], sector: ['Banks'] }), ['UKBANK'])
})

test('a return limit holds back unproven stocks, says why, and can show them', () => {
  const high = { implied_annual_return: 0.25 }
  const stocks = [
    stock('GOOD', high), stock('LOW'),
    stock('YOUNG', { ...high, return_screen: { ...CLEAR, short_history: true, survival_capped: true } }),
    stock('OLD', { ...high, return_screen: null }), stock('ELSEWHERE', { ...high, return_screen: null, country: 'Japan' }),
  ]
  const passed = applyFilters(stocks, filters({ returns: 20, country: ['Ireland'] }))
  assert.deepEqual(passed.matches.map(s => s.ticker), ['GOOD'])
  assert.equal(passed.checks.other, 2)
  assert.deepEqual(Object.fromEntries(passed.checks.reasons), { 'survival not proven': 1, 'short history': 1, 'not checked': 1 })
  const held = applyFilters(stocks, filters({ returns: 20, country: ['Ireland'], held: true }))
  assert.deepEqual(held.matches.map(s => s.ticker), ['YOUNG', 'OLD'])
  assert.equal(held.checks.other, 1)
  assert.deepEqual(held.checks.reasons, passed.checks.reasons)
  assert.equal(applyFilters(stocks, filters({ mosee: 1 })).checks, null)
})

test('an address gives back exactly the filters written to it', () => {
  const all = filters({
    q: 'a & b', screen: 'doubler', mosee: 1.5, grade: 'A+', returns: 14.87, confidence: 50, mos: 70, status: 'analyzed', held: true,
    rating: ['STRONG BUY'], country: ['Ireland', 'Japan'], sector: ['Banks'], industry: ['Furnishings, Fixtures & Appliances', 'Oil & Gas E&P'], size: ['Micro'],
  })
  const params = new URLSearchParams('page=3&sort=mosee.desc')
  writeFilters(params, all)
  assert.deepEqual(readFilters(new URLSearchParams(params.toString())), all)
  assert.equal(params.get('sort'), 'mosee.desc')
  writeFilters(params, NO_FILTERS)
  assert.equal(params.toString(), 'page=3&sort=mosee.desc')
})

test('nonsense in an address is ignored', () => {
  const read = text => readFilters(new URLSearchParams(text))
  for (const text of ['mosee=abc', 'mosee=-1', 'mosee=Infinity', 'returns=', 'grade=Z', 'grade=F', 'screen=x', 'status=x', 'held=1', 'country=']) {
    assert.deepEqual(read(text), NO_FILTERS, text)
    assert.equal(isFiltered(read(text)), false, text)
  }
})

test('a stock with no rating has no figures to pass, and is still found by country', () => {
  const list = toTickerEntries({ analysed: [stock('DONE')], pending: [{ ticker: 'NEW', company_name: 'New', industry: 'NaN', country: 'Ireland', cap_size: null }] })
  assert.deepEqual(tickers(list, { country: ['Ireland'] }), ['DONE', 'NEW'])
  assert.deepEqual(tickers(list, { status: 'unanalyzed' }), ['NEW'])
  assert.deepEqual(tickers(list, { industry: [UNKNOWN] }), ['NEW'])
  for (const limit of [{ mosee: 0.5 }, { grade: 'D' }, { returns: 5 }, { confidence: 50 }, { mos: 200 }]) assert.deepEqual(tickers(list, limit), ['DONE'], JSON.stringify(limit))
})

test('one-tap buttons are recognised from their limits, whatever the country', () => {
  for (const quick of QUICK) assert.equal(activeQuick(filters({ ...quick.limits, country: ['Japan'] }))?.key, quick.key)
  assert.equal(activeQuick(NO_FILTERS), undefined)
  assert.equal(activeQuick(filters({ ...QUICK[0].limits, confidence: 50 })), undefined)
})

test('one-tap buttons keep the limits Patrick agreed', () => {
  const stocks = [
    stock('B15', { mosee_score: 1.5, quality_grade: 'B' }), stock('B149', { mosee_score: 1.49, quality_grade: 'B' }),
    stock('C2', { mosee_score: 2, quality_grade: 'C' }), stock('C199', { mosee_score: 1.99, quality_grade: 'C' }), stock('D9', { mosee_score: 9, quality_grade: 'D' }),
    stock('R20', { implied_annual_return: 0.2, mosee_score: null }), stock('R19', { implied_annual_return: 0.199, mosee_score: null }),
    stock('QC', { mosee_score: null, qc_status: 'scored', qc_low: 45, qc_drawdown: 0.3 }), stock('QC44', { mosee_score: null, qc_status: 'scored', qc_low: 44, qc_drawdown: 0.5 }),
  ]
  const found = Object.fromEntries(QUICK.map(({ key, limits }) => [key, tickers(stocks, limits)]))
  assert.deepEqual(found, { 'good-cheap': ['B15'], 'two-for-one': ['C2'], twenty: ['R20'], doubler: [], fallen: ['QC'] })
})

test('narrowing a one-tap search keeps its order, and its columns go when it does', () => {
  const by = over => sortFor(filters(over))
  assert.deepEqual([by({ screen: 'capitulation', grade: 'C' }), by({ returns: 20, mosee: 1 }), by({ screen: 'doubler' }), by({ mosee: 2, grade: 'C' }), by({ grade: 'B' })],
    ['qc_low', 'implied_return', 'implied_return', 'mosee', null])
  assert.deepEqual(extraFields(filters({ screen: 'capitulation' })), ['qc_low', 'qc_drawdown'])
  assert.deepEqual(extraFields(NO_FILTERS), [])
})

test('a return only unproven stocks reach is counted, so it can still be chosen', () => {
  const { counts } = applyFilters([stock('YOUNG', { implied_annual_return: 0.25, return_screen: { ...CLEAR, short_history: true } })], NO_FILTERS)
  assert.equal(counts.returns, undefined)
  assert.equal(counts.returnsOther.get('20'), 1)
  assert.equal(counts.quickHeld.get('twenty'), 1)
})

test('buy ratings stay listed when nothing has them', () => {
  assert.deepEqual(optionsFor([stock('A', { verdict: 'SELL' }), stock('B')], 'rating'), ['STRONG BUY', 'BUY', 'ACCUMULATE', 'HOLD', 'SELL'])
})

test('sizes and grades sort in their own order, with missing ones last both ways', () => {
  const sizes = [stock('S', { cap_size: 'extra_small' }), stock('N', { cap_size: null }), stock('XL', { cap_size: 'extra_large' }), stock('M', { cap_size: 'mega' })]
  assert.deepEqual(sortStocks(sizes, bestFirst('cap_size')).map(s => s.ticker), ['M', 'XL', 'S', 'N'])
  assert.deepEqual(sortStocks(sizes, { field: 'cap_size', direction: 'desc' }).map(s => s.ticker), ['S', 'XL', 'M', 'N'])
  const grades = ['F', null, 'A', 'A+'].map(grade => stock(String(grade), { quality_grade: grade }))
  assert.deepEqual(sortStocks(grades, bestFirst('quality')).map(s => s.ticker), ['A+', 'A', 'F', 'null'])
})

test('every industry in the universe has a sector', () => {
  const file = readFileSync(new URL('../../data/ticker_data_enhanced.csv', import.meta.url), 'utf-8')
  const industries = new Set(file.trim().split('\n').slice(1).map(line => line.match(/("[^"]*"|[^,]*)(,|$)/g)?.[3]?.replace(/,$/, '').replaceAll('"', '')))
  const missing = [...industries].filter(name => name && name !== 'NaN' && name !== 'N/A' && sectorOf(name) === UNKNOWN)
  assert.deepEqual(missing, [])
  assert.ok(industries.size > 100)
})

// The counts come from one clever pass, so check them against choosing each option in turn.
test('every count is what choosing that option gives', () => {
  let seed = 7
  const pick = list => list[(seed = (seed * 48271) % 2147483647) % list.length]
  const stocks = Array.from({ length: 400 }, (_, i) => stock(`T${i}`, {
    country: pick(['Ireland', 'Japan', null]), industry: pick(['Airlines', 'Gold', 'Banks - Regional', 'NaN']), cap_size: pick(['mega', 'extra_small', 'micro', null]),
    verdict: pick(['HOLD', 'SELL', 'BUY']), quality_grade: pick(['A', 'B', 'C', 'F']), mosee_score: pick([null, 0.6, 1, 1.5, 2, 4]),
    margin_of_safety: pick([null, 0.5, 0.7, 1, 3]), confidence_score: pick([40, 50, 75, 95]), implied_annual_return: pick([null, 0.05, 0.1487, 0.2, 0.3]),
    return_screen: pick([CLEAR, CLEAR, null, { ...CLEAR, short_history: true }]), analyzed: pick([true, true, false]),
    qc_status: pick(['scored', 'excluded']), qc_low: pick([44, 45, 80]), qc_drawdown: pick([0.2, 0.3, 0.85, 0.9]), qc_statement_years: pick([null, 5, 6]),
  }))
  const size = over => applyFilters(stocks, over).matches.length
  for (const base of [
    {}, { mosee: 1 }, { returns: 10 }, { returns: 10, held: true }, { screen: 'doubler' }, { screen: 'doubler', held: true }, { screen: 'capitulation', grade: 'C' },
    { country: ['Ireland'], returns: 20 }, { country: ['Ireland', 'Unknown'], sector: ['Banks'], confidence: 50 }, { status: 'analyzed', grade: 'B', mos: 100, rating: ['HOLD'] }, { q: 'T1', returns: 5, grade: 'C' },
  ].map(filters)) {
    const { counts, checks } = applyFilters(stocks, base)
    const count = (name, option) => counts[name]?.get(String(option)) ?? 0
    const same = (name, option, over) => assert.equal(count(name, option), size({ ...base, ...over }), `${JSON.stringify(base)} ${name} ${option}`)
    for (const name of CHOICES) for (const option of optionsFor(stocks, name)) same(name, option, { [name]: [option] })
    for (const step of GRADE_STEPS) same('grade', step, { grade: step })
    // With no return limit on there is nothing to hold back, so `held` cannot be set either.
    for (const name of NUMBER_LIMITS) for (const step of STEPS[name]) same(name, step, { [name]: step })
    for (const status of ['analyzed', 'unanalyzed']) same('status', status, { status })
    for (const quick of QUICK) {
      same('quick', quick.key, { ...quick.limits, held: false })
      if (quick.limits.returns || quick.limits.screen === 'doubler') assert.equal(count('quickHeld', quick.key), size({ ...base, ...quick.limits, held: true }))
    }
    for (const step of STEPS.returns) assert.equal(count('returnsOther', step), size({ ...base, returns: step, held: !base.held }))
    if (checks) assert.equal(checks.other, size({ ...base, held: !base.held }))
  }
})

test('a German code finds the stock Yahoo says it is, only when the list has no match itself', () => {
  const stocks = [stock('NVO'), stock('NOV'), stock('OTHER')]
  const found = (q, meant) => applyFilters(stocks, filters({ q }), meant).matches.map(s => s.ticker)
  assert.deepEqual(found('NOV1', ['NVO', 'NOV.DE']), ['NVO'])
  assert.deepEqual(found('NOV1'), [])
  assert.deepEqual(found('OTHER', ['NVO']), ['OTHER'])
})
