/**
 * What the PDF report says about a stock, worked out from its saved rating. No drawing here.
 * Nothing in this file rates or values a stock: it only words and rearranges saved figures.
 */

import {
  insurerCaveat, isInsurer, OLD_RULES, returnDoubts,
  type BusinessQualityBreakdown, type QualityBreakdown, type StockAnalysis, type VerdictRationale,
} from '../../types/mosee.ts'
import { hundredBecomes, MINIMUM_RETURN } from '../best-returns.ts'

export interface YearValue { year: number; value: number }
export type Metrics = Record<string, unknown>
export type Result = 'pass' | 'fail' | 'unknown'

export const num = (value: unknown): number | null =>
  typeof value === 'number' && Number.isFinite(value) ? value : null

const positive = (value: unknown): number | null => {
  const n = num(value)
  return n !== null && n > 0 ? n : null
}

const record = (value: unknown): Record<string, unknown> =>
  value !== null && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, unknown> : {}

/** A saved name, or null where the word "NaN" was saved in place of a missing one. */
export const named = (value: string | null | undefined): string | null =>
  value && value.toLowerCase() !== 'nan' ? value : null

/** One number per year, oldest first, with blanks and unusable figures left out. */
export function series(value: unknown): YearValue[] {
  if (!Array.isArray(value)) return []
  return value
    .map(point => ({ year: num(record(point).year), value: num(record(point).value) }))
    .filter((point): point is YearValue => point.year !== null && point.value !== null)
    .sort((a, b) => a.year - b.year)
}

// ── Wording ────────────────────────────────────────────────────────────────

/** Dollars, short: $1.33bn, -$81.4m, $18.69, $0.024. */
export function money(value: unknown): string {
  const n = num(value)
  if (n === null) return '–'
  const sign = n < 0 ? '-' : ''
  const size = Math.abs(n)
  for (const [unit, name] of [[1e12, 'tn'], [1e9, 'bn'], [1e6, 'm']] as const) {
    if (size >= unit) return `${sign}$${(size / unit).toFixed(size / unit >= 100 ? 0 : size / unit >= 10 ? 1 : 2)}${name}`
  }
  if (size >= 1000) return `${sign}$${Math.round(size).toLocaleString('en-US')}`
  return `${sign}$${size > 0 && size < 0.1 ? Number(size.toPrecision(2)) : size.toFixed(2)}`
}

export const percent = (value: unknown, digits = 1): string => {
  const n = num(value)
  return n === null ? '–' : `${(n * 100).toFixed(digits)}%`
}

export const times = (value: unknown, digits = 1): string => {
  const n = num(value)
  return n === null ? '–' : `${n.toFixed(digits)}x`
}

/**
 * What each €1 of value costs at the rated price: "33.1c", or "€4.38" once it is over €1.
 * Rounded up like the engine's own (`_cost`), so a price just over a limit never reads as meeting it.
 */
export function costPerEuro(price: unknown, worth: unknown): string | null {
  const p = positive(price)
  const w = positive(worth)
  if (p === null || w === null) return null
  const cost = p / w
  const cents = Math.ceil(Number((cost * 1000).toFixed(6))) / 10
  return cents < 100 ? `${cents.toFixed(1)}c` : `€${(Math.ceil(Number((cost * 100).toFixed(6))) / 100).toFixed(2)}`
}

/**
 * Values are saved to the cent, which is too coarse for a share worth a few cents: $0.016 is saved
 * as $0.02, and would look a fifth cheaper than it is. Below this, no sum is done on a saved value.
 */
const TOO_SMALL = 0.5
export const exactEnough = (worth: unknown): number | null => (num(worth) ?? 0) >= TOO_SMALL ? num(worth) : null

/** The middle value before it was rounded, read back out of the engine's own return where there is one. */
export function middleForSums(stock: StockAnalysis): number | null {
  const price = positive(stock.current_price)
  const { fromPrice } = expectedReturn(stock)
  if (num(stock.valuation_base) === null) return null
  return price === null || fromPrice === null ? exactEnough(stock.valuation_base) : price * (1 + fromPrice) ** 5
}

