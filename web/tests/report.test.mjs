import assert from 'node:assert/strict'
import test from 'node:test'
import {
  actions, costPerEuro, expectedReturn, money, middleForSums, named, peerRow, plain, printable, priceToBuy, qualityView,
  canPrint, customersMoneyNote, gateResult, returnTable, score, statementTable, survivalRows, usableNotes, verdictReason,
} from '../src/lib/report/facts.ts'
import { axisMoney, axisTicks, labelRows } from '../src/lib/report/charts.ts'
import { Page } from '../src/lib/report/page.ts'
import { buildReport } from '../src/lib/report/build.ts'
import { OLD_RULES } from '../src/types/mosee.ts'

const line = (first, ...values) => values.map((value, i) => ({ year: first + i, value }))
const clean = { short_history: false, research_capped: false, survival_capped: false }

const metrics = {
  stock_currency: 'GBP', dividend_yield: 0.02, buyback_yield: -0.01, market_cap: 1e9, earnings_equity: 0.1, return_screen: clean,
  roe: 0.2, pe_ratio: 8, debt_to_equity: 0.3, normal_earnings: 1e8, latest_common_income: 1.2e8,
  verdict_rationale: {
    summary: 'WATCHLIST: Price is 40.0c for each €1 of middle value',
    gates: [{ gate: 'Survival', passed: false, detail: 'survival unknown: normal leverage' }],
    thresholds: { buy_price_fraction: 0.5, max_buy_over_cautious: 1.5 }, buy_price_basis: 'middle',
  },
  business_quality_breakdown: { dimensions: [{ name: 'Margin Power', score: 71, weight: 0.15, detail: 'ROE 4/4 yrs ≥15%', has_data: true }] },
  survival_checks: {
    checks: { 'interest cover': 'pass', 'current leverage': 'fail', 'normal leverage': 'unknown', 'cash runway': 'pass' },
    interest_coverage: 9, current_leverage: 6.1, net_debt: 6e8, total_debt: 7e8, cash_latest: 1e8, fcf_latest: 5e7,
  },
  valuation_range_details: { individual_valuations: [
    { method: 'DCF', conservative: 15, base: 25, optimistic: 35, confidence: 'MEDIUM', assumptions: { calculation_chain: ['Base Value = 25'] } },
  ] },
  valuation_basis: { pad: { inputs: { growth_rate: 0.05, discount_rate: 0.1 }, year_by_year: [{ year: 1, future_cash_flow: 1e8, present_value: 9e7 }], total_present_value: 9e7 } },
  financial_statements: {
    income_statement: { revenue: line(2014, 1, 2e8, 3e8, 4e8, 5e8, 6e8, 7e8, 8e8, 9e8, 1e9, 1.1e9, 1.2e9), net_income: line(2023, -5e7, 0, 1e8), net_margin: line(2023, -0.05, 0, 0.08) },
    cash_flow: { free_cash_flow: line(2023, -1e7, 2e7, 5e7) }, balance_sheet: { total_debt: line(2023, 0, 0, 0) },
  },
  historical_dividends: line(2023, 1e6, 0, 2e6), historical_net_buybacks: line(2023, -1e6, 0, 0), historical_shares_outstanding: line(2023, 1e8, 1e8, 1e8),
  price_history_monthly: [{ date: '2025-01', price: 9 }, { date: '2025-02', price: 11 }, { date: '2026-01', price: 10 }],
}

const stock = {
  ticker: 'TEST.L', company_name: 'Żabka & Söhne plc', industry: 'Travel Services', country: 'United Kingdom', cap_size: 'extra_large',
  analysis_date: '2026-12-27', current_price: 10, market_cap: 1e9, verdict: 'WATCHLIST', quality_grade: 'B', quality_score: 77,
  margin_of_safety: 0.667, has_margin_of_safety: true, buy_below_price: 12.5, valuation_conservative: 15, valuation_base: 25,
  valuation_optimistic: 35, valuation_confidence: 'HIGH', confidence_level: 'HIGH', confidence_score: 93, implied_annual_return: 2.5 ** 0.2 - 1 + 0.02,
  perspectives: [{ philosopher: 'Graham', score: 66.68289819585445, grade: 'B', key_metric: 'Score: 5/7', insight: 'Cheap.', verdict: 'Buy' }],
  strengths: ['Strong ROE of 20%'], concerns: ['No margin of safety - trading at inf% of conservative value'], action_items: [], all_metrics: metrics,
}
const changed = (fields, more) => ({ ...stock, ...fields, all_metrics: more === null ? null : { ...metrics, ...more } })

