// MOSEE Stock Analysis Types

export type Verdict =
  | 'STRONG BUY'
  | 'BUY'
  | 'ACCUMULATE'
  | 'HOLD'
  | 'WATCHLIST'
  | 'REDUCE'
  | 'SELL'
  | 'AVOID'
  | 'INSUFFICIENT DATA'
  | 'Old rules, awaiting refresh'

export type QualityGrade = 'A+' | 'A' | 'B' | 'C' | 'D' | 'F'

// A stock in the universe file that MOSEE has not analysed yet
export interface PendingStock {
  ticker: string
  company_name: string | null
  industry: string | null
  country: string | null
  cap_size: string | null
}

// Row shape consumed by the Screener page (latest-per-ticker, screening fields)
export interface ScreenerRow {
  ticker: string
  company_name: string | null
  industry: string | null
  country: string | null
  cap_size: string | null
  analysis_date: string
  current_price: number | null
  verdict: Verdict
  quality_grade: QualityGrade | null
  quality_score: number | null
  margin_of_safety: number | null
  valuation_conservative: number | null
  valuation_base: number | null
  valuation_confidence: string | null
  confidence_score: number | null
  confidence_level: string | null
  implied_annual_return: number | null
  return_screen: {
    short_history: boolean
    research_capped: boolean
    survival_capped: boolean
  } | null
  // Quality Capitulation screen. qc_low is the conservative read and the screen's
  // sort key; qc_total is null until a person supplies the temporary-vs-permanent
  // judgment, so a ">80" band cannot be reached without the investigation.
  qc_mechanical: number | null
  qc_low: number | null
  qc_total: number | null
  qc_status: string | null
  qc_band: string | null
  qc_drawdown: number | null
  qc_statement_years: number | null
}

// 1.1487^5 ≈ 2.0 — i.e. priced to double over 5 years.
export const DOUBLER_RETURN = 0.1487
export const DOUBLER_MIN_CONFIDENCE = 50
export const DOUBLER_MAX_MOS = 1.0

type ReturnFigures = Pick<ListStock, 'return_screen' | 'valuation_conservative' | 'valuation_base' | 'margin_of_safety'>

/** Why an expected return is not to be relied on. None means the stock passed every check. */
export function returnDoubts(s: ReturnFigures): string[] {
  const doubts: string[] = []
  const screen = s.return_screen
  // Only a stored `false` clears a stock: a missing answer is not a pass.
  if (!screen) doubts.push('not checked')
  else {
    if (screen.survival_capped !== false) doubts.push('survival not proven')
    if (screen.short_history !== false) doubts.push('short history')
    if (screen.research_capped !== false) doubts.push('profit figures unproven')
  }
  const valued = s.valuation_conservative != null && s.valuation_conservative > 0 &&
    s.valuation_base != null && s.valuation_base > 0 && s.margin_of_safety != null
  if (!valued) doubts.push('no usable value')
  return doubts
}

export function meetsMinimumReturn(s: ReturnFigures & Pick<ListStock, 'implied_annual_return'>, minimum: number): boolean {
  return s.implied_annual_return != null && s.implied_annual_return >= minimum && returnDoubts(s).length === 0
}

function isHighOrMedium(conf: string | null): boolean {
  if (!conf) return false
  const c = conf.toUpperCase()
  return c === 'HIGH' || c === 'MEDIUM'
}

type DoublerFigures = ReturnFigures & Pick<ListStock, 'implied_annual_return' | 'confidence_score' | 'valuation_confidence'>

/** The Doubler's figures alone, before the checks in returnDoubts. */
export function hasDoublerFigures(s: DoublerFigures): boolean {
  return (
    s.implied_annual_return != null && s.implied_annual_return >= DOUBLER_RETURN &&
    s.confidence_score != null &&
    s.confidence_score >= DOUBLER_MIN_CONFIDENCE &&
    isHighOrMedium(s.valuation_confidence) &&
    s.margin_of_safety != null &&
    s.margin_of_safety <= DOUBLER_MAX_MOS
  )
}

