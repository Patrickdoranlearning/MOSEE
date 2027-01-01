/**
 * The questions readers kept asking FAF, answered from what MOSEE has saved. The stock page
 * shows these, and FAF is given the same lines, so the two cannot disagree.
 * Nothing here rates or values a stock.
 */

import { isInsurer, OLD_RULES, type Dividends, type NewestResults, type Perspective, type StockAnalysis, type VerdictRationale } from '../types/mosee.ts'
import { readAmount } from './read-amount.ts'
import { customersMoneyNote, gateResult, insightText, money, num, percent, plain, series, type Metrics } from './report/facts.ts'

const BIG_FALL = -0.25
/** A change smaller than this is called flat. */
const FLAT = 0.02
/** A jump in profit this big, without one in sales, is often a one-off gain. */
const JUMP = 0.5
const SALES_JUMP = 0.2
/** How much dearer a stock must look on its newest profit before the page says so. */
const DEARER = 1.25

const positive = (value: unknown) => {
  const n = num(value)
  return n !== null && n > 0 ? n : null
}

/** "2026-09-30" as "30 September 2026". */
export const longDay = (day: string) =>
  new Date(`${day}T00:00:00Z`).toLocaleDateString('en-IE', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' })
const longMonth = (month: string) =>
  new Date(`${month}-01T00:00:00Z`).toLocaleDateString('en-IE', { month: 'long', year: 'numeric', timeZone: 'UTC' })

const change = (growth: number) =>
  Math.abs(growth) < FLAT ? 'about the same' : `${growth < 0 ? 'down' : 'up'} ${percent(Math.abs(growth), 0)}`

/** As `_UNMODELED_FINANCIAL_EXACT` in MOSEE/sectors.py. */
const FINANCIAL = ['Real Estate Services', 'Capital Markets', 'Financial Conglomerates', 'Financial Data & Stock Exchanges', 'Asset Management', 'Credit Services', 'Mortgage Finance']

/**
 * Banks, insurers and property: a multiple of profit does not value them, and deposits are not
 * debt. A rating saved without an industry has no flag, so the industry filled in since counts too.
 */
export const isFinancial = ({ all_metrics, industry }: Pick<StockAnalysis, 'all_metrics' | 'industry'>) =>
  all_metrics?.is_unmodeled_financial === true || isInsurer(industry)
  || (!!industry && (/^(Banks|REIT - |Real Estate - )/.test(industry) || FINANCIAL.includes(industry)))

/**
 * What is left for ordinary shareholders, as Yahoo's 12-month figure is. Saved as unknown, it stays
 * unknown: total profit would be too high. Only ratings from before it was saved use total profit.
 */
export const lastYearProfit = (metrics: Metrics) =>
  num('latest_common_income' in metrics ? metrics.latest_common_income : metrics.net_income_latest)

/** The price of every share together, on the share count the saved price to earnings uses. */
export function wholeCompany(stock: StockAnalysis): { price: number; shares: number } | null {
  const price = positive(stock.current_price)
  const cap = positive(stock.market_cap)
  const shares = positive(stock.all_metrics?.shares_outstanding) ?? (price && cap ? cap / price : null)
  return price && shares ? { price: price * shares, shares } : null
}

export const newestOf = (metrics: Metrics) => (metrics.newest_results ?? null) as NewestResults | null

// ── How far has the price fallen? ──────────────────────────────────────────

export interface PriceMove {
  /** Against the price at the end of `from`, a year ago, and the highest month-end of the last five years. */
  year: { from: string; change: number } | null
  peak: { month: string; change: number } | null
  /** Cash handed out in one go since that peak, which lowers a price without any loss. */
  paidOut: string | null
}

export function priceMove(metrics: Metrics): PriceMove | null {
  const saved = Array.isArray(metrics.price_history_monthly) ? metrics.price_history_monthly as { date: string; price: number }[] : []
  const usable = saved.filter(month => positive(month?.price) !== null && /^\d{4}-\d{2}$/.test(month.date))
  const last = usable.at(-1)
  if (!last) return null
  const yearsBefore = (years: number) => `${Number(last.date.slice(0, 4)) - years}${last.date.slice(4)}`
  // By date, not by count: months can be missing.
  const months = usable.filter(month => month.date >= yearsBefore(5))
  if (months.length < 2) return null
  const yearAgo = yearsBefore(1)
  const then = months.find(month => month.date === yearAgo)
  const top = months.reduce((best, month) => (month.price > best.price ? month : best))

  const dividends = metrics.dividends as Dividends | null | undefined
  // The peak is a month-end price, so anything paid in that month had already left it.
  const since = (list: { date: string; value: number }[] | undefined) =>
    (list ?? []).filter(paid => paid.date.slice(0, 7) > top.date).reduce((sum, paid) => sum + paid.value, 0)
  const sure = since(dividends?.one_offs)
  const unsure = since(dividends?.ignored)
  const share = (sum: number) => percent(sum / top.price, 0)
  return {
    year: then ? { from: then.date, change: last.price / then.price - 1 } : null,
    peak: top === last ? null : { month: top.date, change: last.price / top.price - 1 },
    paidOut: top === last ? null
      : sure / top.price >= 0.05 ? `One-off dividends since then came to ${share(sure)} of that price. A price drops by what is paid out, so that part is not a loss.`
      : unsure / top.price >= 0.05 ? `Yahoo also lists a payment since then worth ${share(unsure)} of that price. If it was paid to shareholders, that part of the fall is not a loss. MOSEE could not confirm it.`
      : null,
  }
}

function priceLines(metrics: Metrics): string[] {
  const move = priceMove(metrics)
  if (!move) return []
  const lines: string[] = []
  // The chart counts a year back from today, so this says which month it counts from.
  if (move.year) lines.push(`Since the end of ${longMonth(move.year.from)}: ${change(move.year.change)}.`)
  if (move.peak && move.peak.change <= -FLAT) {
    lines.push(`Against its highest month-end in five years (${longMonth(move.peak.month)}): ${change(move.peak.change)}.`)
  }
  if (move.paidOut) lines.push(move.paidOut)
  const newest = newestOf(metrics)
  if (newest && !move.paidOut && move.year && move.year.change <= BIG_FALL) {
    lines.push(
      newest.profit_12m !== null && newest.profit_12m <= 0 ? 'The company made no profit over the last 12 months, so this is more than a change of mood.'
        : newest.profit_growth !== null && newest.profit_growth <= -0.1 ? 'Profit is falling too, so this is more than a change of mood.'
        : newest.profit_growth !== null && newest.profit_growth >= 0 ? 'Profit did not fall in the newest results, so these figures do not explain it. The news might.'
        : 'These figures do not explain it. The news might.')
  }
  return lines
}

// ── Has anything changed since the accounts? ───────────────────────────────

/** Cash less debt at the last accounts, as the accounts had it: customers' money is not taken out. */
function oldNetCash(metrics: Metrics): number | null {
  const { balance_sheet: sheet = {}, income_statement: income = {} } = (metrics.financial_statements ?? {}) as Record<string, Record<string, unknown> | undefined>
  const debt = series(sheet.total_debt).at(-1)
  const cash = series(sheet.cash_and_investments).at(-1)
  // Yahoo can have a year's profit before its balance sheet. Last year's cash is not this year's.
  return debt && cash && debt.year === cash.year && debt.year === num(income.latest_year) ? cash.value - debt.value : null
}

const cashWords = (value: number) => (value < 0 ? `${money(-value)} more debt than cash` : `${money(value)} more cash than debt`)

function sinceLines(stock: StockAnalysis): string[] {
  const metrics = (stock.all_metrics ?? {}) as Metrics
  const newest = newestOf(metrics)
  if (!newest) {
    return ['newest_results' in metrics ? 'Not known. Yahoo does not say what this company reported last.' : 'Not collected yet. It appears after the next refresh of this stock.']
  }
  if (!newest.newer) return [`Yahoo lists nothing newer than the year to ${longDay(newest.accounts_to)}, which MOSEE uses.`]
  const lines = [`Yes. Results to ${longDay(newest.as_of)} are out. MOSEE's rating and value use the year to ${longDay(newest.accounts_to)}.`]
  if (newest.sales_growth !== null) lines.push(`Sales in the newest quarter or half-year: ${change(newest.sales_growth)} on a year before.`)
  if (newest.profit_growth !== null) {
    const jump = newest.profit_growth >= JUMP && newest.sales_growth !== null && newest.sales_growth < SALES_JUMP
    lines.push(`Profit in the same months: ${change(newest.profit_growth)}.${jump ? ' Sales did not jump with it, so check for a one-off gain.' : ''}`)
  }
  const before = positive(lastYearProfit(metrics))
  if (newest.profit_12m !== null) {
    lines.push(`${newest.profit_12m < 0 ? `Loss over the last 12 months: ${money(-newest.profit_12m)}` : `Profit over the last 12 months: ${money(newest.profit_12m)}`}${before ? `, against a profit of ${money(before)} in the last full year` : ''}.`)
  }
  const old = oldNetCash(metrics)
  if (newest.net_cash !== null && !isFinancial(stock)) {
    const customers = customersMoneyNote(metrics)
    lines.push(`It now has ${cashWords(newest.net_cash)}${old !== null ? `. At the accounts it had ${cashWords(old)}` : ''}.${
      !customers ? '' : customers.startsWith('After') ? ' That counts money customers paid in advance, which MOSEE takes out of its own cash figures.' : " Some of that cash may be customers' money, paid in advance."}`)
  }
  return lines
}

// ── Is it as cheap as it looks? ────────────────────────────────────────────

export interface PriceToProfit { name: string; profit: number; times: number | null }

/** The same price against an average year, the last full year and the last 12 months. */
export function priceToProfit(stock: StockAnalysis): PriceToProfit[] {
  const metrics = (stock.all_metrics ?? {}) as Metrics
  const whole = wholeCompany(stock)
  if (!whole) return []
  const row = (name: string, value: unknown, saved: number | null = null) => {
    const profit = num(value)
    return profit === null ? [] : [{ name, profit, times: profit > 0 ? saved ?? whole.price / profit : null }]
  }
  return [
    ...row('An average year, which MOSEE uses', metrics.normal_earnings, positive(metrics.pe_ratio)),
    ...row('The last full year', lastYearProfit(metrics)),
    ...row('The last 12 months', newestOf(metrics)?.profit_12m),
  ]
}

export function cheapNote(rows: PriceToProfit[]): string | null {
  const [usual, latest] = [rows.find(row => row.name.startsWith('An average')), rows.find(row => row.name.startsWith('The last 12'))]
  if (!usual || !latest) return null
  if (latest.times === null) return 'It made no profit over the last 12 months, so a low figure from older profit is no sign that it is cheap.'
  return usual.times !== null && latest.times >= usual.times * DEARER
    ? 'It is dearer on its newest profit than on the average MOSEE uses.' : null
}

const timesWords = ({ times }: PriceToProfit) => (times === null ? 'none, it made no profit' : `${times.toFixed(1)} times`)

// ── Do the investors agree? ────────────────────────────────────────────────

/** Why four good marks do not make a BUY. */
export function perspectivesNote(stock: StockAnalysis): string | null {
  if (!stock.perspectives?.length || stock.verdict === OLD_RULES) return null
  const rationale = stock.all_metrics?.verdict_rationale as VerdictRationale | undefined
  const held = (rationale?.gates ?? []).filter(gate => gateResult(gate) !== 'pass').map(gate => gate.gate.toLowerCase())
  return `Each one is a simple test of the same yearly accounts, so several good marks are not several separate opinions. They do not set the rating. ${
    held.length ? `MOSEE rates it ${stock.verdict}, and these checks were not passed: ${held.join(', ')}.` : `MOSEE rates it ${stock.verdict}.`}`
}

// ── What would it have to earn? ────────────────────────────────────────────

export interface WhatIf { pays: number; earns: number; worth: number; perShare: number; upside: number; yearly: number | null }

/** What the company is worth at this profit and multiple, and what that makes a year. Dividends are left out. */
export function whatIf(cap: number, price: number, profit: number, multiple: number, years: number): WhatIf | null {
  if (![cap, price, profit, multiple, years].every(value => Number.isFinite(value) && value > 0)) return null
  const worth = profit * multiple
  return {
    pays: cap / profit, earns: profit / cap, worth, perShare: worth / cap * price,
    upside: worth / cap - 1, yearly: (worth / cap) ** (1 / years) - 1,
  }
}

/** A number typed into the calculator. Its sums are in dollars, so an amount in euro or pounds is asked for again. */
export const readDollars = (written: string) => (/[€£]/.test(written) ? null : readAmount(written))

/** The profit a year needed for the price to grow this much a year. */
export const profitNeeded = (cap: number, multiple: number, years: number, yearly: number) => cap * (1 + yearly) ** years / multiple

// ── Everything together ────────────────────────────────────────────────────

export interface QuickAnswer { question: string; lines: string[] }

export function quickAnswers(stock: StockAnalysis): { does: string | null; employees: number | null; answers: QuickAnswer[] } {
  const metrics = (stock.all_metrics ?? {}) as Metrics
  const does = typeof metrics.business_summary === 'string' ? metrics.business_summary : null
  return {
    does,
    employees: positive(metrics.employee_count),
    answers: [
      { question: 'How far has the price moved?', lines: priceLines(metrics) },
      { question: 'Has anything changed since its last accounts?', lines: sinceLines(stock) },
    ].filter(answer => answer.lines.length > 0),
  }
}

/** The same facts for FAF, one to a line. */
export function factsForFaf(stock: StockAnalysis): string[] {
  const metrics = (stock.all_metrics ?? {}) as Metrics
  const whole = wholeCompany(stock)
  const income = (metrics.financial_statements as { income_statement?: Record<string, unknown> } | undefined)?.income_statement ?? {}
  const years = (value: unknown) => series(value).slice(-5).map(({ year, value: amount }) => `${year} ${money(amount)}`).join(', ')
  const { does, employees, answers } = quickAnswers(stock)
  const line = (name: string, value: string | null | undefined) => (value ? [`${name}: ${value}`] : [])
  return [
    ...line('What it does', does),
    ...line('Employees', employees?.toLocaleString('en-US')),
    ...line('Whole company at this price', whole && money(whole.price)),
    ...line('Shares', whole && `${(whole.shares / 1e6).toFixed(1)} million`),
    ...line('Sales by year', years(income.revenue)),
    ...line('Profit by year (some years may be before preferred dividends)', years(income.net_income)),
    ...line('Price to earnings', priceToProfit(stock).map(row => `${row.name[0].toLowerCase()}${row.name.slice(1)}: ${timesWords(row)}`).join('; ')),
    ...answers.map(({ question, lines }) => `${question} ${lines.join(' ')}`),
    ...(stock.perspectives ?? []).map((view: Perspective) => `The page's ${view.philosopher} test: ${view.verdict}. ${plain(insightText(view.insight))}`),
  ]
}
