/** The downloadable PDF report: the decision first, the evidence after it, the raw figures last. */

import {
  buyPriceBasis, FAIR_MULTIPLE, formatMosee, hideOldRating, insurerCaveat, isInsurer, isMoseeWarned, moseeParts, OLD_RULES, usesHalfValue,
  type Dividends, type StockAnalysis, type VerdictGate,
} from '../../types/mosee.ts'
import { MINIMUM_RETURN } from '../best-returns.ts'
import { SIGNALS, SOURCE_KINDS, type FafClaim, type FafReport } from '../faf-report.ts'
import { cover, noYield } from '../dividends.ts'
import {
  actions, costPerEuro, DIVIDEND_CAP, exactEnough, expectedReturn, middleForSums, money, named, num, peerRow, percent, plain, priceToBuy, qualityView, rationaleOf,
  gateResult, insightText, RETURN_YEARS, canPrint, returnTable, score, series, statementTable, survivalRows, times, usableNotes, verdictReason, type Metrics,
} from './facts.ts'
import { axisMoney, methodRanges, monthPrices, priceChart, scoreBars, valueLine, yearChart } from './charts.ts'
import { BAD, GOOD, GREY, INK, LINE, Page, WARN, WASH, type Colour } from './page.ts'

const VERDICT: Record<string, Colour> = {
  'STRONG BUY': [21, 101, 52], BUY: [21, 128, 61], ACCUMULATE: [3, 105, 161], HOLD: [146, 98, 4],
  WATCHLIST: [29, 78, 216], REDUCE: [194, 65, 12], SELL: [185, 28, 28], AVOID: [127, 29, 29],
}

const METHOD_NAMES: Record<string, string> = {
  DCF: 'Future cash flow (DCF)',
  'Quality-Adjusted P/E': 'Fair price for its earnings',
  'Quality-Adjusted Book Value': 'Fair price for its assets',
  'Owner Earnings (Buffett)': 'Owner earnings',
  'Insurer Book Value': 'Insurer book value',
}

interface Method {
  method: string; conservative: number; base: number; optimistic: number; confidence?: string
  assumptions?: Record<string, unknown>
}

const right = { halign: 'right' as const }
const bold = { fontStyle: 'bold' as const }
const isPositive = (value: number | null | undefined): value is number => value != null && Number.isFinite(value) && value > 0

/** FAF's newest report on the stock, and when it was asked for. */
export interface FafFindings { report: FafReport; askedOn: Date }

export function buildReport(saved: StockAnalysis, peers: StockAnalysis[], faf: FafFindings | null = null, now = new Date()): ArrayBuffer {
  // Reading the row already does this. Done again here, so no caller can print advice from the old rules.
  const stock = hideOldRating({ ...saved }) as unknown as StockAnalysis
  const page = new Page()
  const metrics = (stock.all_metrics ?? {}) as Metrics
  const name = stock.company_name || stock.ticker
  const date = new Date(stock.analysis_date).toLocaleDateString('en-IE', { day: 'numeric', month: 'long', year: 'numeric' })
  page.pdf.setProperties({ title: `${stock.ticker} – MOSEE stock report`, author: 'MOSEE' })

  decision(page, stock, metrics, name, date)
  worth(page, stock, metrics)
  business(page, stock, metrics)
  safety(page, metrics)
  owners(page, metrics)
  competitors(page, stock, peers)
  if (faf) scuttlebutt(page, faf)
  figures(page, stock, metrics)
  notes(page, stock, now)

  page.finish(`${name === stock.ticker ? name : `${name} (${stock.ticker})`}  ·  ${stock.verdict}  ·  ${date}`,
    'For information only. Not financial advice.')
  return page.pdf.output('arraybuffer')
}

// ── 1. The decision ────────────────────────────────────────────────────────