export function meetsDoubler(s: DoublerFigures): boolean {
  return hasDoublerFigures(s) && returnDoubts(s).length === 0
}

// Lightweight stock summary for search and dashboard (no heavy JSON fields)
export interface StockSummary {
  id: string
  ticker: string
  company_name: string | null
  industry: string | null
  country: string | null
  cap_size: string | null
  current_price: number | null
  market_cap: number | null
  verdict: Verdict
  quality_grade: QualityGrade | null
  quality_score: number | null
  margin_of_safety: number | null
  has_margin_of_safety: boolean
  buy_below_price: number | null
  valuation_conservative: number | null
  valuation_base: number | null
  valuation_optimistic: number | null
  mosee_score: number | null
  confidence_level: string | null
  confidence_score: number | null
  implied_annual_return: number | null
  strengths: string[]
}

export type PickRow = Pick<StockSummary,
  | 'ticker' | 'company_name' | 'industry' | 'country' | 'cap_size'
  | 'current_price' | 'verdict' | 'quality_grade' | 'margin_of_safety'
  | 'has_margin_of_safety' | 'buy_below_price' | 'mosee_score'
>

export type DashboardRow = PickRow & Pick<StockSummary, 'quality_score' | 'valuation_base'>
// One row of the shared stock list: enough for every list page, the screener and search
export type StockRow = ScreenerRow & DashboardRow

type RatedFields = Omit<StockRow, keyof PendingStock>
/** Any stock in a list, rated or not. One MOSEE has not analysed has none of the figures. */
export type ListStock = PendingStock & { [Field in keyof RatedFields]: RatedFields[Field] | null } & { analyzed?: boolean }
export type TickerEntry = ListStock & { analyzed: boolean }

export type TopPick = Omit<DashboardRow, 'country' | 'cap_size'> & Pick<StockSummary, 'strengths'>

export interface Perspective {
  philosopher: string
  score: number
  grade: string
  key_metric: string
  verdict: string
  insight: string
}

export interface StockAnalysis {
  id: string
  run_id: string
  ticker: string
  company_name: string | null
  industry: string | null
  country: string | null
  cap_size: string | null
  analysis_date: string
  current_price: number | null
  market_cap: number | null
  verdict: Verdict
  quality_grade: QualityGrade | null
  quality_score: number | null
  margin_of_safety: number | null
  has_margin_of_safety: boolean
  buy_below_price: number | null
  valuation_conservative: number | null
  valuation_base: number | null
  valuation_optimistic: number | null
  valuation_confidence: string | null
  perspectives: Perspective[]
  strengths: string[]
  concerns: string[]
  action_items: string[]
  all_metrics: Record<string, unknown>
  pad_mos: number | null
  dcf_mos: number | null
  book_mos: number | null
  mosee_score: number | null // worked out on read, see moseeParts
  pad_mosee: number | null // stored on the old scale: show through rescaleMosee
  dcf_mosee: number | null
  book_mosee: number | null
  confidence_level: string | null
  confidence_score: number | null
  implied_annual_return: number | null
  created_at: string
  updated_at: string
}

export interface AnalysisRun {
  id: string
  run_date: string
  stocks_analyzed: number
  status: 'running' | 'completed' | 'failed'
  error_message: string | null
  created_at: string
}

// Valuation Basis Data Types
export interface YearByYearRow {
  year: number
  future_cash_flow?: number
  projected_cash_flow?: number
  future_cf?: number
  discount_factor: number
  present_value: number
  cumulative_pv?: number
}

export interface ValuationBreakdown {
  method: string
  inputs: Record<string, number | string>
  year_by_year: YearByYearRow[]
  total_present_value: number
}