/** A score out of 100, rounded down like the engine's: 59.96 is not 60, which is enough to buy. */
export const score = (value: unknown): string => {
  const n = num(value)
  return n === null ? '–' : (Math.floor(Number((n * 10).toFixed(6))) / 10).toFixed(1)
}

const CHECK_NAMES: Record<string, string> = {
  'interest cover': 'interest cover',
  'current leverage': "debt against the latest year's profit",
  'normal leverage': "debt against a normal year's profit",
  'cash runway': 'cash runway',
}

const INPUT_NAMES: Record<string, string> = {
  ebit: 'operating profit', capex: 'capital spending', operating_cash_flow: 'operating cash flow',
  total_debt: 'total debt', cash_flow_net_income: 'net profit', depreciation: 'depreciation',
}

/** The engine's own notes in plain words. Only the wording changes, never a figure. */
export function plain(text: string): string {
  return text
    .replace(/survival (fail|unknown): (interest cover|current leverage|normal leverage|cash runway)/g,
      (_, result, check) => `${result === 'fail' ? 'Failed' : 'Not known'}: ${CHECK_NAMES[check]}`)
    .replace(/Normal leverage: pass \(at least as much cash as debt\)/g, 'At least as much cash and investments as debt')
    .replace(/MoS ratio (\d+(?:\.\d+)?)/g, (_, ratio) => `Price is ${Math.round(Number(ratio) * 100)}% of the cautious value`)
    .replace(/ (>|<=) (\d+\.\d+) threshold — trading (?:above|below) conservative intrinsic value/g,
      (_, sign, limit) => `, ${sign === '>' ? 'above' : 'within'} the ${Math.round(Number(limit) * 100)}% limit to buy`)
    .replace(/ <= \d+\.\d+ \(trading below intrinsic value\)/g, '')
    .replace(/ — (significantly overvalued|no margin of safety)$/g, ' ($1)')
    .replace(/\(MoS (\d+)%\)/g, '(price is $1% of the cautious value)')
    .replace(/ of conservative value/g, ' of the cautious value')
    .replace(/Quality score (\d+(?:\.\d+)?)(?:\/100)? (<|≥|>=) (\d+)(?: threshold)?/g,
      (_, got, sign, needed) => `Score ${got}/100, ${sign === '<' ? 'below' : 'meets'} the ${needed} needed`)
    .replace(/payback (\d+(?:\.\d+)?) yrs <= (\d+)/g, 'earns back its price in $1 years (limit $2)')
    .replace(/Years to payback (\d+(?:\.\d+)?) > (\d+) year threshold/g, 'takes $1 years to earn back its price, over the limit of $2')
    .replace(/^Confidence: (\w+) \(not SPECULATIVE\)$/g, (_, level) => `${level[0]}${level.slice(1).toLowerCase()} confidence in the value`)
    .replace(/Confidence (?:level )?is SPECULATIVE/g, 'Too little reliable data')
    .replace(/Too little reliable data\. Not enough reliable data to make/g, 'Too little reliable data to make')
    .replace(/^Excluded from the credible minimum but retained in the weighted mean: /, 'Left out of the cautious value, but counted in the middle value: ')
    .replace(/^(\d+) valuation methods \(>= (\d+)\)$/g, '$1 valuation methods. $2 are needed')
    .replace(/Sector not modelled — /g, 'MOSEE does not value this kind of company: ')
    .replace(/Sector not modelled$/g, 'MOSEE does not value this kind of company')
    .replace(/BUY side capped at WATCHLIST/g, 'It cannot be rated above WATCHLIST')
    .replace(/missing ([a-z_, ]+)/g, (_, inputs: string) =>
      `has no figure for ${inputs.split(', ').map(input => INPUT_NAMES[input] ?? input.replace(/_/g, ' ')).join(', ')}`)
    .replace(/\?\/\? yrs/g, 'not known')
    .replace(/-0\.0%/g, '0.0%')
    .replace(/≥\s?(\d+(?:\.\d+)?%?)/g, 'at $1 or more')
    .replace(/≤\s?(\d+(?:\.\d+)?%?)/g, 'at $1 or less')
}