function decision(page: Page, stock: StockAnalysis, metrics: Metrics, name: string, date: string) {
  const { left, width, pdf } = page
  page.font(8.5, GREY)
  page.put('MOSEE stock report', left, page.y)
  page.put(`Rated ${date}`, left + width, page.y, 'right')
  page.font(21, INK, 'bold')
  for (const line of page.wrap(name, width).slice(0, 2)) { page.y += 9; pdf.text(line, left, page.y) }
  page.y += 5.5
  page.font(9, GREY)
  const size = stock.cap_size ? `${stock.cap_size[0].toUpperCase()}${stock.cap_size.slice(1).replace(/_/g, ' ')} company` : null
  const traded = typeof metrics.stock_currency === 'string' && metrics.stock_currency !== 'USD' ? metrics.stock_currency : null
  page.paragraph([stock.ticker, named(stock.industry), named(stock.country), size,
    traded ? `trades in ${traded}, shown here in US dollars` : 'figures in US dollars'].filter(Boolean).join('  ·  '),
  { colour: GREY, after: 2 })

  // The rating and its reason
  page.font(9.5)
  const reason = page.wrap(verdictReason(stock), width - 58)
  page.font(stock.verdict.length > 12 ? 11 : 17, INK, 'bold')
  const words = page.wrap(stock.verdict, 44)
  const height = Math.max(17, reason.length * 4.4 + 7)
  page.fill(WASH)
  pdf.roundedRect(left, page.y, width, height, 1.5, 1.5, 'F')
  page.fill(VERDICT[stock.verdict] ?? [75, 85, 99])
  pdf.roundedRect(left, page.y, 50, height, 1.5, 1.5, 'F')
  pdf.setTextColor(255, 255, 255)
  const step = words.length > 1 ? 5 : 7
  words.forEach((word, i) => pdf.text(word, left + 25, page.y + height / 2 + 1.9 + (i - (words.length - 1) / 2) * step, { align: 'center' }))
  page.font(9.5)
  pdf.text(reason, left + 54, page.y + height / 2 + 1.2 - (reason.length - 1) * 2.1, { lineHeightFactor: 1.25 })
  page.y += height + 4

  tiles(page, stock, metrics)

  const caveat = insurerCaveat(metrics)
  if (caveat && !verdictReason(stock).includes(caveat)) page.paragraph(`Take care with this value. ${caveat}`, { colour: WARN, after: 4 })

  const { valuation_conservative: low, valuation_optimistic: high, current_price: price } = stock
  const mid = middleForSums(stock) ?? stock.valuation_base
  if (isPositive(price) && isPositive(low) && isPositive(mid) && isPositive(high)) {
    page.heading('Price against what it is worth')
    valueLine(page, { price, buy: caveat ? null : stock.buy_below_price, cautious: low, middle: mid, optimistic: high })
  }
  if (!caveat) {
    const rationale = rationaleOf(stock)
    const basis = isPositive(stock.buy_below_price) && usesHalfValue(rationale) && exactEnough(stock.valuation_conservative) !== null ? ` Buy price: ${lower(buyPriceBasis(stock, rationale))}.` : ''
    const earlier = isPositive(stock.buy_below_price) && rationale && !usesHalfValue(rationale)
      ? ' It was set under an earlier rule. The nightly update will replace it.' : ''
    page.paragraph(priceToBuy(stock) + basis + earlier, { after: 1.5 })
    page.paragraph(expectedReturn(stock).sentence, { after: 5 })
  }

  const gates = stock.verdict === OLD_RULES ? [] : rationaleOf(stock)?.gates ?? []
  if (gates.length) {
    page.heading('How the rating was reached')
    page.table({
      head: [['Check', 'Result', 'Why']],
      body: gates.map((gate: VerdictGate) => [
        { content: gate.gate, styles: bold }, Page.result(gateResult(gate)), plain(gate.detail),
      ]),
      columnStyles: { 0: { cellWidth: 45 }, 1: { cellWidth: 18 } },
    })
  }

  const good = usableNotes(stock.strengths)
  const bad = usableNotes(stock.concerns).filter(note => note !== insurerCaveat(metrics))
  if (good.length || bad.length) {
    const half = width / 2 - 4
    const tall = Math.max(page.bullets(good, left, 0, half, GOOD, false), page.bullets(bad, left, 0, half, BAD, false))
    page.need(tall + 8)
    page.font(10.5, INK, 'bold')
    page.put('Good points', left, page.y + 2)
    page.put('Concerns', left + width / 2 + 4, page.y + 2)
    page.y += 6
    page.bullets(good.length ? good : ['None noted.'], left, page.y, half, good.length ? GOOD : GREY)
    page.bullets(bad.length ? bad : ['None noted.'], left + width / 2 + 4, page.y, half, bad.length ? BAD : GREY)
    page.y += Math.max(tall, 5) + 4
  }

  const todo = actions(stock)
  page.need(8 + todo.length * 5)
  page.font(10.5, INK, 'bold')
  page.put('What to do', left, page.y + 2)
  page.y += 6
  page.y += page.bullets(todo, left, page.y, width, INK) + 2
}

const lower = (text: string) => text[0].toLowerCase() + text.slice(1)