export interface BookValueBreakdown {
  method: string
  latest: {
    total_assets: number
    total_liabilities: number
    book_value: number
  }
  historical: Array<{
    year: number
    total_assets: number
    total_liabilities: number
    book_value: number
  }>
}

export interface YearlyDataPoint {
  year: number
  value: number
}

export interface FinancialStatements {
  balance_sheet: {
    total_assets: YearlyDataPoint[]
    total_liabilities: YearlyDataPoint[]
    stockholders_equity: YearlyDataPoint[]
    total_debt: YearlyDataPoint[]
    cash_on_hand: number
    current_ratio: number
  }
  income_statement: {
    revenue: YearlyDataPoint[]
    gross_profit: YearlyDataPoint[]
    ebit: YearlyDataPoint[]
    net_income: YearlyDataPoint[]
    gross_margin: YearlyDataPoint[]
    operating_margin: YearlyDataPoint[]
    net_margin: YearlyDataPoint[]
  }
  cash_flow: {
    operating_cash_flow: YearlyDataPoint[]
    capex: YearlyDataPoint[]
    free_cash_flow: YearlyDataPoint[]
    depreciation: YearlyDataPoint[]
  }
  owner_earnings: {
    net_income: YearlyDataPoint[]
    depreciation: YearlyDataPoint[]
    capex: YearlyDataPoint[]
    avg_capex: number
    owners_earnings: YearlyDataPoint[]
    formula: string
  }
}

export interface ValuationRangeScenario {
  cashflow_adj: string
  growth_adj: string
  discount_adj: string
  year_by_year: Array<{
    year: number
    future_cf: number
    discount_factor: number
    present_value: number
  }>
  terminal_pv_per_share: number
  value_per_share: number
}

export interface OwnerEarningsScenario {
  owner_earnings: number
  growth: string
  required_return: string
  value: number
}

export interface ValuationRangeDetail {
  method: string
  conservative: number
  base: number
  optimistic: number
  confidence: string
  assumptions: Record<string, unknown>
}

// Transparency types — verdict rationale, quality breakdown, confidence breakdown

export interface VerdictGate {
  gate: string
  passed: boolean
  detail: string
}

export interface VerdictRationale {
  gates: VerdictGate[]
  thresholds: Record<string, number>
  summary: string
  buy_price_basis?: 'middle' | 'cautious'
}

/** Is the business weaker than its own past? See MOSEE/scoring/deterioration.py. */
export interface Deterioration {
  status: 'weaker' | 'one sign' | 'no signs' | 'cannot tell' | 'not checked'
  signs: { name: string; status: 'worse' | 'ok' | 'unknown'; detail: string; earlier: number }[]
  worse: number
  tested: number
  earlier_years: number
  latest_year: number | null
}

/** What has been reported since the accounts MOSEE uses. In USD. See MOSEE/newest_results.py. */
export interface NewestResults {
  as_of: string
  accounts_to: string
  /** False when the accounts MOSEE uses are the newest there are. */
  newer: boolean
  /** The newest quarter or half-year against the same months a year before. */
  sales_growth: number | null
  profit_growth: number | null
  sales_12m: number | null
  profit_12m: number | null
  net_cash: number | null
}

/** What the dividend pays, whether it can last and how it grew. See MOSEE/scoring/dividends.py. */
export interface Dividends {
  status: 'pays' | 'stopped' | 'never' | 'no record' | 'disagree' | 'too high' | 'not known'
  /** The currency of the share price. The payments per share are in it; the cover is in dollars. */
  currency: string | null
  cover: {
    status: 'covered' | 'tight' | 'profit only' | 'cash only' | 'not covered' | 'unknown'
    years: number[]
    paid: number | null
    parts: { name: 'profit' | 'free cash' | 'operating cash'; earned: number | null; share: number | null }[]
  }
  ignored?: { date: string; value: number }[]
  /** False if the accounts show no dividends to hold the payments against. */
  checked?: boolean
  by_year?: { year: number; ordinary: number; one_off: number }[]
  one_offs?: { date: string; value: number }[]
  last_payment?: { date: string; value: number }
  /** Ordinary payments per share over 12 months, up to a_year_to. */
  a_year?: number
  /** The day of the analysis, or of the latest payment. */
  a_year_to?: string
  yield_now?: number
  payments_a_year?: number
  growth_5?: number | null
  growth_10?: number | null
  years_paid?: number
  /** Paid in every year MOSEE can see, so perhaps for longer. */
  whole_window?: boolean
  rises_in_a_row?: number
  last_cut?: { from_year: number; year: number; by: number } | null
  usual_yield?: number
  usual_years?: number
  bought_before?: { years: number; price: number; yield_on_cost: number; paid_back: number }
}