/** The short forms in the quality notes, written out. */
const spelledOut = (text: string) => plain(text)
  .replace(/^ROE (\d+)\/(\d+) yrs/, 'Return on equity in $1 of $2 years')
  .replace(/^ROE\b/, 'Return on equity')
  .replace(/ROIC (\d+)\/(\d+) yrs/, 'return on capital in $1 of $2 years')
  .replace(/\bROIC\b/, 'return on capital')
  .replace(/^(Revenue|Sales) CAGR/, 'Sales growth').replace(/\bper-share\b/, 'per share')
  .replace(/^FCF conversion/, 'Profit turned into cash').replace(/\bD\/E\b/, 'debt to equity').replace(/\bIC\b/, 'interest cover')
  .replace(/\bCV (?=\d)/, 'swing in profits ').replace(/\bSGA\/Revenue\b/, 'overheads to sales').replace(/\/yr\b/g, ' a year')
  .replace(/\bn\/a\b/g, 'not known')

/** The letters the report's font holds: Latin, Greek and Cyrillic, less the few it lacks. */
const NOT_HELD = /[^\n\x20-\x7e\xa0-\u017f\u0192\u01fa-\u01ff\u0218-\u021b\u0384-\u038a\u038c\u038e-\u03a1\u03a3-\u03ce\u0400-\u045f€‘’“”–—•…≥≤]/g

/** Any other letter becomes its plain form, or "?". Figures keep their meaning: ⅓ is 1/3 and 10⁵ is 10^5. */
export function printable(text: string): string {
  return text.replace(/[−\u2010\u2011]/g, '-').replace(/\u200b/g, '').replace(/(?<=\d)(?=[\u2150-\u215e])/g, ' ').replace(/[\u2070\u2074-\u2079]+/g, power => `^${power.normalize('NFKD')}`)
    .replace(NOT_HELD, char => char.normalize('NFKD').replace(/\u2044/g, '/').replace(/[^\x20-\x7e]/g, '') || '?')
}

/** True when the words come out exactly as they are, spacing and joined letters aside. */
export const canPrint = (text: string) =>
  text.replace(/[−\s\u200b\u2010\u2011\ufb00-\ufb06]/g, '').search(NOT_HELD) === -1

/** Notes whose figure is not a real number ("inf%") say nothing, so they are left out. */
export const usableNotes = (notes: string[] | null | undefined): string[] =>
  (notes ?? []).filter(note => !/\b(inf|nan)\b/i.test(note)).map(plain)

// ── The decision ───────────────────────────────────────────────────────────

export interface ExpectedReturn {
  /** A year, or null where MOSEE states none. */
  value: number | null
  /** The part from the price reaching the middle value in 5 years. */
  fromPrice: number | null
  fromDividend: number | null
  hundredBecomes: number | null
  meetsMinimum: boolean
  doubts: string[]
  /** One sentence, whether there is a figure or not. */
  sentence: string
}

export const DIVIDEND_CAP = 0.1 // _DIVIDEND_YIELD_CAP in MOSEE/mosee_intelligence.py

/** The dividend part of the saved return. Older ratings counted an average of past years. */
const countedDividend = (metrics: Record<string, unknown>): number =>
  num(metrics.return_dividend_yield) ?? Math.max(0, Math.min(num(metrics.dividend_yield) ?? 0, DIVIDEND_CAP))