function tiles(page: Page, stock: StockAnalysis, metrics: Metrics) {
  const { left, width, pdf } = page
  const caveat = insurerCaveat(metrics)
  const expected = expectedReturn(stock)
  const middle = middleForSums(stock)
  const cost = costPerEuro(stock.current_price, middle)
  const cheap = isPositive(stock.current_price) && middle !== null ? stock.current_price / middle : null
  const poor = stock.quality_grade === 'D' || stock.quality_grade === 'F'
  const list: { label: string; value: string; note: string; colour?: Colour }[] = [
    { label: 'Price when rated', value: money(stock.current_price), note: `Company ${money(stock.market_cap)}` },
    { label: 'Middle value', value: num(stock.valuation_base) === null ? 'Not valued' : money(middle ?? stock.valuation_base),
      note: isPositive(stock.valuation_conservative) ? `Cautious ${money(stock.valuation_conservative)}` : '' },
    { label: 'Cost per €1 of value', value: cost ?? '–', note: cost ? 'of middle value' : '',
      colour: caveat || cheap === null || stock.verdict === OLD_RULES ? INK
        : cheap <= 0.5 && !isMoseeWarned(stock.verdict, stock.quality_grade) ? GOOD : cheap > 1 ? BAD : INK },
    { label: 'Buy below', value: isPositive(stock.buy_below_price) ? money(stock.buy_below_price) : '–',
      note: !isPositive(stock.buy_below_price) ? 'No buy price' : stock.has_margin_of_safety ? 'Price is low enough' : 'Price is above it',
      colour: isPositive(stock.buy_below_price) && stock.has_margin_of_safety ? GOOD : INK },
    { label: 'Expected return', value: expected.value === null ? '–' : `${percent(expected.value)}`,
      note: expected.value === null ? 'None stated' : expected.doubts.length ? 'a year, not proven' : 'a year for 5 years',
      colour: expected.value === null ? INK : !expected.meetsMinimum ? BAD : expected.doubts.length ? WARN : GOOD },
    { label: `${qualityView(metrics).label === 'Composite' ? 'Composite score' : 'Quality'}`, value: stock.quality_grade ?? '–',
      note: num(stock.quality_score) === null ? '' : `${score(stock.quality_score)} out of 100`, colour: poor ? BAD : INK },
  ]
  const each = width / list.length
  page.need(22)
  list.forEach((tile, i) => {
    const x = left + i * each
    if (i) page.rule(x, page.y + 1, x, page.y + 16, LINE, 0.25)
    const inset = x + (i ? 2.5 : 0)
    page.font(7.3, GREY)
    page.put(tile.label, inset, page.y + 3)
    let fontSize = 14
    page.font(fontSize, tile.colour ?? INK, 'bold')
    while (page.textWidth(tile.value) > each - 4 && fontSize > 8) page.font(--fontSize, tile.colour ?? INK, 'bold')
    page.put(tile.value, inset, page.y + 10)
    page.font(7.3, GREY)
    page.put(page.fit(tile.note, each - 3), inset, page.y + 14.5)
  })
  pdf.setTextColor(...INK)
  page.y += 22
}

// ── 2. What it is worth ────────────────────────────────────────────────────

function worth(page: Page, stock: StockAnalysis, metrics: Metrics) {
  const price = stock.current_price
  if (!isPositive(price) || !isPositive(stock.valuation_base)) return
  page.title('What it is worth', 60)
  const caveat = insurerCaveat(metrics)
  const shares = isPositive(stock.market_cap) ? stock.market_cap / price : null
  const rows = ([['Cautious', stock.valuation_conservative], ['Middle', stock.valuation_base], ['Optimistic', stock.valuation_optimistic]] as const)
  page.table({
    head: [['Value', { content: 'A share', styles: right }, { content: 'Whole company', styles: right },
      { content: 'You pay per €1 of value', styles: right }, { content: 'Price would move', styles: right }]],
    body: rows.map(([name, value]) => {
      if (!isPositive(value)) return [{ content: name, styles: bold }, 'Not valued', '–', '–', '–']
      const exact = name === 'Middle' ? middleForSums(stock) : exactEnough(value)
      if (exact === null) return [{ content: name, styles: bold }, money(value), '–', '–', '–']
      const move = exact / price - 1
      return [{ content: name, styles: bold }, money(exact), shares ? money(exact * shares) : '–', costPerEuro(price, exact)!,
        { content: `${move >= 0 ? '+' : ''}${(move * 100).toFixed(0)}%`, styles: { textColor: caveat ? INK : move >= 0 ? GOOD : BAD } }]
    }),
    columnStyles: { 1: right, 2: right, 3: right, 4: right },
    after: 3,
  })
  page.paragraph(`Confidence in this value: ${lower(String(stock.valuation_confidence ?? 'not stated').toLowerCase())}. ` +
    `Confidence in the data behind it: ${String(stock.confidence_level ?? 'not stated').toLowerCase()}${num(stock.confidence_score) === null ? '' : ` (${score(stock.confidence_score)} out of 100)`}.`,
  { colour: GREY, after: 5 })

  const methods = methodsOf(metrics)
  if (methods.length) {
    page.heading('What each method says', 'Light bar: cautious to optimistic. Dark mark: middle.', 16 + methods.length * 7)
    methodRanges(page, methods.map(m => ({ name: METHOD_NAMES[m.method] ?? m.method, low: m.conservative, middle: m.base, high: m.optimistic })), price)
  }

  const expected = expectedReturn(stock)
  if (expected.value !== null) {
    page.heading('Expected return',
      `${percent(expected.value)} a year: ${percent(expected.fromPrice)} from the price reaching the middle value in 5 years, plus ${percent(expected.fromDividend)} in dividends${num(metrics.return_dividend_yield) === null ? ' (an average of past years)' : ''}${(expected.fromDividend ?? 0) >= DIVIDEND_CAP ? ', the most MOSEE counts' : ''}. ` +
      'The table shows the price part alone, for each value and for a faster or slower wait.', 34)
    page.table({
      head: [['If the price reaches', ...RETURN_YEARS.map(years => ({ content: `in ${years} years`, styles: right }))]],
      body: returnTable(stock).map(row => [
        { content: `${row.name} value, ${money(row.worth)}`, styles: bold },
        ...row.returns.map(value => ({ content: `${percent(value)} a year`, styles: { ...right, textColor: value >= MINIMUM_RETURN ? GOOD : value < 0 ? BAD : INK } })),
      ]),
      after: 2.5,
    })
    page.paragraph(`Green is ${MINIMUM_RETURN * 100}% a year or more. Nobody knows when, or whether, a price reaches its value.`, { size: 8, colour: GREY, after: 5 })
  }

  const parts = moseeParts(stock, metrics.earnings_equity)
  if (parts) {
    page.heading('MOSEE score', '1 is priced correctly. 2 is €2 of value for every €1 you pay.')
    page.table({
      head: [['Part', { content: 'Score', styles: right }, 'What it means']],
      body: [
        [{ content: 'MOSEE score', styles: bold }, { content: formatMosee(parts.score), styles: bold },
          isMoseeWarned(stock.verdict, stock.quality_grade) && parts.score >= 1 ? (stock.quality_grade === 'D' || stock.quality_grade === 'F' ? `High, but the business is graded ${stock.quality_grade}` : `High, but the stock is rated ${stock.verdict}`) : 'Both parts below, combined'],
        ['Margin of safety', formatMosee(parts.safety), `Worth about ${money(middleForSums(stock) ?? stock.valuation_base)}, costs ${money(price)}`],
        ['Earnings to equity', formatMosee(parts.earnings),
          `Earns ${(parts.earnings / FAIR_MULTIPLE * 100).toFixed(1)}c in a normal year for each €1 you pay. ${(100 / FAIR_MULTIPLE).toFixed(1)}c is fair`],
        ['On the cautious value', formatMosee(parts.cautious), `${Math.min(FAIR_MULTIPLE / parts.earnings, 999).toFixed(1)} years to earn back the price`],
      ],
      columnStyles: { 0: { cellWidth: 45 }, 1: { cellWidth: 18, ...right } },
    })
  }
}