export interface QualityComponent {
  name: string
  score: number
  weight: number
  weighted_score: number
  details: Record<string, string>
}

export interface QualityBreakdown {
  ticker: string
  total_score: number
  grade: string
  investment_style: string
  components: QualityComponent[]
  recommendation: string
  strengths: string[]
  weaknesses: string[]
}

// Phase 2: the price-free BUSINESS quality breakdown (distinct from the composite
// attractiveness blend above). Present only on rows analysed post-overhaul —
// legacy rows lack all_metrics.business_quality_breakdown, which is exactly the
// discriminator the stock page uses to fall back to "Composite" labeling.
export interface BusinessQualityDimension {
  name: string
  score: number
  weight: number
  weighted_score: number
  detail: string
  has_data: boolean
}

export interface BusinessQualityBreakdown {
  total_score: number
  grade: string
  price_free: boolean
  dimensions: BusinessQualityDimension[]
  dimensions_with_data: number
  persistence: {
    roe_years_above_15pct?: number
    roe_total_years?: number
    roic_years_above_10pct?: number
    roic_total_years?: number
  }
  strengths: string[]
  weaknesses: string[]
}

export interface ConfidenceBreakdownData {
  level: string
  score: number
  data_quality_score: number
  metric_consistency_score: number
  details: {
    data_quality: Record<string, unknown>
    metric_consistency: Record<string, unknown>
  }
}

// Raw data types — for data transparency/auditing page

export interface RawFinancialStatement {
  line_items: Record<string, Record<string, number | null>>
  years: string[]
}

export interface RawMarketData {
  current_price: number | null
  market_cap: number | null
  shares_outstanding: number | null
  stock_currency: string
  reporting_currency: string
  trading_to_usd_rate: number
  reporting_to_usd_rate: number
}

export interface CurrencyInfo {
  stock_currency: string
  reporting_currency: string
  trading_to_usd_rate: number
  reporting_to_usd_rate: number
  converted_to_usd: boolean
}

export interface StockRawData {
  id: string
  ticker: string
  analysis_date: string
  balance_sheet: RawFinancialStatement
  income_statement: RawFinancialStatement
  cash_flow: RawFinancialStatement
  market_data: RawMarketData
  currency_info: CurrencyInfo
  created_at: string
}

// Stock preview data (lightweight yfinance fetch before full analysis)
export interface StockPreview {
  companyName: string
  sector: string | null
  industry: string | null
  country: string | null
  exchange: string | null
  currency: string
  currentPrice: number
  previousClose: number | null
  dayChange: number | null
  dayChangePercent: number | null
  marketCap: number
  trailingPE: number | null
  forwardPE: number | null
  priceToBook: number | null
  dividendYield: number | null
  fiftyTwoWeekHigh: number | null
  fiftyTwoWeekLow: number | null
  averageVolume: number | null
  beta: number | null
}

// Ticker suggestion from yfinance search (returned when a ticker is not found)
export interface TickerSuggestion {
  symbol: string
  name: string
  exchange: string | null
  type: string | null
}

// AI Annual Report Analysis Types

export interface AIDimension {
  name: string
  score: number
  confidence: number
  summary: string
  evidence: string[]
}

