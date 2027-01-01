import assert from 'node:assert/strict'
import test from 'node:test'
import { insightText } from '../src/lib/report/facts.ts'
import { cheapNote, factsForFaf, isFinancial, lastYearProfit, perspectivesNote, priceMove, priceToProfit, profitNeeded, quickAnswers, readDollars, whatIf } from '../src/lib/quick-answers.ts'

/** Month-end prices up to December 2026. */
const months = (...prices) => prices.map((price, i) => {
  const at = new Date(Date.UTC(2026, 12 - prices.length + i, 1))
  return { date: at.toISOString().slice(0, 7), price }
})
const newest = (over = {}) => ({
  as_of: '2026-09-30', accounts_to: '2026-03-31', newer: true, sales_growth: -0.097, profit_growth: -0.399,
  sales_12m: 3.3e9, profit_12m: 474e6, net_cash: 799e6, ...over,
})
const stock = (metrics = {}, over = {}) => ({
  ticker: 'T', verdict: 'WATCHLIST', market_cap: 3.5e9, current_price: 0.3, perspectives: [],
  all_metrics: { normal_earnings: 574e6, net_income_latest: 577e6, newest_results: newest(), ...metrics }, ...over,
})
const lines = (subject, question) => quickAnswers(subject).answers.find(answer => answer.question.includes(question))?.lines.join(' ') ?? ''

test('a fall is measured from a year ago and from the highest month-end', () => {
  const move = priceMove({ price_history_monthly: months(80, 60, ...Array(11).fill(50), 40) })
  assert.deepEqual(move.year, { from: '2025-12', change: 40 / 60 - 1 })
  assert.deepEqual(move.peak, { month: '2025-11', change: -0.5 })
  assert.equal(move.paidOut, null)
})

test('too little or unusable price history gives no answer', () => {
  for (const history of [undefined, null, [], months(5), [{ date: 'x', price: 1 }, { date: '2026-12', price: 0 }, { date: '2026-11', price: NaN }]]) {
    assert.equal(priceMove({ price_history_monthly: history }), null)
  }
  assert.equal(priceMove({ price_history_monthly: months(5, 4) }).year, null)
})

test('cash paid out is not called a loss, and ends the guessing about why', () => {
  const price_history_monthly = months(...Array(10).fill(23), 23, 23, 24, 6)
  const sure = { price_history_monthly, dividends: { one_offs: [{ date: '2026-12-02', value: 18 }, { date: '2020-01-01', value: 9 }] } }
  assert.match(lines(stock(sure), 'price moved'), /One-off dividends since then came to 75%/)
  assert.doesNotMatch(lines(stock(sure), 'price moved'), /mood|The news might/)
  const unsure = { price_history_monthly, dividends: { one_offs: [], ignored: [{ date: '2026-12-02', value: 18 }] } }
  assert.match(lines(stock(unsure), 'price moved'), /could not confirm/)
})

test('a big fall is set beside what profit did', () => {
  const price_history_monthly = months(...Array(12).fill(50), 20)
  const why = over => lines(stock({ price_history_monthly, newest_results: newest(over) }), 'price moved')
  assert.match(why({}), /Profit is falling too/)
  assert.match(why({ profit_12m: -5e6, profit_growth: null }), /made no profit/)
  assert.match(why({ profit_growth: 0.1 }), /Profit did not fall/)
  assert.match(why({ profit_growth: null }), /do not explain it/)
  assert.doesNotMatch(lines(stock({ price_history_monthly: months(...Array(12).fill(50), 45) }), 'price moved'), /mood|news/)
})

test('newer results are set beside the accounts MOSEE uses', () => {
  const sheet = { income_statement: { latest_year: 2026 }, balance_sheet: { total_debt: [{ year: 2026, value: 400e6 }], cash_and_investments: [{ year: 2026, value: 1.69e9 }] } }
  const text = lines(stock({ financial_statements: sheet }), 'changed')
  for (const part of [/30 September 2026/, /year to 31 March 2026/, /down 10%/, /down 40%/, /\$474m, against a profit of \$577m/, /\$799m more cash than debt\. At the accounts it had \$1\.29bn more cash/]) assert.match(text, part)
  assert.match(lines(stock({ newest_results: newest({ profit_12m: -634e6, net_cash: -718e6 }) }), 'changed'), /Loss over the last 12 months: \$634m.*\$718m more debt than cash/)
})

