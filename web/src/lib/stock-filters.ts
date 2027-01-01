/**
 * The filters behind every list page: what each one means, how it is written in the web
 * address, and how many stocks each choice would leave.
 */

import { DOUBLER_RETURN, hasDoublerFigures, returnDoubts, VERDICT_PRIORITY, type ListStock, type QualityGrade } from '../types/mosee.ts'
import { costPerOne } from './buy-range.ts'
import { CAP_SIZES, capSizeLabel } from './cap-size.ts'
import { searchStocksAndIndustries } from './search.ts'
import { known, sectorOf } from './sectors.ts'
import { GRADES, type SortField } from './stock-sort.ts'

export type Screen = '' | 'doubler' | 'capitulation'
export type Status = '' | 'analyzed' | 'unanalyzed'

/** Limits on the figures. A one-tap button sets all of these at once. */
export interface Limits {
  screen: Screen
  mosee: number | null // at least
  grade: QualityGrade | '' // or better
  returns: number | null // at least, % a year
  confidence: number | null // at least
  mos: number | null // at most, cents paid for each 1 of middle value
}

/** Several choices may be picked in each; an empty list means any. */
export interface Choices {
  rating: string[]
  country: string[]
  sector: string[]
  industry: string[]
  size: string[]
}

export interface Filters extends Limits, Choices {
  q: string
  status: Status
  /** Show the stocks that reach the return but fail MOSEE's checks, instead of those that pass. */
  held: boolean
}

export const NO_LIMITS: Limits = { screen: '', mosee: null, grade: '', returns: null, confidence: null, mos: null }
export const NO_FILTERS: Filters = {
  ...NO_LIMITS, q: '', status: '', held: false, rating: [], country: [], sector: [], industry: [], size: [],
}

export const NUMBER_LIMITS = ['mosee', 'returns', 'confidence', 'mos'] as const
export type NumberLimit = (typeof NUMBER_LIMITS)[number]
export const CHOICES = ['rating', 'country', 'sector', 'industry', 'size'] as const
export type Choice = (typeof CHOICES)[number]

/** The steps offered for each limit. An address may hold any other positive number. */
export const STEPS: Record<NumberLimit, number[]> = {
  mosee: [0.5, 0.75, 1, 1.25, 1.5, 2, 3, 5],
  returns: [5, 10, 15, 20, 25, 30],
  confidence: [50, 60, 70, 80, 90],
  mos: [35, 50, 75, 100, 150],
}

/** The grade a stock must reach. F or better would be every graded stock. */
export const GRADE_STEPS = GRADES.slice(0, -1)

interface Quick {
  key: string
  label: string
  hint: string
  limits: Limits
}

export const QUICK: Quick[] = [
  { key: 'good-cheap', label: 'Good and cheap', hint: 'MOSEE 1.5+, grade B or better', limits: { ...NO_LIMITS, mosee: 1.5, grade: 'B' } },
  { key: 'two-for-one', label: 'Two for one', hint: 'MOSEE 2+, grade C or better', limits: { ...NO_LIMITS, mosee: 2, grade: 'C' } },
  { key: 'twenty', label: '20% a year', hint: 'Your minimum return, checks passed', limits: { ...NO_LIMITS, returns: 20 } },
  { key: 'doubler', label: 'Doubler', hint: `${(DOUBLER_RETURN * 100).toFixed(2)}%+ a year, below cautious value`, limits: { ...NO_LIMITS, screen: 'doubler' } },
  { key: 'fallen', label: 'Fallen hard', hint: 'Price fell more than earning power', limits: { ...NO_LIMITS, screen: 'capitulation' } },
]

const LIMIT_NAMES = Object.keys(NO_LIMITS) as (keyof Limits)[]

export function activeQuick(filters: Filters): Quick | undefined {
  return QUICK.find(quick => LIMIT_NAMES.every(name => quick.limits[name] === filters[name]))
}

/** The best order for the limits in use, or null for the page's own. */
export function sortFor({ screen, returns, mosee }: Limits): SortField | null {
  if (screen === 'capitulation') return 'qc_low'
  if (screen === 'doubler' || returns != null) return 'implied_return'
  return mosee != null ? 'mosee' : null
}

/** Figures a page may not normally show, but a filter in use depends on. */
export function extraFields({ screen, returns, confidence }: Limits): SortField[] {
  return [
    ...(returns != null || screen === 'doubler' ? ['implied_return'] as const : []),
    ...(screen === 'capitulation' ? ['qc_low', 'qc_drawdown'] as const : []),
    ...(confidence != null || screen === 'doubler' ? ['confidence'] as const : []),
  ]
}

const hasReturnLimit = (filters: Filters) => filters.returns != null || filters.screen === 'doubler'

export function isFiltered(filters: Filters): boolean {
  return Boolean(filters.q || filters.status || CHOICES.some(name => filters[name].length) ||
    LIMIT_NAMES.some(name => filters[name] !== NO_LIMITS[name]))
}