export interface AIAnalysis {
  id: string
  ticker: string
  analysis_date: string
  filing_years: number[]
  dimensions: AIDimension[]
  executive_summary: string
  key_findings: string[]
  red_flags: string[]
  competitive_advantages: string[]
  management_assessment: string
  composite_ai_score: number
  model_used: string
  created_at: string
}

// Shown in place of any rating made before the 2026-12-22 methodology went live.
export const OLD_RULES: Verdict = 'Old rules, awaiting refresh'

/**
 * Remove the advice from a rating made under the old rules. `verdict` is already
 * OLD_RULES on rows where the query replaced it; whole-row reads carry `old_rules`.
 * The stored row is never changed.
 */
export function hideOldRating(row: Record<string, unknown>): Record<string, unknown> {
  const { old_rules, ...rest } = row
  if (!old_rules && rest.verdict !== OLD_RULES) return rest

  const hidden: Record<string, unknown> = { ...rest, verdict: OLD_RULES }
  if ('has_margin_of_safety' in rest) hidden.has_margin_of_safety = false
  if ('buy_below_price' in rest) hidden.buy_below_price = null
  for (const list of ['perspectives', 'strengths', 'concerns']) if (list in rest) hidden[list] = []
  if ('action_items' in rest) {
    hidden.action_items = ['Do not act on this rating. It was made under old rules and is waiting to be refreshed.']
  }
  if (rest.all_metrics) {
    const metrics = { ...(rest.all_metrics as Record<string, unknown>) }
    delete metrics.verdict_rationale
    delete metrics.recommendation_text
    hidden.all_metrics = metrics
  }
  return hidden
}

/**
 * The warning that travels with an insurer's value, or null for every other stock.
 * Its text is written once, in MOSEE/insurers.py. Show it wherever the range is shown.
 */
export function insurerCaveat(allMetrics: unknown): string | null {
  const details = (allMetrics as { valuation_range_details?: {
    individual_valuations?: { method?: string; assumptions?: { caveat?: unknown } }[]
  } } | null | undefined)?.valuation_range_details
  const method = details?.individual_valuations?.find(m => m.method === 'Insurer Book Value')
  return typeof method?.assumptions?.caveat === 'string' ? method.assumptions.caveat : null
}

export function isInsurer(industry: string | null | undefined): boolean {
  return industry?.startsWith('Insurance') ?? false
}

/**
 * For lists, where there is no room for the caveat: an insurer's value and margin are left
 * out, so no column, sort, filter or colour can present them as a bargain.
 */
export function hideInsurerValue<T extends Record<string, unknown>>(row: T): T {
  if (!isInsurer(row.industry as string | null)) return row
  const hidden: Record<string, unknown> = { ...row }
  for (const field of ['margin_of_safety', 'valuation_conservative', 'valuation_base', 'valuation_optimistic']) {
    if (field in hidden) hidden[field] = null
  }
  return hidden as T
}

// Verdict colors for UI
export const VERDICT_COLORS: Record<Verdict, string> = {
  'STRONG BUY': '#16a34a',
  'BUY': '#22c55e',
  'ACCUMULATE': '#0ea5e9',
  'HOLD': '#eab308',
  'WATCHLIST': '#3b82f6',
  'REDUCE': '#f97316',
  'SELL': '#ef4444',
  'AVOID': '#dc2626',
  'INSUFFICIENT DATA': '#6b7280',
  'Old rules, awaiting refresh': '#9ca3af',
}

// Quality grade colors
export const GRADE_COLORS: Record<QualityGrade, string> = {
  'A+': '#16a34a',
  'A': '#22c55e',
  'B': '#84cc16',
  'C': '#eab308',
  'D': '#f97316',
  'F': '#ef4444',
}