test('nothing newer, nothing known and not collected yet are three different answers', () => {
  assert.match(lines(stock({ newest_results: newest({ newer: false }) }), 'changed'), /nothing newer than the year/)
  assert.match(lines(stock({ newest_results: null }), 'changed'), /Not known/)
  const old = stock()
  delete old.all_metrics.newest_results
  assert.match(lines(old, 'changed'), /next refresh/)
})

test('a jump in profit without one in sales is questioned', () => {
  const text = over => lines(stock({ newest_results: newest(over) }), 'changed')
  assert.match(text({ profit_growth: 0.84, sales_growth: -0.1 }), /one-off gain/)
  assert.doesNotMatch(text({ profit_growth: 0.84, sales_growth: 0.5 }), /one-off gain/)
  assert.doesNotMatch(text({ profit_growth: 0.2, sales_growth: 0 }), /one-off gain/)
  assert.doesNotMatch(text({ profit_growth: 0.84, sales_growth: null }), /one-off gain/)
})

test('one price is set against three profits, and a loss has no multiple', () => {
  const rows = priceToProfit(stock({ normal_earnings: 2124e6, net_income_latest: 3353e6, newest_results: newest({ profit_12m: 3340e6 }) }, { market_cap: 144.94e9 }))
  assert.deepEqual(rows.map(row => row.times.toFixed(0)), ['68', '43', '43'])
  assert.equal(cheapNote(rows), null)
  const loss = priceToProfit(stock({ newest_results: newest({ profit_12m: -1 }) }))
  assert.equal(loss.at(-1).times, null)
  assert.match(cheapNote(loss), /made no profit/)
  assert.equal(priceToProfit(stock({ newest_results: newest({ profit_12m: 0 }) })).at(-1).times, null)
  assert.match(cheapNote(priceToProfit(stock({ newest_results: newest({ profit_12m: 300e6 }) }))), /dearer/)
  assert.deepEqual(priceToProfit(stock({}, { market_cap: null })), [])
})

test('good marks from the investors are not passed off as the rating', () => {
  const perspectives = [{ philosopher: 'Graham', verdict: 'Strong Buy', insight: 'Passes 5/7.' }]
  const gates = [{ gate: 'Quality Check', passed: false, detail: 'x' }, { gate: 'Survival', passed: true, detail: 'x' }]
  const note = perspectivesNote(stock({ verdict_rationale: { gates } }, { perspectives }))
  assert.match(note, /not several separate opinions/)
  assert.match(note, /WATCHLIST, and these checks were not passed: quality check\./)
  assert.equal(perspectivesNote(stock()), null)
})

test('the sum answers "if it only earns 20 million" and "could it double"', () => {
  const result = whatIf(250e6, 19.63, 20e6, 15, 5)
  assert.equal(result.pays, 12.5)
  assert.equal(result.earns, 0.08)
  assert.equal(result.worth, 300e6)
  assert.ok(Math.abs(result.perShare - 23.556) < 1e-9)
  assert.ok(Math.abs(result.yearly - 0.0371) < 1e-4)
  assert.ok(Math.abs(profitNeeded(250e6, 15, 3, 2 ** (1 / 3) - 1) - 500e6 / 15) < 1)
  for (const bad of [[0, 1, 1, 1, 1], [1, 1, -5, 1, 1], [1, 1, 1, NaN, 1], [1, 1, 1, 1, 0], [1, 1, Infinity, 1, 1]]) assert.equal(whatIf(...bad), null)
})

test('FAF gets the same facts as the page, and nothing that is missing', () => {
  const facts = factsForFaf(stock({
    business_summary: 'Makes flavoured milk.', employee_count: 39489,
    financial_statements: { income_statement: { revenue: [{ year: 2026, value: 3.3e9 }], net_income: [] } },
  }, { perspectives: [{ philosopher: 'Lynch', verdict: 'Expensive', insight: 'PEG of 2.' }] })).join('\n')
  for (const part of [/Makes flavoured milk/, /39,489/, /Shares: 11666\.7 million/, /2026 \$3\.30bn/, /last 12 months: 7\.4 times/, /down 40%/, /Lynch test: Expensive/]) assert.match(facts, part)
  const bare = factsForFaf({ ticker: 'T', verdict: 'WATCHLIST', market_cap: null, current_price: null, all_metrics: {} }).join('\n')
  assert.doesNotMatch(bare, /null|undefined|NaN|\$0/)
})