test('money puts the minus sign first and keeps small prices readable', () => {
  assert.equal(money(-81361000), '-$81.4m')
  assert.equal(money(1328512843), '$1.33bn')
  assert.equal(money(0.0241), '$0.024')
  assert.equal(money(0), '$0.00')
  for (const none of [null, undefined, NaN, Infinity]) assert.equal(money(none), '–')
})

test('an axis figure loses empty decimals, never real zeros', () => {
  assert.deepEqual([4e8, 2.5e9, 0, -2e8, 10, 5e10].map(axisMoney), ['$400m', '$2.5bn', '$0', '-$200m', '$10', '$50bn'])
})

test('a cost just over a limit never reads as meeting it', () => {
  assert.equal(costPerEuro(50.01, 100), '50.1c')
  assert.equal(costPerEuro(50, 100), '50.0c')
  assert.equal(costPerEuro(99.99, 100), '€1.00')
  assert.equal(costPerEuro(438, 100), '€4.38')
  for (const worth of [0, -5, null]) assert.equal(costPerEuro(10, worth), null)
})

test('the expected return adds up and names what is still open', () => {
  const sure = expectedReturn(stock)
  assert.ok(Math.abs(sure.fromPrice + sure.fromDividend - sure.value) < 1e-12)
  assert.ok(Math.abs(sure.fromPrice - returnTable(stock)[1].returns[1]) < 1e-3)
  assert.equal(sure.sentence, '€100 becomes about €272 in 5 years. Meets the 20% minimum.')
  assert.match(expectedReturn(changed({}, { return_screen: { ...clean, short_history: true } })).sentence, /Still open: short history\./)
})

test('no return is worked out where MOSEE states none', () => {
  const caveat = { valuation_range_details: { individual_valuations: [{ method: 'Insurer Book Value', assumptions: { caveat: 'Not checked.' } }] } }
  for (const none of [changed({ implied_annual_return: null }), changed({ verdict: OLD_RULES }), changed({}, caveat)]) {
    assert.equal(expectedReturn(none).value, null)
    assert.deepEqual(returnTable(none), [])
  }
})

test('the report gives no advice of its own', () => {
  assert.deepEqual(actions(changed({ valuation_base: null })), ['None. MOSEE has no value for this stock.'])
  assert.deepEqual(actions(changed({ action_items: ['Wait'] })), ['Wait'])
  assert.match(priceToBuy(changed({ buy_below_price: null })), /no buy price/)
  assert.match(priceToBuy(changed({ current_price: 25 })), /fall 50%, to \$12\.50/)
  assert.match(priceToBuy(changed({ current_price: 12.51 })), /fall less than 1%/)
  assert.match(priceToBuy(changed({ verdict: OLD_RULES })), /until this rating is refreshed/)
  assert.match(verdictReason(changed({ verdict: OLD_RULES })), /Do not act/)
})