// Verdict priority for sorting
export const VERDICT_PRIORITY: Record<Verdict, number> = {
  'STRONG BUY': 1,
  'BUY': 2,
  'ACCUMULATE': 3,
  'WATCHLIST': 4,
  'HOLD': 5,
  'REDUCE': 6,
  'SELL': 7,
  'AVOID': 8,
  'INSUFFICIENT DATA': 9,
  'Old rules, awaiting refresh': 10,
}

// Helper to format currency
export function formatCurrency(value: number | null | undefined): string {
  if (value == null) return 'N/A'
  if (value < 0) return `−${formatCurrency(-value)}`

  if (Math.abs(value) >= 1e12) {
    return `$${(value / 1e12).toFixed(2)}T`
  } else if (Math.abs(value) >= 1e9) {
    return `$${(value / 1e9).toFixed(2)}B`
  } else if (Math.abs(value) >= 1e6) {
    return `$${(value / 1e6).toFixed(2)}M`
  } else {
    return `$${value.toFixed(2)}`
  }
}

/** A number of things, not money: shares. */
export function formatCount(value: number): string {
  return formatCurrency(value).replace('$', '').replace(/\.00$/, '')
}

// Helper to format percentage
export function formatPercent(value: number | null | undefined): string {
  if (value == null) return 'N/A'
  return `${(value * 100).toFixed(1)}%`
}

export function formatValuation(value: number | null | undefined): string {
  return value == null ? 'Not valued' : formatCurrency(value)
}

export function compareValuation(a: number | null | undefined, b: number | null | undefined, direction: 'asc' | 'desc'): number {
  if (a == null) return b == null ? 0 : 1
  if (b == null) return -1
  return direction === 'asc' ? a - b : b - a
}

/** Price at or below the cautious value. Not the buy price: see buyPriceBasis. */
export function belowCautious(value: number | null | undefined): boolean {
  return value != null && value >= 0 && value <= 1
}

// Helper to format MoS ratio
export function formatMoS(value: number | null | undefined): string {
  if (value == null || !isFinite(value)) return '—'
  if (value < 0) return 'N/A (Neg. Value)'
  if (value > 10) return '>10x'
  return `${(value * 100).toFixed(0)}%`
}

// ---------------------------------------------------------------------------
// The MOSEE score: Margin of Safety x Earnings to Equity.
//
//   0 = most overvalued, 1 = priced correctly, 2 = EUR 2 for every EUR 1 paid, 10 = EUR 10.
//
// Each half is measured so that 1 is fair:
//   safety   = middle value / price
//   earnings = normal yearly earnings for each 1 paid / the 1/15 a fairly priced share earns
// Price is in both halves, so the plain product would count it twice. The square root
// undoes that: half the price is exactly double the score.
//
// Worked out when a row is read, from stored figures. The rating makes the same check
// (MOSEE/mosee_intelligence.py) on the old scale, where its limit of 0.05 is 0.87 here.
// Ratings from before the 50c buy price checked the cautious value: see usesHalfValue.

/** 15 times earnings: the engine's starting multiple (`industry_pe`). */
export const FAIR_MULTIPLE = 15

const isPositive = (value: unknown): value is number =>
  typeof value === 'number' && Number.isFinite(value) && value > 0

/** Rated under the 50c buy price (2026-12-27 on). Earlier ratings used the cautious value. */
export function usesHalfValue(rationale: VerdictRationale | null | undefined): boolean {
  return rationale?.thresholds?.buy_price_fraction != null
}

/** Which of the two limits set the buy price. Ratings saved before the second one used only the first. */
export function buyPriceBasis(
  stock: { valuation_base: number | null, valuation_conservative: number | null },
  rationale: VerdictRationale | null | undefined,
): string {
  return rationale?.buy_price_basis === 'cautious'
    ? `${rationale.thresholds.max_buy_over_cautious} times the cautious value (${formatCurrency(stock.valuation_conservative)})`
    : `Half the middle value (${formatCurrency(stock.valuation_base)})`
}