// ─── The web address ───────────────────────────────────────────────────────

const positive = (text: string | null) => {
  const value = Number(text)
  return Number.isFinite(value) && value > 0 ? value : null
}
const oneOf = <T extends string>(text: string | null, allowed: readonly T[]): T | '' =>
  allowed.find(value => value === text) ?? ''

/** Anything in the address that is not a filter MOSEE knows is ignored. */
export function readFilters(params: URLSearchParams): Filters {
  const filters: Filters = {
    q: params.get('q') ?? '',
    screen: oneOf(params.get('screen'), ['doubler', 'capitulation']),
    mosee: positive(params.get('mosee')),
    grade: oneOf(params.get('grade'), GRADE_STEPS),
    returns: positive(params.get('returns')),
    confidence: positive(params.get('confidence')),
    mos: positive(params.get('mos')),
    rating: [], country: [], sector: [], industry: [], size: [],
    status: oneOf(params.get('status'), ['analyzed', 'unanalyzed']),
    held: false,
  }
  // Repeated, not comma-separated: some industries have commas in their names.
  for (const name of CHOICES) filters[name] = [...new Set(params.getAll(name).filter(Boolean))]
  filters.held = params.get('held') === '1' && hasReturnLimit(filters)
  return filters
}

export function writeFilters(params: URLSearchParams, filters: Filters) {
  for (const name of Object.keys(NO_FILTERS) as (keyof Filters)[]) {
    params.delete(name)
    const value = filters[name]
    if (Array.isArray(value)) value.forEach(item => params.append(name, item))
    else if (value === true) params.set(name, '1')
    else if (value) params.set(name, String(value))
  }
  if (!hasReturnLimit(filters)) params.delete('held')
}

// ─── What each filter means ────────────────────────────────────────────────

// Fallen hard ("Quality Capitulation"): a separate screen, not a loosened Doubler. It hunts
// price-fundamentals divergence and deliberately admits currently loss-making
// companies, which the Doubler cannot see at all (implied_annual_return is
// built on projected earnings). It gates on qc_low, the CONSERVATIVE end of the
// normalisation interval, because for an owner who never sells, the right ranking
// is by the branch you cannot exit from.
const QC_MIN_SCORE = 45
const QC_MIN_DRAWDOWN = 0.30
const QC_MAX_DRAWDOWN = 0.85
const QC_MIN_STATEMENT_YEARS = 6

export function meetsCapitulation(s: ListStock): boolean {
  // 'excluded' and 'insufficient_data' are deliberate refusals, not low scores:
  // they never appear in the screen.
  if (s.qc_status !== 'scored') return false
  if (s.qc_low == null || s.qc_low < QC_MIN_SCORE) return false
  if (s.qc_drawdown == null) return false
  if (s.qc_drawdown < QC_MIN_DRAWDOWN || s.qc_drawdown > QC_MAX_DRAWDOWN) return false
  return s.qc_statement_years == null || s.qc_statement_years >= QC_MIN_STATEMENT_YEARS
}

const gradeRank = (grade: QualityGrade | null) => (grade ? GRADES.indexOf(grade) : GRADES.length)
const reachesGrade = (s: ListStock, grade: QualityGrade) => gradeRank(s.quality_grade) <= GRADES.indexOf(grade)

const reaches: Record<NumberLimit, (s: ListStock, limit: number) => boolean> = {
  mosee: (s, limit) => s.mosee_score != null && s.mosee_score >= limit,
  returns: (s, limit) => s.implied_annual_return != null && s.implied_annual_return >= limit / 100,
  confidence: (s, limit) => s.confidence_score != null && s.confidence_score >= limit,
  // Below zero means a negative value, which is not a low price.
  mos: (s, limit) => (costPerOne(s) ?? Infinity) <= limit / 100,
}

const choiceOf: Record<Choice, (s: ListStock) => string | null> = {
  rating: s => s.verdict,
  country: s => known(s.country),
  sector: s => sectorOf(s.industry),
  industry: s => known(s.industry),
  size: s => capSizeLabel(s.cap_size) ?? known(null),
}

const statusOf = (s: ListStock): Status => (s.analyzed === false ? 'unanalyzed' : 'analyzed')

type Test = [name: string, passes: (s: ListStock) => boolean]

function limitTests({ screen, mosee, grade, returns, confidence, mos }: Limits): Test[] {
  const tests: Test[] = []
  if (screen) tests.push(['screen', screen === 'doubler' ? hasDoublerFigures : meetsCapitulation])
  if (grade) tests.push(['grade', s => reachesGrade(s, grade)])
  const limits = { mosee, returns, confidence, mos }
  for (const name of NUMBER_LIMITS) {
    const limit = limits[name]
    if (limit != null) tests.push([name, s => reaches[name](s, limit)])
  }
  return tests
}