test("the engine's notes keep their figures in plain words", () => {
  assert.equal(plain('survival fail: interest cover. survival unknown: normal leverage'),
    "Failed: interest cover. Not known: debt against a normal year's profit")
  assert.equal(plain('MoS ratio 0.76 > 0.60 threshold — trading above conservative intrinsic value'),
    'Price is 76% of the cautious value, above the 60% limit to buy')
  // Rounded figures can look equal: the side of the limit has to be said.
  assert.equal(plain('MoS ratio 0.70 > 0.70 threshold — trading above conservative intrinsic value'),
    'Price is 70% of the cautious value, above the 70% limit to buy')
  assert.equal(plain('Years to payback 50 > 50 year threshold'), 'takes 50 years to earn back its price, over the limit of 50')
  assert.equal(plain('Years to payback 50.1 > 50 year threshold'), 'takes 50.1 years to earn back its price, over the limit of 50')
  assert.equal(plain('Confidence: LOW (not SPECULATIVE)'), 'Low confidence in the value')
  assert.equal(plain('Quality score 60/100 < 65 threshold'), 'Score 60/100, below the 65 needed')
  assert.equal(plain('Quality score 77/100 ≥ 65 threshold'), 'Score 77/100, meets the 65 needed')
  const today = 'Price is 40.0c for each €1 of middle value. 50c or less is needed to buy, and no more than 150% of the cautious value (now 66.7%)'
  assert.equal(plain(today), today)
  assert.deepEqual(usableNotes(['trading at inf% of conservative value', 'Information is good']), ['Information is good'])
})

test('an older blended score is never called quality', () => {
  assert.equal(qualityView(metrics).label, 'Quality')
  const blend = { quality_breakdown: { components: [{ name: 'Graham', score: 75, weight: 0.2 }] } }
  assert.equal(qualityView(blend).label, 'Composite')
  assert.deepEqual(qualityView({}).rows, [])
})

test('an unknown survival check never reads as a pass', () => {
  assert.deepEqual(survivalRows(metrics).map(row => row.result), ['pass', 'fail', 'unknown', 'pass'])
  const bank = { survival_checks: { checks: { 'normal leverage': 'unknown' }, net_debt: -3e11 } }
  assert.deepEqual(survivalRows(bank).map(row => row.figure), ['–', '–', '–', '–'])
  const tours = basis => ({ survival_checks: {
    checks: { 'normal leverage': 'unknown', 'current leverage': 'pass', 'cash runway': 'pass' }, net_debt: -2e9, fcf_latest: 1,
    customers_money: { basis, amount: 2.1e9, doubtful: ['normal leverage'] },
  } })
  assert.deepEqual(survivalRows(tours('ceiling')).map(row => row.figure), ['–', 'More cash and investments', "May be customers' money", 'Makes cash'])
  assert.match(customersMoneyNote(tours('ceiling')), /^May be/)
  assert.match(customersMoneyNote(tours('reported')), /^After taking out/)
  const net = (cash, amount) => customersMoneyNote({ survival_checks: { net_debt: -cash, customers_money: { basis: 'ceiling', amount, doubtful: [] } } })
  assert.equal(net(15, 12), null)
  assert.match(net(12, 15), /^May be/)
  assert.equal(customersMoneyNote(bank), null)
  const gate = detail => gateResult({ passed: false, detail })
  assert.equal(gate("survival unknown: normal leverage. Cash may be customers' money, paid in advance"), 'unknown')
  assert.equal(gate('survival fail: cash runway. survival unknown: normal leverage'), 'fail')
  assert.equal(gate('It does not count towards coverage. survival unknown: cash runway'), 'unknown')
  assert.equal(gate('Company burns cash on average.'), 'fail')
  assert.equal(gateResult({ passed: true, detail: 'All survival checks passed' }), 'pass')
})

test('statements show the last 10 years in one unit, without empty rows', () => {
  const { unit, years, rows } = statementTable(metrics)
  assert.equal(unit, '$ million')
  assert.deepEqual([years[0], years.at(-1), years.length], [2016, 2025, 10])
  assert.deepEqual(rows.find(row => row.name === 'Net profit').cells.slice(-3), ['-50.0', '0.0', '100.0'])
  assert.equal(rows.some(row => row.name === 'Total debt' || row.name === 'Balance sheet'), false)
})

test('competitors are compared only on what can be compared', () => {
  assert.deepEqual(peerRow(stock).slice(2, 5), ['B 77.0', '40.0c', '22.1%'])
  assert.deepEqual(peerRow(changed({ industry: 'Insurance - Life' })).slice(3, 5), ['–', '–'])
  assert.equal(peerRow(changed({}, { business_quality_breakdown: undefined }))[2], '–')
})