/** An old-scale score (value / price x earnings / price) on the new scale. */
export function rescaleMosee(raw: number | null | undefined): number | null {
  return isPositive(raw) ? Math.sqrt(raw * FAIR_MULTIPLE) : null
}

export interface MoseeInputs {
  industry?: string | null
  verdict: Verdict | null
  current_price: number | null
  valuation_base: number | null
  valuation_conservative?: number | null
}

export interface MoseeParts {
  score: number
  safety: number
  earnings: number
  /** The same score on the cautious value. */
  cautious: number | null
}

/**
 * The score and its halves, or null where MOSEE has no value it stands behind (insurers,
 * old rules, too little data) or the company does not earn money on average.
 */
export function moseeParts(stock: MoseeInputs, earningsEquity: unknown): MoseeParts | null {
  const { current_price: price, valuation_base: worth, valuation_conservative: cautiousWorth } = stock
  if (isInsurer(stock.industry) || stock.verdict === OLD_RULES || stock.verdict === 'INSUFFICIENT DATA') return null
  if (!isPositive(price) || !isPositive(worth) || !isPositive(earningsEquity)) return null
  return {
    score: Math.sqrt((worth / price) * earningsEquity * FAIR_MULTIPLE),
    safety: worth / price,
    earnings: earningsEquity * FAIR_MULTIPLE,
    cautious: isPositive(cautiousWorth) ? Math.sqrt((cautiousWorth / price) * earningsEquity * FAIR_MULTIPLE) : null,
  }
}

export function formatMosee(value: number | null | undefined): string {
  if (value == null || !Number.isFinite(value)) return '—'
  return value.toFixed(value >= 10 ? 1 : 2)
}

/** What the score means, in one line. */
export function moseeMeaning(value: number): string {
  return `About €${value.toFixed(2)} of value for every €1 you pay`
}

const MOSEE_DIMMED_VERDICTS: ReadonlySet<Verdict> = new Set<Verdict>(['REDUCE', 'SELL', 'AVOID', 'WATCHLIST'])

/** The rating or the quality grade warns about this stock, so its score is never green. */
export function isMoseeWarned(verdict: Verdict | null, grade: QualityGrade | null): boolean {
  return (verdict !== null && MOSEE_DIMMED_VERDICTS.has(verdict)) || grade === 'D' || grade === 'F'
}

export function moseeColor(value: number | null | undefined, verdict: Verdict | null, grade: QualityGrade | null): string {
  if (value == null || !Number.isFinite(value)) return 'text-gray-400'
  if (value < 0.5) return 'text-red-500'
  if (value < 1) return 'text-orange-500'
  if (isMoseeWarned(verdict, grade)) return 'text-gray-700 font-medium'
  return 'text-green-600 font-medium'
}

/**
 * Stored rating notes quote the engine's check on the old scale. Put them on the new one.
 * `score` is the stock's own score, the one its rating checked; without it the quoted
 * figure is converted. `middle` says that the rating checked the middle value.
 */
export function plainMoseeText(text: string, score: number | null = null, middle = false): string {
  const show = (raw: string) => formatMosee(score ?? rescaleMosee(Number(raw)) ?? 0)
  const name = (at: number) => middle ? 'MOSEE score' : at === 0 ? 'Cautious MOSEE' : 'cautious MOSEE'
  const limit = (raw: string) => formatMosee(rescaleMosee(Number(raw)))
  return text
    .replace(/MOSEE score (\d+\.\d+) < (\d+\.\d+) threshold/g, (_, raw, min, at) => show(raw) === limit(min)
      ? `${name(at)} is just below the ${limit(min)} needed`
      : `${name(at)} ${show(raw)} is below the ${limit(min)} needed`)
    .replace(/MOSEE (\d+\.\d+) >= (\d+\.\d+)/g, (_, raw, min, at) => `${name(at)} ${show(raw)} meets the ${limit(min)} needed`)
    .replace(/MOSEE score \((\d+\.\d+)\)/g, (_, raw) => `${name(1)} (${show(raw)})`)
}