function methodsOf(metrics: Metrics): Method[] {
  const details = metrics.valuation_range_details as { individual_valuations?: Method[] } | null | undefined
  return (details?.individual_valuations ?? []).filter(m =>
    [m.conservative, m.base, m.optimistic].every(value => num(value) !== null))
}

// ── 3. The business ────────────────────────────────────────────────────────

function business(page: Page, stock: StockAnalysis, metrics: Metrics) {
  page.title('The business', 60)
  const quality = qualityView(metrics)
  if (quality.rows.length) {
    page.heading(quality.label === 'Quality' ? 'Business quality' : 'Composite score (value and quality together)',
      `Grade ${stock.quality_grade ?? '–'}${num(stock.quality_score) === null ? '' : `, ${score(stock.quality_score)} out of 100`}. ` +
      (quality.label === 'Quality' ? 'The share price plays no part in this score. The most heavily weighted parts are at the top.'
        : 'An older rating, from before price and quality were scored apart.'), 40)
    scoreBars(page, [...quality.rows].sort((a, b) => b.weight - a.weight))
    page.y += 5
  }

  const statements = (metrics.financial_statements ?? {}) as Record<string, Record<string, unknown> | undefined>
  const income = statements.income_statement ?? {}
  const cash = statements.cash_flow ?? {}
  const wide = (page.width - 8) / 2
  const tall = 46
  const at = (column: number) => ({ x: page.left + column * (wide + 8), y: page.y, width: wide, height: tall })
  if (series(income.revenue).length || series(income.net_income).length) {
    page.need(tall + 12)
    page.font(10.5, INK, 'bold')
    page.put('Up to 10 years of results', page.left, page.y + 2)
    page.y += 7
    yearChart(page, at(0), 'Revenue', [{ name: 'Revenue', points: series(income.revenue) }])
    yearChart(page, at(1), 'Net profit', [{ name: 'Net profit', points: series(income.net_income) }])
    page.y += tall + 4
    page.need(tall)
    yearChart(page, at(0), 'Profit kept from each $1 of sales', [
      { name: 'Gross', points: series(income.gross_margin) },
      { name: 'Operating', points: series(income.operating_margin) },
      { name: 'Net', points: series(income.net_margin) },
    ], { lines: true, share: true })
    yearChart(page, at(1), 'Cash it makes', [
      { name: 'Free cash flow', points: series(cash.free_cash_flow) },
      { name: 'Owner earnings', points: series(statements.owner_earnings?.owners_earnings) },
    ])
    page.y += tall + 6
  }

  const normal = 'normal_earnings' in metrics
  const compare = ([
    ['Profit for shareholders', normal ? metrics.normal_earnings : metrics.net_income_average, metrics.latest_common_income, money],
    ['Earnings per share', metrics.eps, metrics.latest_eps, money],
    ['Return on equity', normal ? metrics.normal_roe : metrics.roe, metrics.latest_roe, percent],
    ['Earnings yield', normal ? metrics.normal_earnings_yield : metrics.earnings_yield, metrics.latest_earnings_yield, percent],
    ['Owner earnings per share', metrics.owner_earnings_per_share, metrics.latest_owner_earnings_per_share, money],
  ] as [string, unknown, unknown, (value: unknown) => string][]).filter(([, a, b]) => num(a) !== null || num(b) !== null)
  if (compare.length) {
    page.heading('A normal year against the latest year',
      'MOSEE values the company on a normal year, so one very good or very bad year does not decide it.' +
      (metrics.profit_from_eps === true ? ' The latest profit is worked out from earnings per share. The full accounts are not out yet.' : ''))
    page.table({
      head: [['', { content: 'Normal year', styles: right }, { content: 'Latest year', styles: right }]],
      body: compare.map(([label, a, b, format]) => [label, format(a), format(b)]),
      columnStyles: { 1: right, 2: right },
    })
  }

  const filled = (list: [string, string][]) => list.filter(([, value]) => value !== '–')
  const strength = filled([
    ['Return on capital (ROIC)', percent(metrics.roic)], ['Sales growth a year', percent(metrics.sales_cagr)],
    ['Earnings growth a year', percent(metrics.earnings_growth)], ['Profit pattern', plain(String(metrics.earnings_classification ?? '–'))],
    ['Debt to equity', times(metrics.debt_to_equity, 2)],
  ])
  const cost = filled([
    ['Price to earnings, average year', times(metrics.pe_ratio)], ['Price to book', times(metrics.pb_ratio)],
    ['Price to earnings growth (PEG)', times(metrics.peg_ratio, 2)], ['Owner earnings yield', percent(metrics.owner_earnings_yield)],
    ['Current assets to current debts', times(metrics.current_ratio)],
  ])
  if (strength.length || cost.length) {
    page.heading('Key figures', '', 30)
    page.table({
      body: Array.from({ length: Math.max(strength.length, cost.length) }, (_, i) => [...(strength[i] ?? ['', '']), ...(cost[i] ?? ['', ''])]),
      columnStyles: { 0: { cellWidth: 55 }, 1: { cellWidth: 33, ...right, ...bold }, 2: { cellPadding: { left: 6, top: 1.35, bottom: 1.35, right: 1.5 } }, 3: { cellWidth: 30, ...right, ...bold } },
    })
  }

  const lenses = stock.perspectives ?? []
  if (lenses.length) {
    page.heading("How it scores on four investors' methods".replace('four', ['no', 'one', 'two', 'three', 'four', 'five'][lenses.length] ?? 'several'),
      'Each method looks at one side only. None of them is the MOSEE rating.', 24)
    page.table({
      head: [['Method', 'Grade', { content: 'Score', styles: right }, 'What it finds']],
      body: lenses.map(lens => [{ content: lens.philosopher || '–', styles: bold }, lens.grade || '–',
        num(lens.score) === null ? '–' : lens.score.toFixed(0), plain([lens.key_metric, insightText(lens.insight)].filter(Boolean).join('. ').replace(/\.\. /g, '. '))]),
      columnStyles: { 0: { cellWidth: 28 }, 1: { cellWidth: 16 }, 2: { cellWidth: 16, ...right } },
    })
  }
}