export function expectedReturn(stock: StockAnalysis): ExpectedReturn {
  const metrics = record(stock.all_metrics)
  const value = stock.verdict === OLD_RULES || insurerCaveat(metrics) ? null : num(stock.implied_annual_return)
  if (value === null) {
    return {
      value, fromPrice: null, fromDividend: null, hundredBecomes: null, meetsMinimum: false, doubts: [],
      sentence: stock.verdict === OLD_RULES ? 'No expected return until this rating is refreshed.'
        : num(stock.valuation_base) === null ? 'No expected return, because MOSEE has no value for this stock.'
        : 'No expected return: the figures are not reliable enough to state one.',
    }
  }
  const doubts = returnDoubts({ ...stock, return_screen: (metrics.return_screen ?? null) as never })
  const fromDividend = countedDividend(metrics)
  const becomes = hundredBecomes(value)
  const minimum = `${MINIMUM_RETURN * 100}% minimum`
  return {
    value, fromDividend, fromPrice: value - fromDividend, hundredBecomes: becomes, doubts,
    meetsMinimum: value >= MINIMUM_RETURN,
    sentence: `€100 becomes about €${becomes} in 5 years. ${value >= MINIMUM_RETURN ? 'Meets' : 'Below'} the ${minimum}.` +
      (doubts.length ? ` Still open: ${doubts.join(', ')}.` : ''),
  }
}

/** Return a year, before dividends, if the price reaches each value after 3, 5 or 10 years. */
export const RETURN_YEARS = [3, 5, 10]
export function returnTable(stock: StockAnalysis): { name: string; worth: number; returns: number[] }[] {
  const price = positive(stock.current_price)
  if (price === null || expectedReturn(stock).value === null) return []
  return ([['Cautious', exactEnough(stock.valuation_conservative)], ['Middle', middleForSums(stock)], ['Optimistic', exactEnough(stock.valuation_optimistic)]] as const)
    .flatMap(([name, worth]) => {
      return worth === null ? [] : [{ name, worth, returns: RETURN_YEARS.map(years => (worth / price) ** (1 / years) - 1) }]
    })
}

/** What the price has to do before this could be a buy. */
export function priceToBuy(stock: StockAnalysis): string {
  const price = positive(stock.current_price)
  const buy = positive(stock.buy_below_price)
  if (stock.verdict === OLD_RULES) return 'No buy price until this rating is refreshed.'
  if (price === null || buy === null) return 'MOSEE has no buy price for this stock.'
  if (price <= buy) return `The price is already at or below the buy price of ${money(buy)}.`
  const fall = (1 - buy / price) * 100
  return `The price would have to fall ${fall < 1 ? 'less than 1' : fall.toFixed(0)}%, to ${money(buy)}, to reach the buy price.`
}

export function rationaleOf(stock: StockAnalysis): VerdictRationale | undefined {
  return record(stock.all_metrics).verdict_rationale as VerdictRationale | undefined
}

/** The reason for the rating, without repeating the rating itself. */
export function verdictReason(stock: StockAnalysis): string {
  if (stock.verdict === OLD_RULES) {
    return 'The figures below were worked out under old rules. Do not act on them. The nightly update will replace them.'
  }
  const text = rationaleOf(stock)?.summary || String(record(stock.all_metrics).recommendation_text ?? '')
  const reason = plain(text.startsWith(`${stock.verdict}:`) ? text.slice(stock.verdict.length + 1).trim() : text)
  return reason ? reason[0].toUpperCase() + reason.slice(1) : 'No reason was saved with this rating.'
}

/** Advice saved with the rating. A stock with none gets none: the report never makes its own. */
export function actions(stock: StockAnalysis): string[] {
  const saved = (stock.action_items ?? []).map(plain)
  if (saved.length) return saved
  return [stock.verdict === 'INSUFFICIENT DATA' ? 'Do not act on this rating. There is too little reliable data.'
    : num(stock.valuation_base) === null ? 'None. MOSEE has no value for this stock.'
    : 'None saved with this rating.']
}

// ── Quality ────────────────────────────────────────────────────────────────

export interface QualityView {
  /** Ratings from before the price-free score hold a blend of price and quality under the same name. */
  label: 'Quality' | 'Composite'
  rows: { name: string; score: number; weight: number; detail: string; hasData: boolean }[]
}