/** Add the score to a row read from the database, and put its notes on the same scale. */
export function withMosee(row: Record<string, unknown>): Record<string, unknown> {
  const { earnings_equity: listed, half_value: listedHalfValue, ...rest } = row
  const metrics = rest.all_metrics as Record<string, unknown> | null | undefined
  const parts = moseeParts(rest as unknown as MoseeInputs, metrics ? metrics.earnings_equity : listed)
  const result: Record<string, unknown> = { ...rest, mosee_score: parts?.score ?? null }
  const rationale = metrics?.verdict_rationale as VerdictRationale | null | undefined
  const middle = metrics ? usesHalfValue(rationale) : listedHalfValue === true

  const plain = (text: unknown) => typeof text === 'string'
    ? plainMoseeText(text, middle ? parts?.score : parts?.cautious, middle) : text
  for (const list of ['strengths', 'concerns']) {
    if (!Array.isArray(result[list])) continue
    // Praise or blame for a score the page does not show would contradict it.
    const notes = (result[list] as unknown[]).filter(note => parts || !/MOSEE score \(/.test(String(note)))
    result[list] = notes.map(plain)
  }
  // Likewise, a stock with no score has none by method either.
  if (!parts) for (const field of ['pad_mosee', 'dcf_mosee', 'book_mosee']) if (field in result) result[field] = null
  if (metrics) {
    result.all_metrics = {
      ...metrics,
      ...(metrics.recommendation_text ? { recommendation_text: plain(metrics.recommendation_text) } : {}),
      ...(rationale ? {
        verdict_rationale: {
          ...rationale,
          summary: plain(rationale.summary),
          ...(rationale.gates ? { gates: rationale.gates.map(gate => ({ ...gate, detail: plain(gate.detail) })) } : {}),
        },
      } : {}),
    }
  }
  return result
}

// ---------------------------------------------------------------------------
// Quality Capitulation — the narrative assessment.
//
// The screen scores 90 points mechanically and reserves 10 for the judgement it
// refuses to make by machine: is the trouble temporary, or has the earning power
// been destroyed? Those points are earned by writing the answer down, and
// qc_total stays null until they are.
// ---------------------------------------------------------------------------

export type AssessmentVerdict = 'TEMPORARY' | 'UNCERTAIN' | 'PERMANENT'
export type AssessmentConviction = 'HIGH' | 'MEDIUM' | 'LOW'

export interface QCAssessment {
  ticker: string
  assessed_at: string
  verdict: AssessmentVerdict
  conviction: AssessmentConviction
  answers: Record<string, string>
  notes: string | null
  drawdown_at_assessment: number | null
  qc_mechanical_at_assessment: number | null
}

// The three questions, kept in one place so the form and the engine cannot drift.
// Mirrors ASSESSMENT_QUESTIONS in MOSEE/qc_assessment.py.
export const ASSESSMENT_QUESTIONS: {
  key: string; stage: number; prompt: string; help: string
}[] = [
  {
    key: 'collapse_reason',
    stage: 3,
    prompt: 'The shares collapsed because…',
    help: 'Name the specific thing investors are afraid of. If you cannot state it in one sentence, you are not ready to judge whether it is temporary.',
  },
  {
    key: 'temporary_case',
    stage: 4,
    prompt: 'Is that problem temporary or permanent — and what is your evidence?',
    help: 'Regulation that lowers profit in one market is temporary; regulation that destroys the economic model is not. AI that reduces some labour is temporary; AI that removes demand for the product is not.',
  },
  {
    key: 'permanent_loss_paths',
    stage: 7,
    prompt: 'How do I lose 50% permanently from here?',
    help: 'List the scenarios. If permanent loss needs bankruptcy, huge dilution or the brand being destroyed — and those look improbable — the margin of safety is real. If the paths are easy to write, it is not.',
  },
]

export const MIN_ANSWER_CHARS = 40