// ── 4. Safety, and what owners get back ────────────────────────────────────

function safety(page: Page, metrics: Metrics) {
  const rows = survivalRows(metrics)
  if (!rows.length) return
  page.title('Can it survive a bad spell?', 45)
  const saved = metrics.survival_checks as Record<string, unknown>
  page.table({
    head: [['Check', 'This company', 'Limit', 'Result']],
    body: rows.map(row => [{ content: row.name, styles: bold }, row.figure, row.limit, Page.result(row.result)]),
    columnStyles: { 0: { cellWidth: 72 }, 1: { cellWidth: 45 }, 3: { cellWidth: 22 } },
    after: 2.5,
  })
  const net = num(saved.net_debt)
  const cash = num(saved.cash_latest)
  const debt = num(saved.total_debt)
  const amounts = [
    cash === null ? '' : `Cash ${money(cash)}`,
    debt === null ? '' : `debt ${money(debt)}`,
  ].filter(Boolean).join(', ')
  // A bank's "net debt" leaves its borrowing out, so it is not shown.
  const after = net === null || metrics.is_unmodeled_financial === true ? ''
    : net <= 0 ? `With its investments it has ${money(-net)} more than it owes. ` : `After its cash and investments it still owes ${money(net)}. `
  page.paragraph(`${amounts ? `${amounts[0].toUpperCase()}${amounts.slice(1)}. ` : ''}${after}The debt checks use profit before interest, tax and depreciation. The interest check uses operating profit. "Not known" counts as not passed.`,
    { size: 8, colour: GREY, after: 6 })
}