function otherTests(filters: Filters): Test[] {
  const tests: Test[] = []
  if (filters.status) tests.push(['status', s => statusOf(s) === filters.status])
  for (const name of CHOICES) {
    if (filters[name].length === 0) continue
    const chosen = new Set(filters[name])
    tests.push([name, s => chosen.has(choiceOf[name](s) ?? '')])
  }
  return tests
}

export interface FilterResult<T> {
  matches: T[]
  /**
   * How many stocks each choice would leave, with every other filter as it is.
   * Keyed by filter, then by option. `returnsOther` and `quickHeld` count the stocks that
   * MOSEE's checks would keep out, so a choice that leaves only those can still be made.
   */
  counts: Record<string, Map<string, number>>
  /**
   * Set when a return limit is on: the stocks on the other side of MOSEE's checks from the
   * ones shown, and why the ones held back were held back. A stock can have several reasons.
   */
  checks: { other: number; reasons: [string, number][] } | null
}

/**
 * Every stock that passes, and in the same pass the count beside every option. `meant` are the
 * tickers Yahoo gives for a search that is not in our list, such as the German code NOV1.
 */
export function applyFilters<T extends ListStock>(stocks: T[], filters: Filters, meant: string[] = []): FilterResult<T> {
  const named = searchStocksAndIndustries(stocks, filters.q)
  const found = named.length > 0 ? named : stocks.filter(stock => meant.includes(stock.ticker.toUpperCase()))
  const others = otherTests(filters)
  const tests = [...others, ...limitTests(filters)]
  const returnLimit = hasReturnLimit(filters)

  const matches: T[] = []
  const counts: FilterResult<T>['counts'] = {}
  const add = (filter: string, option: string | number) => {
    counts[filter] ??= new Map()
    counts[filter].set(String(option), (counts[filter].get(String(option)) ?? 0) + 1)
  }
  let other = 0
  const reasons = new Map<string, number>()

  for (const stock of found) {
    let failed: string | null = null
    let failures = 0
    for (const [name, passes] of tests) {
      if (passes(stock)) continue
      failed = name
      if (++failures > 1) break
    }
    if (failures > 1) continue
    const doubts = returnDoubts(stock)
    // On the other side of MOSEE's checks from the stocks being shown.
    const otherSide = (doubts.length > 0) !== filters.held
    const kept = !returnLimit || !otherSide
    if (failures === 0) {
      if (kept) matches.push(stock)
      else other += 1
      if (returnLimit) for (const doubt of doubts) reasons.set(doubt, (reasons.get(doubt) ?? 0) + 1)
    }

    // A stock that fails only one filter would appear if that filter were changed, so it
    // counts beside that filter's options and nowhere else.
    const open = (name: string) => (failures === 0 || failed === name) && (kept || name === 'returns')
    if (open('status')) add('status', statusOf(stock))
    for (const name of CHOICES) {
      const value = choiceOf[name](stock)
      if (open(name) && value) add(name, value)
    }
    if (open('grade')) for (const step of GRADE_STEPS) if (reachesGrade(stock, step)) add('grade', step)
    for (const name of NUMBER_LIMITS) {
      if (!open(name)) continue
      // Setting a return also switches the checks on, so its counts must allow for them.
      const counted = name === 'returns' && otherSide ? 'returnsOther' : name
      for (const step of new Set([...STEPS[name], ...(filters[name] != null ? [filters[name]] : [])])) {
        if (reaches[name](stock, step)) add(counted, step)
      }
    }
  }

  // A one-tap button replaces the limits and keeps the rest, such as the country.
  for (const quick of QUICK) {
    const quickTests = [...others, ...limitTests(quick.limits)]
    const checked = hasReturnLimit({ ...filters, ...quick.limits })
    for (const stock of found) {
      if (!quickTests.every(([, passes]) => passes(stock))) continue
      add(checked && returnDoubts(stock).length > 0 ? 'quickHeld' : 'quick', quick.key)
    }
  }

  return {
    matches,
    counts,
    checks: returnLimit ? { other, reasons: [...reasons].sort((a, b) => b[1] - a[1]) } : null,
  }
}

const RATING_ORDER = Object.keys(VERDICT_PRIORITY)
// These stay listed at 0, so an empty result reads as "none today" and not as a missing option.
const ALWAYS_LISTED = ['STRONG BUY', 'BUY', 'ACCUMULATE']

/** The options for a filter: ratings and sizes in their own order, the rest by name, Unknown last. */
export function optionsFor(stocks: ListStock[], name: Choice): string[] {
  const values = new Set<string>()
  for (const stock of stocks) {
    const value = choiceOf[name](stock)
    if (value) values.add(value)
  }
  if (name === 'rating') return RATING_ORDER.filter(rating => values.has(rating) || ALWAYS_LISTED.includes(rating))
  if (name === 'size') return [...CAP_SIZES.filter(size => values.has(size)), ...[...values].filter(size => !CAP_SIZES.includes(size))]
  const unknown = known(null)
  return [...values].sort((a, b) => Number(a === unknown) - Number(b === unknown) || a.localeCompare(b))
}