export function qualityView(metrics: Metrics): QualityView {
  const business = metrics.business_quality_breakdown as BusinessQualityBreakdown | null | undefined
  if (business?.dimensions?.length) {
    return { label: 'Quality', rows: business.dimensions.map(d => ({ ...d, name: d.name === 'Dilution' ? 'Dilution (100 is none)' : d.name, detail: spelledOut(d.detail), hasData: d.has_data })) }
  }
  const blend = metrics.quality_breakdown as QualityBreakdown | null | undefined
  return { label: 'Composite', rows: (blend?.components ?? []).map(c => ({ ...c, detail: '', hasData: true })) }
}

// ── Survival ───────────────────────────────────────────────────────────────

/** Why the net cash shown may not be the company's own, or null. Saved from `own-cash-1` on. */
export function customersMoneyNote(metrics: Metrics): string | null {
  const saved = record(metrics.survival_checks)
  const { basis, doubtful, amount } = record(saved.customers_money)
  if (basis === 'reported') return 'After taking out money customers paid in advance'
  const debt = num(saved.net_debt)
  const couldBeAllOfIt = basis === 'ceiling' && debt !== null && debt < 0 && (num(amount) ?? 0) >= -debt
  return couldBeAllOfIt || (Array.isArray(doubtful) && doubtful.length) ? "May be customers' money, paid in advance" : null
}

/** A gate stopped only by a check nobody could settle did not fail. The saved text tells the two apart. */
export function gateResult(gate: { passed: boolean; detail: string }): Result {
  if (gate.passed) return 'pass'
  return /survival unknown:/.test(gate.detail) && !/survival fail:/.test(gate.detail) ? 'unknown' : 'fail'
}

export interface SurvivalRow { name: string; figure: string; limit: string; result: Result }

/** Limits as in MOSEE/scoring/quality_capitulation.py (`survival_checks`). The results are the saved ones. */
export function survivalRows(metrics: Metrics): SurvivalRow[] {
  const saved = record(metrics.survival_checks)
  const checks = record(saved.checks)
  if (!Object.keys(checks).length) return []
  const result = (name: string): Result => checks[name] === 'pass' || checks[name] === 'fail' ? checks[name] : 'unknown'
  const debt = num(saved.net_debt)
  const { doubtful } = record(saved.customers_money)
  const customers = (name: string) => Array.isArray(doubtful) && doubtful.includes(name)
  // A bank's cash is its customers' money, so its leverage is saved as not known. Say no more than that.
  const leverage = (name: string, value: unknown) =>
    customers(name) ? "May be customers' money" : debt !== null && debt <= 0 && result(name) === 'pass' ? 'More cash and investments' : times(value)
  const cash = num(saved.fcf_latest)
  const quarters = num(saved.runway_quarters)
  return [
    { name: 'Profit covers interest', result: result('interest cover'), limit: 'At least 1.5x',
      figure: num(saved.total_debt) === 0 ? 'No debt' : num(saved.interest_coverage) === null && result('interest cover') === 'pass' ? 'Estimated' : times(saved.interest_coverage) },
    { name: "Net debt against the latest year's profit", result: result('current leverage'), limit: 'At most 5x', figure: leverage('current leverage', saved.current_leverage) },
    { name: "Net debt against a normal year's profit", result: result('normal leverage'), limit: 'At most 3.5x', figure: leverage('normal leverage', saved.normal_leverage) },
    { name: 'Cash runway', result: result('cash runway'), limit: 'Makes cash, or 6 quarters',
      figure: customers('cash runway') ? "May be customers' money" : cash !== null && cash >= 0 ? 'Makes cash' : quarters !== null ? `${quarters.toFixed(1)} quarters` : '–' },
  ]
}

// ── Statements ─────────────────────────────────────────────────────────────

export interface StatementRow { name: string; cells: string[]; heading?: boolean }