/** Today's yield where MOSEE has it. Older ratings only have an average of past years. */
export function dividendNote(metrics: Metrics): string {
  const dividends = metrics.dividends as Dividends | null | undefined
  if (dividends) {
    const affordable = dividends.status === 'pays' ? cover(dividends) : null
    return dividends.yield_now == null ? noYield(dividends) ?? ''
      : `The dividend is ${percent(dividends.yield_now)} of the price a year.${affordable ? ` ${affordable.label} ${affordable.value}: ${affordable.detail}` : ''}`
  }
  return num(metrics.dividend_yield) === null ? '' : `Dividends in an average past year are ${percent(metrics.dividend_yield)} of today's price.`
}

function owners(page: Page, metrics: Metrics) {
  const prices = monthPrices(metrics.price_history_monthly)
  const dividends = series(metrics.historical_dividends)
  const buybacks = series(metrics.historical_net_buybacks)
  const shares = series(metrics.historical_shares_outstanding)
  const paid = typeof (metrics.dividends as Dividends | null | undefined)?.yield_now === 'number' || dividends.some(p => p.value !== 0) || buybacks.some(p => p.value !== 0)
  if (prices.length < 2 && !paid && shares.length < 2) return
  page.title('What owners have had', 70)

  if (prices.length > 1) {
    const currency = typeof metrics.stock_currency === 'string' ? metrics.stock_currency : null
    const last = prices[prices.length - 1]
    const peak = prices.reduce((best, p) => p.price > best.price ? p : best)
    const fall = 1 - last.price / peak.price
    page.heading(`Share price${currency ? ` in ${currency}` : ''}, by month`,
      (fall < 0.005 ? 'At its highest month in this chart.' : `${(fall * 100).toFixed(0)}% below its highest month here, ${month(peak.date)}.`), 60)
    priceChart(page, { x: page.left, y: page.y, width: page.width, height: 52 }, prices)
    page.y += 57
  }
  if (paid || shares.length > 1) {
    const priced = isPositive(metrics.market_cap as number | null)
    const facts = [
      priced || metrics.dividends ? dividendNote(metrics) : '',
      !priced || num(metrics.buyback_yield) === null ? '' : (metrics.buyback_yield as number) >= 0
        ? `Buybacks are ${percent(metrics.buyback_yield)}.` : `New shares sold are ${percent(-(metrics.buyback_yield as number))}, which dilutes owners.`,
    ].filter(Boolean).join(' ')
    page.heading('Paid back to owners', facts, 50)
    const wide = (page.width - 8) / 2
    yearChart(page, { x: page.left, y: page.y, width: wide, height: 44 }, 'Dividends and buybacks (below zero: shares sold)',
      [{ name: 'Dividends', points: dividends }, { name: 'Buybacks, less shares sold', points: buybacks }])
    yearChart(page, { x: page.left + wide + 8, y: page.y, width: wide, height: 44 }, 'Number of shares', [{ name: 'Shares', points: shares }],
      { format: value => axisMoney(value).replace('$', '') })
    page.y += 50
  }
}

const month = (date: string) => new Date(`${date.slice(0, 7)}-15T12:00:00Z`).toLocaleDateString('en-IE', { month: 'long', year: 'numeric' })

// ── 5. Competitors ─────────────────────────────────────────────────────────

/** The most getIndustryPeers returns. */
const PEERS_SHOWN = 10

function competitors(page: Page, stock: StockAnalysis, peers: StockAnalysis[]) {
  if (!peers.length || !named(stock.industry)) return
  page.title('Against its competitors', 60)
  const all = [stock, ...peers]
  const rows = all.map(peerRow)
  const footnotes = [
    rows.some(row => row[3] !== '–') ? 'Cost per €1 is what you pay for €1 of middle value.' : '',
    rows.some(row => row[6] !== '–') ? "P/E is on an average year's profit." : '',
    rows.some(row => row[4].endsWith('*')) ? 'A return marked * is not proven: a check on survival, profits or years of accounts is not passed.' : '',
    all.some(s => isInsurer(s.industry)) ? 'Insurers are not compared on value: reserves and solvency are not checked.' : '',
  ].filter(Boolean).join(' ')
  page.paragraph(`The ${peers.length === 1 ? 'other company' : `${peers.length === PEERS_SHOWN ? `${PEERS_SHOWN} highest-scoring` : `${peers.length} other`} companies`} MOSEE has rated in ${stock.industry}. ${stock.ticker} is first. ${footnotes}`,
    { colour: GREY, after: 2 })
  page.table({
    size: 8,
    head: [['Company', 'Rating', 'Quality', ...['Cost per €1', 'Return a year', 'Return on equity', 'P/E', 'Debt to equity', 'Company size'].map(content => ({ content, styles: right }))]],
    body: rows.map((row, i) => row.map(content => ({ content, styles: i ? {} : { ...bold, fillColor: [234, 242, 253] as Colour } }))),
    columnStyles: { 0: { cellWidth: 46 }, 1: { cellWidth: 25 }, ...Object.fromEntries([3, 4, 5, 6, 7, 8].map(i => [i, right])) },
  })
}

// ── 6. Scuttlebutt ─────────────────────────────────────────────────────────

const SIGNAL_COLOUR: Record<FafReport['signal'], Colour> = { warning: BAD, mixed: WARN, clean: GOOD, not_enough_found: GREY }