test('a share worth a few cents is not made to look cheaper by rounding', () => {
  // Worth $0.016, saved as $0.02. The engine's return was worked out before the rounding.
  const penny = changed({ current_price: 0.01, valuation_conservative: 0.01, valuation_base: 0.02, valuation_optimistic: 0.03,
    implied_annual_return: 1.6 ** 0.2 - 1 }, { dividend_yield: 0 })
  assert.equal(costPerEuro(penny.current_price, middleForSums(penny)), '62.5c')
  assert.deepEqual(returnTable(penny).map(row => row.name), ['Middle'])
  assert.match(words(penny), /\$0\.016/)
  assert.doesNotMatch(words(penny), /\$0\.02\b/)
  // Worth $0.496, saved as $0.50: just over half price, not half price.
  const near = changed({ current_price: 0.25, valuation_base: 0.5, implied_annual_return: (0.496 / 0.25) ** 0.2 - 1 }, { dividend_yield: 0 })
  assert.equal(costPerEuro(near.current_price, middleForSums(near)), '50.5c')
  assert.equal(middleForSums({ ...penny, implied_annual_return: null }), null)
})

test('a score just under the limit never reads as meeting it', () => {
  assert.equal(score(59.96), '59.9')
  assert.equal(score(60), '60.0')
})

test('letters the font does not hold are replaced, the rest are kept', () => {
  assert.equal(printable('Żabka €1 — ≥ Ελλ'), 'Żabka €1 — ≥ Ελλ')
  assert.equal(printable('三 ﬁ'), '? fi')
})

test('a missing industry saved as the word NaN counts as missing', () => {
  assert.equal(named('NaN'), null)
  assert.equal(named('Nanotech'), 'Nanotech')
})

test('axes cover the figures and labels never overlap', () => {
  assert.deepEqual(axisTicks(0, 411, 3), [0, 200, 400, 600])
  assert.deepEqual(axisTicks(-30, 70, 3), [-50, 0, 50, 100])
  assert.deepEqual(labelRows([{ x: 10, width: 20 }, { x: 15, width: 20 }, { x: 60, width: 20 }]), [0, 1, 0])
})

/** Everything written on the page, tables included. */
function words(kind, peers = [], faf = null) {
  const seen = []
  const { put, wrap, table } = Page.prototype
  Page.prototype.put = function (text, ...rest) { seen.push(text); return put.call(this, text, ...rest) }
  Page.prototype.wrap = function (text, width) { seen.push(text); return wrap.call(this, text, width) }
  Page.prototype.table = function (options) {
    seen.push(...[...(options.head ?? []), ...(options.body ?? [])].flat().map(cell => String(cell?.content ?? cell)))
    return table.call(this, options)
  }
  try { buildReport(kind, peers, faf) } finally { Object.assign(Page.prototype, { put, wrap, table }) }
  return seen.join('\n')
}

test('a rating from the old rules prints no buy price, return or checks', () => {
  assert.match(words(stock), /Buy below \$12\.50/)
  assert.match(words(stock), /22\.1%/)
  const old = words(changed({ verdict: OLD_RULES, action_items: ['Consider adding'] }))
  for (const advice of [/Consider adding/, /12\.50/, /22\.1%/, /How the rating was reached/, /becomes about/]) assert.doesNotMatch(old, advice)
  assert.match(old, /Do not act on them/)
})