/** The last `most` years side by side, in one unit, leaving out rows and years with nothing in them. */
export function statementTable(metrics: Metrics, most = 10): { unit: string; years: number[]; rows: StatementRow[] } {
  const statements = record(metrics.financial_statements)
  const income = record(statements.income_statement)
  const cash = record(statements.cash_flow)
  const balance = record(statements.balance_sheet)
  const groups: [string, [string, unknown, boolean?][]][] = [
    ['Profit', [
      ['Revenue', income.revenue], ['Gross profit', income.gross_profit], ['Operating profit', income.ebit],
      ['Net profit', income.net_income], ['Gross margin', income.gross_margin, true],
      ['Operating margin', income.operating_margin, true], ['Net margin', income.net_margin, true],
    ]],
    ['Cash', [
      ['Cash from operations', cash.operating_cash_flow], ['Capital spending', cash.capex],
      ['Free cash flow', cash.free_cash_flow], ['Depreciation', cash.depreciation],
      ['Owner earnings', record(statements.owner_earnings).owners_earnings],
    ]],
    ['Balance sheet', [
      ['Total assets', balance.total_assets], ['Total liabilities', balance.total_liabilities],
      ["Shareholders' equity", balance.stockholders_equity], ['Total debt', balance.total_debt],
      ['Cash and investments', balance.cash_and_investments],
    ]],
  ]
  const read = groups.map(([heading, lines]) => ({
    heading, lines: lines.map(([name, raw, share]) => ({ name, share, points: series(raw) })).filter(line => line.points.some(p => p.value !== 0)),
  })).filter(group => group.lines.length)

  const all = read.flatMap(group => group.lines)
  const years = [...new Set(all.flatMap(line => line.points.map(p => p.year)))].sort((a, b) => a - b).slice(-most)
  const largest = Math.max(0, ...all.filter(line => !line.share).flatMap(line => line.points.map(p => Math.abs(p.value))))
  const [unit, size] = largest >= 1e10 ? ['$ billion', 1e9] : ['$ million', 1e6]

  const rows = read.flatMap(({ heading, lines }) => {
    const shown = lines.map(line => {
      const byYear = new Map(line.points.map(p => [p.year, p.value]))
      return { name: line.name, cells: years.map(year => {
        const value = byYear.get(year)
        if (value === undefined) return '–'
        if (line.share) return percent(value, 0)
        return (value / size).toLocaleString('en-US', { maximumFractionDigits: 1, minimumFractionDigits: 1 })
      }) }
    }).filter(line => line.cells.some(cell => cell !== '–'))
    return shown.length ? [{ name: heading, cells: years.map(() => ''), heading: true }, ...shown] : []
  })
  return { unit, years, rows }
}

// ── Competitors ────────────────────────────────────────────────────────────

/** One line of the comparison. An insurer's value and return are left out, as in every list on the site. */
export function peerRow(stock: StockAnalysis): string[] {
  const metrics = record(stock.all_metrics)
  const expected = expectedReturn(stock)
  const insurer = isInsurer(stock.industry)
  const cost = insurer || stock.verdict === OLD_RULES ? null : costPerEuro(stock.current_price, middleForSums(stock))
  return [
    stock.company_name && stock.company_name !== stock.ticker ? `${stock.company_name} (${stock.ticker})` : stock.ticker,
    stock.verdict === OLD_RULES ? 'Old rules' : stock.verdict === 'INSUFFICIENT DATA' ? 'Too little data' : stock.verdict,
    // An older score blends in the price, so it is not a quality score to compare with.
    stock.quality_grade && qualityView(metrics).label === 'Quality' ? `${stock.quality_grade} ${score(stock.quality_score)}` : '–',
    cost ?? '–',
    insurer || expected.value === null ? '–' : `${percent(expected.value)}${expected.doubts.length ? '*' : ''}`,
    percent(metrics.roe, 0),
    positive(metrics.pe_ratio) === null ? '–' : num(metrics.pe_ratio)!.toFixed(1),
    num(metrics.debt_to_equity) === null ? '–' : num(metrics.debt_to_equity)!.toFixed(2),
    money(stock.market_cap),
  ]
}