/** What FAF found, with the page and the words behind each point. */
function scuttlebutt(page: Page, { report, askedOn }: FafFindings) {
  const asked = askedOn.toLocaleDateString('en-IE', { day: 'numeric', month: 'long', year: 'numeric' })
  page.title('Scuttlebutt: what FAF found', 45)
  page.paragraph(`FAF is MOSEE's AI researcher. It was asked on ${asked}. MOSEE checks each quote against the page or search result FAF read, but not that FAF understood it. This never changes the rating.`,
    { size: 8.5, colour: GREY, after: 2 })
  page.paragraph(SIGNALS[report.signal], { size: 11, colour: SIGNAL_COLOUR[report.signal], bold: true, after: 0.5 })
  page.paragraph(report.headline, { size: 10, after: report.dropped ? 1 : 4 })
  if (report.dropped) {
    page.paragraph(`${report.dropped} ${report.dropped === 1 ? 'claim was' : 'claims were'} removed because the quote was not found. The summary above may still lean on ${report.dropped === 1 ? 'it' : 'them'}.`,
      { size: 8, colour: GREY, after: 4 })
  }
  const claims = (heading: string, list: FafClaim[]) => {
    if (!list.length) return
    page.heading(heading)
    for (const claim of list) {
      // The point, its source and the start of its quote stay on one page.
      page.need(16)
      page.paragraph(claim.text, { after: 0.4 })
      const source = canPrint(claim.source_name) ? claim.source_name : new URL(claim.url).hostname
      page.link(`${SOURCE_KINDS[claim.source_kind]}: ${source}, ${claim.date}`, claim.url)
      page.paragraph(`${canPrint(claim.quote) ? `“${claim.quote}”` : 'The quote is in letters this PDF cannot print. Open the link to read it.'}${claim.quote_checked === false ? ' (MOSEE could not check this quote.)' : ''}`, { size: 8, colour: GREY, after: 2.8 })
    }
  }
  claims('Reasons not to buy', report.reasons_against)
  claims('Reasons to like it', report.reasons_for)
  claims("What MOSEE's figures may miss", report.mosee_may_miss)
  if (report.unknowns.length) {
    page.heading('What FAF could not find')
    for (const unknown of report.unknowns) page.paragraph(unknown, { after: 1.2 })
    page.y += 2
  }
  if (report.who_to_ring.length) {
    page.heading('Who to ring')
    page.table({
      body: report.who_to_ring.map(({ who, question }) => [{ content: who, styles: bold }, question]),
      columnStyles: { 0: { cellWidth: 50 } },
    })
  }
}

// ── 7. The figures ─────────────────────────────────────────────────────────

function figures(page: Page, stock: StockAnalysis, metrics: Metrics) {
  const table = statementTable(metrics)
  const methods = methodsOf(metrics)
  const projections = projectionRows(metrics)
  if (!table.rows.length && !methods.length && !projections.rows.length) return
  page.title('The figures behind it', 70)
  if (table.rows.length) {
    page.heading('Accounts', `In ${table.unit}. A dash means no figure was reported to MOSEE's source.`)
    page.table({
      size: 7.3,
      head: [['', ...table.years.map(year => ({ content: String(year), styles: right }))]],
      body: table.rows.map(row => row.heading
        ? [{ content: row.name, colSpan: table.years.length + 1, styles: { ...bold, fillColor: WASH } }]
        : [row.name, ...row.cells]),
      columnStyles: { 0: { cellWidth: 34 }, ...Object.fromEntries(table.years.map((_, i) => [i + 1, right])) },
      styles: { cellPadding: { top: 1, bottom: 1, left: 1.2, right: 1.2 } },
    })
  }

  const workings = methods.map(method => [
    { content: METHOD_NAMES[method.method] ?? method.method, styles: bold },
    money(method.conservative), { content: money(method.base), styles: bold }, money(method.optimistic),
    lower(method.confidence?.toLowerCase() || '–'), working(method),
  ])
  if (workings.length) {
    page.heading('How each value was worked out', 'Values are per share.', 30)
    page.table({
      size: 7.8,
      head: [['Method', { content: 'Cautious', styles: right }, { content: 'Middle', styles: right }, { content: 'Optimistic', styles: right }, 'Confidence', 'Working']],
      body: workings,
      columnStyles: { 0: { cellWidth: 34 }, 1: { cellWidth: 17, ...right }, 2: { cellWidth: 17, ...right }, 3: { cellWidth: 18, ...right }, 4: { cellWidth: 20 } },
      styles: { valign: 'top' },
    })
  }

  if (projections.rows.length) {
    page.heading("MOSEE's 10-year projections", `In ${projections.unit}, for the whole company. "Today" is what that year's money is worth now. ${projections.note}`, 30)
    page.table({
      size: 7,
      head: [['Year', ...projections.years.map(year => ({ content: String(year), styles: right })), { content: 'Total', styles: right }]],
      body: projections.rows.map(row => [row.name, ...row.cells, { content: row.total, styles: bold }]),
      columnStyles: { 0: { cellWidth: 36 }, ...Object.fromEntries([...projections.years, 0].map((_, i) => [i + 1, right])) },
      styles: { cellPadding: { top: 1, bottom: 1, left: 1, right: 1 } },
    })
  }
}