test("FAF's report is printed with its sources when there is one", () => {
  const claim = (text, more) => ({ text, source_kind: 'news', source_name: 'The Paper', url: 'https://example.com/a', date: '1 May 2026', quote: `words about ${text}`, ...more })
  const report = {
    signal: 'mixed', headline: 'Fares are falling.', dropped: 1,
    reasons_against: [claim('Fares fell 14%'), claim('Fuel is dear', { quote_checked: false })],
    reasons_for: [claim('Customers like it')], mosee_may_miss: [], unknowns: ['Staff reviews'],
    who_to_ring: [{ who: 'A travel agent', question: 'Who is losing customers?' }],
  }
  const askedOn = new Date('2026-12-27T20:00:00Z')
  const text = words(stock, [], { report, askedOn })
  for (const part of [/27 December 2026/, /Mixed/, /Fares are falling/, /1 claim was removed/, /Fares fell 14%/, /News: The Paper, 1 May 2026/,
    /could not check this quote/, /Customers like it/, /Staff reviews/, /A travel agent/, /never changes the rating/]) assert.match(text, part)
  assert.doesNotMatch(text, /figures may miss/)
  assert.doesNotMatch(words(stock), /FAF/)
  const japanese = claim('Sales fell', { source_name: '日本経済新聞', quote: '売上高は前年比14%減少' })
  const other = words(stock, [], { report: { ...report, reasons_against: [japanese] }, askedOn })
  assert.match(other, /letters this PDF cannot print/)
  assert.match(other, /News: example\.com, 1 May 2026/)
  const fine = claim('x', { quote: 'Is it “safe”? Größe – 5 % … ﬁne, Ελλάδα' })
  assert.match(words(stock, [], { report: { ...report, reasons_against: [fine] }, askedOn }), /Is it .safe.\?/)
  assert.deepEqual(['Größe Łódź Ελλάδα Цена 5 – 6 €', 'a\u00a0b\u202fc \ufb01ne \u221214'].map(canPrint), [true, true])
  assert.deepEqual(['Revenue fell by ⅓', '10⁵', 'Tơ', '売上'].map(canPrint), [false, false, false, false])
  assert.deepEqual(['fell by ⅓ to 1⅔', '10⁵', 'Tơ'].map(printable), ['fell by 1/3 to 1 2/3', '10^5', 'To'])
  assert.equal(printable('long‑term​ ﬁgure'), 'long-term figure')
  const long = { ...report, reasons_against: Array.from({ length: 40 }, (_, i) => claim(`Point ${i} `.repeat(20))) }
  const pdf = Buffer.from(buildReport(stock, [], { report: long, askedOn })).toString('latin1')
  assert.equal(pdf.match(/https:\/\/example\.com\/a/g).length, 41)
})

test('a report is made for every kind of stock', () => {
  const kinds = {
    full: stock,
    'nothing saved': changed({ company_name: null, industry: null, country: null, cap_size: null, market_cap: null, current_price: null,
      quality_grade: null, quality_score: null, valuation_conservative: null, valuation_base: null, valuation_optimistic: null,
      buy_below_price: null, valuation_confidence: null, confidence_level: null, confidence_score: null, implied_annual_return: null,
      perspectives: null, strengths: null, concerns: null, action_items: null }, null),
    'old rules': changed({ verdict: OLD_RULES }),
    'far above its value': changed({ current_price: 90000 }),
    'a very long name': changed({ company_name: 'Industrial and Commercial Something of Somewhere '.repeat(6) }),
    'a price in the billions': changed({}, { price_history_monthly: [{ date: '2025-01', price: 9e9 }, { date: '2026-01', price: 1 }] }),
    'one month of prices': changed({}, { price_history_monthly: [{ date: '2026-01', price: 1 }] }),
    'one flat year': changed({}, { financial_statements: { income_statement: { revenue: line(2025, 0), net_income: line(2025, 0) } } }),
  }
  for (const [name, kind] of Object.entries(kinds)) {
    const pdf = Buffer.from(buildReport(kind, [stock, stock]))
    assert.equal(pdf.subarray(0, 5).toString(), '%PDF-', name)
    const pages = Number(pdf.toString('latin1').match(/\/Count (\d+)/)[1])
    assert.ok(pages >= 1 && pages <= 8, `${name}: ${pages} pages`)
  }
})

test('the dividend part of the return is the one the engine counted, and only old ratings use the average', () => {
  const value = stock.implied_annual_return
  assert.equal(expectedReturn(stock).fromDividend, 0.02)
  const now = expectedReturn(changed({}, { return_dividend_yield: 0.035 }))
  assert.equal(now.fromDividend, 0.035)
  assert.equal(now.fromPrice, value - 0.035)
  assert.equal(expectedReturn(changed({}, { return_dividend_yield: 0 })).fromDividend, 0)
})
