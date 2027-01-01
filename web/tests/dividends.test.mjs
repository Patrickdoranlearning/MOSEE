import assert from 'node:assert/strict'
import test from 'node:test'
import { cover, dividendPoints, dividendYieldNow, leftOut, noYield, perShare, shareOfMarket } from '../src/lib/dividends.ts'
import { dividendNote } from '../src/lib/report/build.ts'

const coke = {
  status: 'pays', currency: 'USD', ignored: [], one_offs: [], by_year: [], last_payment: { date: '2026-12-01', value: 0.53 },
  cover: { status: 'profit only', years: [2023, 2024, 2025], paid: 25e9, parts: [{ name: 'profit', earned: 34e9, share: 0.73 }, { name: 'free cash', earned: 20e9, share: 1.27 }] },
  a_year: 2.12, a_year_to: '2026-12-01', yield_now: 0.0225, payments_a_year: 4, growth_5: 0.0476, growth_10: 0.0424, years_paid: 15, whole_window: true, rises_in_a_row: 14,
  last_cut: null, usual_yield: 0.0301, usual_years: 10, bought_before: { years: 10, price: 41.61, yield_on_cost: 0.0509, paid_back: 0.424 },
}
const point = (d, label, price = 100, buy = 50) => dividendPoints(d, price, buy).find(p => p.label.startsWith(label))

test('a payer gets the five answers in plain words', () => {
  assert.deepEqual(dividendPoints(coke, 100, 50).map(p => `${p.label}: ${p.value}`), [
    'What it pays: 2.3% a year', 'Can it afford it?: From profit, not from cash', 'Is it growing?: +4.8% a year over 5 years',
    'Against its own past: Usually 3.0%', 'Bought 10 years ago: 5.1% a year on your cost',
  ].map(line => line.replace('2.3%', `${(2.25).toFixed(1)}%`)))
  assert.match(point(coke, 'What it pays').detail, /USD 2\.12 a share in the 12 months to 1 Dec 2026/)
  assert.match(cover(coke).detail, /2023 to 2025, dividends paid out: 73% of profit, 127% of cash left after investment\. Heavy investment/)
  assert.equal(cover({ ...coke, cover: { ...coke.cover, status: 'not covered' } }).value, 'Not lately')
  assert.match(point(coke, 'Is it growing').detail, /4\.2% a year over 10 years\. Raised 14 years in a row\. The yearly total has not fallen by 10% in the 15 years/)
})

test('the yield at the buy price is shown only where the price is above it', () => {
  assert.match(point(coke, 'What it pays').detail, /buy price it would be 4\.5%/)
  for (const [price, buy] of [[100, null], [100, 100], [50, 100], [null, 50], [100, 0]])
    assert.doesNotMatch(point(coke, 'What it pays', price, buy).detail, /buy price/)
})

test('missing figures leave an answer out, never a zero', () => {
  const young = { ...coke, growth_5: null, growth_10: null, rises_in_a_row: 0, years_paid: 2, usual_yield: undefined, bought_before: undefined, cover: { status: 'unknown', years: [], paid: null, parts: [] } }
  assert.deepEqual(dividendPoints(young, 100, null).map(p => p.label), ['What it pays'])
  const loss = { ...coke, cover: { ...coke.cover, parts: [{ name: 'profit', earned: -1, share: null }, { name: 'free cash', earned: null, share: null }] } }
  assert.match(cover(loss).detail, /profit was zero or less, cash left after investment not known/)
})

test('a cut is named, and a pause is called a pause', () => {
  assert.match(point({ ...coke, last_cut: { from_year: 2021, year: 2023, by: 0.47 } }, 'Is it growing').detail, /It paid 47% less in 2023 than in 2021/)
  assert.match(point({ ...coke, last_cut: { from_year: 2019, year: 2021, by: 1 } }, 'Is it growing').detail, /Paid nothing for a year up to 2021/)
})

test('the yield is set against its own past without guessing why', () => {
  const detail = usual_yield => point({ ...coke, usual_yield }, 'Against').detail
  assert.match(detail(0.0301), /price is high against the dividend\.$/)
  assert.match(detail(0.01), /price is low against the dividend\. That can be a bargain, or/)
  assert.match(detail(0.0225), /about the same/)
})

test('a company without a yield says why', () => {
  assert.equal(noYield(coke), null)
  for (const status of ['stopped', 'never', 'no record', 'disagree', 'too high', 'not known']) {
    assert.ok(noYield({ ...coke, status }))
    assert.deepEqual(dividendPoints({ ...coke, status }, 100, 50), [])
  }
  assert.match(noYield({ ...coke, status: 'not known' }), /less than a year/)
  assert.match(noYield({ ...coke, status: 'not known', last_payment: undefined }), /could not read/)
  assert.match(noYield({ ...coke, status: 'stopped' }), /since 1 Dec 2026/)
})

test('payments left out are listed', () => {
  assert.equal(leftOut(coke), null)
  assert.match(leftOut({ ...coke, checked: false }), /not counted in the expected return/)
  const both = leftOut({ ...coke, one_offs: [{ date: '2026-11-24', value: 30 }], ignored: [{ date: '2026-12-23', value: 5064.65 }] })
  assert.match(both, /USD 30\.00 \(24 Nov 2026\).*mistake at Yahoo.*USD 5,065 \(23 Dec 2026\)/)
  assert.deepEqual([1878, 2.12, 0.53, 0.0318].map(v => perShare(v, null)), ['1,878', '2.12', '0.53', '0.0318'])
})

test('the report uses the new yield, and says so when it only has the old average', () => {
  assert.match(dividendNote({ dividends: coke, dividend_yield: 0.0188 }), /2\.\d% of the price a year\. Can it afford it\? From profit, not from cash: 2023 to 2025/)
  assert.match(dividendNote({ dividend_yield: 0.0188 }), /average past year are 1\.9%/)
  assert.match(dividendNote({ dividends: { ...coke, status: 'disagree', yield_now: undefined }, dividend_yield: 0.0188 }), /do not agree/)
  assert.equal(dividendNote({}), '')
})

test('a saved 0 is not a yield when the market value was missing', () => {
  assert.equal(shareOfMarket(0, null), null)
  assert.equal(shareOfMarket(0, 1e9), 0)
  assert.equal(shareOfMarket(null, 1e9), null)
  assert.equal(dividendYieldNow(null, shareOfMarket(0.03, 1e9)), 0.03)
  assert.equal(dividendYieldNow(coke, null), 0.0225)
})