/** One method's working: the engine's saved steps, or the inputs of its middle case. */
function working(method: Method): string {
  const saved = method.assumptions ?? {}
  if (Array.isArray(saved.calculation_chain)) {
    return saved.calculation_chain.map(step => String(step)
      .replace(/ -> /g, ', so ').replace(/^Conservative = /, 'Cautious = ').replace(/^Base Value = /, 'Middle = ')
      .replace(/\bBase\b/g, 'Middle').replace(/BVPS/g, 'book value a share ')).join('\n')
  }
  const middle = (saved.scenarios as Record<string, Record<string, unknown>> | undefined)?.base
  if (middle?.owner_earnings != null) {
    return `Owner earnings ${money(middle.owner_earnings)} a share, growing ${middle.growth} a year, for a return of ${middle.required_return}`
  }
  if (middle?.terminal_pv_per_share != null && num(middle.value_per_share) !== null) {
    const later = num(middle.terminal_pv_per_share)
    return later === null ? '' : `${money((middle.value_per_share as number) - later)} from the next ${saved.years ?? 10} years of cash, ${money(later)} from the years after that`
  }
  return typeof saved.formula === 'string' ? saved.formula : ''
}

function projectionRows(metrics: Metrics) {
  const basis = (metrics.valuation_basis ?? {}) as Record<string, {
    inputs?: Record<string, unknown>; year_by_year?: Record<string, unknown>[]; total_present_value?: number
  } | null | undefined>
  const kinds = ([['Steady growth (PAD)', basis.pad], ['Trend line (DCF)', basis.dcf], ['Dividends', basis.pad_dividend]] as const)
    .flatMap(([name, kind]) => {
      const years = (kind?.year_by_year ?? []).slice(0, 10)
      const flows = years.map(year => num(year.future_cash_flow ?? year.projected_cash_flow ?? year.future_cf))
      return flows.some(flow => flow !== null && flow !== 0) ? [{ name, years, flows, total: kind?.total_present_value, inputs: kind?.inputs ?? {} }] : []
    })
  const largest = Math.max(0, ...kinds.flatMap(kind => kind.flows.map(flow => Math.abs(flow ?? 0))))
  const [unit, size] = largest >= 1e10 ? ['$ billion', 1e9] : ['$ million', 1e6]
  const show = (value: unknown) => num(value) === null ? '–'
    : ((value as number) / size).toLocaleString('en-US', { maximumFractionDigits: 1, minimumFractionDigits: 1 })
  const rate = num(kinds[0]?.inputs.discount_rate)
  const growth = num(basis.pad?.inputs?.growth_rate)
  return {
    unit,
    years: Array.from({ length: Math.max(0, ...kinds.map(kind => kind.years.length)) }, (_, i) => i + 1),
    note: [growth === null ? '' : `Growth used: ${percent(growth)} a year.`, rate === null ? '' : `Discount rate: ${percent(rate, 0)} a year.`].filter(Boolean).join(' '),
    rows: kinds.flatMap(kind => [
      { name: kind.name, cells: kind.flows.map(show), total: '' },
      { name: '   Today', cells: kind.years.map(year => show(year.present_value)), total: show(kind.total) },
    ]),
  }
}

// ── 7. Notes ───────────────────────────────────────────────────────────────

function notes(page: Page, stock: StockAnalysis, now: Date) {
  page.heading('What the words mean', '', 45)
  page.table({
    size: 8,
    body: [
      ['Cautious, middle, optimistic value', 'Three estimates of what a share is worth. The buy price comes from them.'],
      ['Cost per €1 of value', "Today's price divided by the middle value. 50c means you pay half of what MOSEE thinks it is worth."],
      ['Expected return', 'What you would make a year if the price reached the middle value in 5 years, plus dividends. It is a sum, not a promise.'],
      ['Owner earnings', 'Net profit, plus depreciation, less average capital spending: the cash an owner could take out.'],
      ['Quality', 'Grades A to F for the business alone. C or better is needed for a buy.'],
    ].map(([term, meaning]) => [{ content: term, styles: bold }, meaning]),
    columnStyles: { 0: { cellWidth: 55 } },
    after: 4,
  })
  page.paragraph(`Made by MOSEE on ${now.toLocaleDateString('en-IE', { day: 'numeric', month: 'long', year: 'numeric' })} from the rating of ${stock.ticker} saved on ` +
    `${new Date(stock.analysis_date).toLocaleDateString('en-IE', { day: 'numeric', month: 'long', year: 'numeric' })}. The price is the last one MOSEE had at that time. MOSEE looks at companies as 5 to 10 year investments. ` +
    'This report is for information only and is not financial advice. Figures can be wrong or out of date. Do your own research before you invest.',
  { size: 8, colour: GREY, after: 0 })
}