test('a payment in the peak month is not counted again', () => {
  const metrics = { price_history_monthly: months(20, 24, 6), dividends: { one_offs: [{ date: '2026-11-05', value: 18 }] } }
  assert.equal(priceMove(metrics).paidOut, null)
})

test("last year's cash is not passed off as this year's", () => {
  const sheet = { income_statement: { latest_year: 2026 }, balance_sheet: { total_debt: [{ year: 2025, value: 1 }], cash_and_investments: [{ year: 2025, value: 2 }] } }
  assert.doesNotMatch(lines(stock({ financial_statements: sheet }), 'changed'), /At the accounts/)
})

test('the saved price to earnings is used as it is, and profit is what ordinary shareholders get', () => {
  const rows = priceToProfit(stock({ pe_ratio: 10, normal_earnings: 100, shares_outstanding: 1000, latest_common_income: 50, net_income_latest: 90 }, { current_price: 1, market_cap: 800 }))
  assert.deepEqual(rows.slice(0, 2).map(row => [row.profit, row.times]), [[100, 10], [50, 20]])
})

test('a bank is not described by its debts', () => {
  assert.doesNotMatch(lines(stock({ is_unmodeled_financial: true }), 'changed'), /debt/)
})

test('profit for ordinary shareholders that is saved as unknown stays unknown', () => {
  assert.equal(lastYearProfit({ latest_common_income: null, net_income_latest: 90 }), null)
  assert.equal(lastYearProfit({ net_income_latest: 90 }), 90)
  const rows = priceToProfit(stock({ latest_common_income: null }))
  assert.ok(!rows.some(row => row.name === 'The last full year'))
  assert.doesNotMatch(lines(stock({ latest_common_income: null }), 'changed'), /last full year/)
})

test('a bank or insurer is known by its industry too, when the rating has no flag', () => {
  for (const industry of ['Insurance - Life', 'Banks - Regional', 'REIT - Office', 'Real Estate - Development', 'Asset Management']) {
    assert.ok(isFinancial({ all_metrics: {}, industry }), industry)
  }
  assert.ok(isFinancial({ all_metrics: { is_unmodeled_financial: true }, industry: null }))
  for (const industry of ['Specialty Retail', null]) assert.ok(!isFinancial({ all_metrics: {}, industry }))
  assert.doesNotMatch(lines(stock({}, { industry: 'Insurance - Life' }), 'changed'), /debt/)
})

test('five years is counted by date, and the year says which month it starts from', () => {
  const gaps = [{ date: '2018-09', price: 100 }, { date: '2021-01', price: 60 }, { date: '2025-01', price: 50 }, { date: '2026-01', price: 40 }]
  assert.deepEqual(priceMove({ price_history_monthly: gaps }).peak, { month: '2021-01', change: 40 / 60 - 1 })
  assert.match(lines(stock({ price_history_monthly: gaps }), 'price moved'), /Since the end of January 2025: down 20%/)
  assert.equal(priceMove({ price_history_monthly: [gaps[0], gaps[3]] }), null)
})

test("customers' money in the cash is pointed out", () => {
  const text = customers_money => lines(stock({ survival_checks: { net_debt: -799e6, customers_money } }), 'changed')
  assert.match(text({ basis: 'reported' }), /counts money customers paid in advance/)
  assert.match(text({ basis: 'ceiling', amount: 900e6 }), /may be customers' money/)
  assert.doesNotMatch(text(undefined), /customers/)
})

test("Graham's price to earnings says it is on an average year", () => {
  assert.equal(insightText('Passes 3/7 defensive criteria. P/E of 3.9 is attractive.'), 'Passes 3/7 defensive criteria. P/E of 3.9 on an average year is attractive.')
  assert.equal(insightText(undefined), '')
  const perspectives = [{ philosopher: 'Graham', verdict: 'Hold', insight: 'P/E of 68.2 is expensive by Graham standards.' }]
  assert.match(factsForFaf(stock({}, { perspectives })).join(), /68\.2 on an average year is expensive/)
})

test('the calculator asks again when a number could mean two things', () => {
  for (const unclear of ['12,5', '€12.5', '£12.5', '', '-3']) assert.equal(readDollars(unclear), null, unclear)
  assert.equal(readDollars('12.5'), 12.5)
  assert.equal(readDollars('$1,250'), 1250)
})
