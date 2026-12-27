/**
 * MOSEE Database Client for Next.js
 *
 * Connects to PostgreSQL (Supabase) to retrieve stock analysis data
 * written by the Python weekly analysis scripts.
 */

import { inTransaction, sql } from '@/lib/pg'
import { withCompanyDetails } from '@/lib/company-names'
import type { FafReport } from '@/lib/faf-report'
import { hideInsurerValue, hideOldRating, OLD_RULES, withMosee } from '@/types/mosee'
import type { StockAnalysis, StockRow, TopPick, StockRawData, RawFinancialStatement, Verdict, QCAssessment } from '@/types/mosee'

// True for a rating made under the old rules: its run has no methodology stamp, or a
// "bagger" one. Any later stamp counts as current. For use inside SELECTs that read
// mosee_stock_analyses; both constants are fixed text, never user input.
const IS_OLD_RULES = `COALESCE((
  SELECT COALESCE(run.scope->>'methodology', 'bagger') LIKE 'bagger%'
  FROM mosee_analysis_runs run
  WHERE run.id = mosee_stock_analyses.run_id
), true)`
const RATING = `CASE WHEN ${IS_OLD_RULES} THEN '${OLD_RULES}' ELSE verdict END AS verdict`

/**
 * Convert PostgreSQL NUMERIC fields (returned as strings) to JavaScript numbers.
 * This is needed because pg returns NUMERIC as strings to preserve precision.
 */
function convertNumericFields(row: Record<string, unknown>): StockAnalysis {
  const numericFields = [
    'current_price', 'market_cap', 'quality_score', 'margin_of_safety',
    'buy_below_price', 'valuation_conservative', 'valuation_base', 'valuation_optimistic',
    'pad_mos', 'dcf_mos', 'book_mos', 'pad_mosee', 'dcf_mosee', 'book_mosee',
    'confidence_score', 'implied_annual_return'
  ]

  const result = withCompanyDetails(hideOldRating(row))

  for (const field of numericFields) {
    if (result[field] !== null && result[field] !== undefined) {
      const converted = Number(result[field])
      // Guard against NaN from bad data
      result[field] = isNaN(converted) ? null : converted
    }
  }

  // Not every read asks for a value; those rows get no score rather than an empty one.
  return ('valuation_base' in result ? withMosee(result) : result) as unknown as StockAnalysis
}

// List fields that are not plain columns.
const EXPRESSIONS: Record<string, string> = {
  analysis_date: 'analysis_date::text AS analysis_date',
  return_screen: "all_metrics->'return_screen' AS return_screen",
  earnings_equity: "all_metrics->'earnings_equity' AS earnings_equity",
  half_value: "all_metrics->'verdict_rationale'->'thresholds'->'buy_price_fraction' IS NOT NULL AS half_value",
}

// Only interpolate column names from the fixed lists below. Older databases
// may lack a display field. Retry undefined-column errors with nulls for those
// fields, keeping ticker, analysis_date and verdict mandatory for ranking.
async function queryListings(columns: string[], order: string, params: number[] = []) {
  const select = (fields: string[]) => sql.query(`
    SELECT ticker, verdict, ${columns.join(', ')} FROM (
      SELECT DISTINCT ON (ticker) ticker, ${RATING}, ${fields.map(name => EXPRESSIONS[name] ?? name).join(', ')}
      FROM mosee_stock_analyses
      ORDER BY ticker, mosee_stock_analyses.analysis_date DESC
    ) latest
    ${order}
  `, params)

  try {
    return await select(columns)
  } catch (error) {
    if ((error as { code?: string })?.code !== '42703') throw error
    const { rows } = await sql`
      SELECT attname FROM pg_attribute
      WHERE attrelid = 'mosee_stock_analyses'::regclass AND NOT attisdropped
    `
    const available = new Set(rows.map(row => row.attname))
    return select(columns.map(name => available.has(name) || name in EXPRESSIONS ? name : `NULL AS ${name}`))
  }
}

const cardColumns = [
  'company_name', 'industry', 'current_price', 'quality_grade', 'quality_score',
  'margin_of_safety', 'has_margin_of_safety', 'buy_below_price',
  'valuation_conservative', 'valuation_base', 'earnings_equity', // with the price, these make the MOSEE score
]

const listingOrder = `
  ORDER BY
    CASE verdict
      WHEN 'STRONG BUY' THEN 1
      WHEN 'BUY' THEN 2
      WHEN 'ACCUMULATE' THEN 3
      WHEN 'WATCHLIST' THEN 4
      WHEN 'HOLD' THEN 5
      WHEN 'REDUCE' THEN 6
      WHEN 'SELL' THEN 7
      WHEN 'AVOID' THEN 8
      ELSE 9
    END,
    -- A stock we could not value is not a better pick than one we could.
    (margin_of_safety IS NULL OR industry LIKE 'Insurance%'),
    quality_score DESC NULLS LAST
`

const screenerColumns = [
  'analysis_date', 'valuation_confidence',
  'confidence_score', 'confidence_level', 'implied_annual_return', 'return_screen',
  'qc_mechanical', 'qc_low', 'qc_total', 'qc_status', 'qc_band', 'qc_drawdown', 'qc_statement_years',
]

/** Every analysed stock, latest rating, best verdict first. The one list behind all list pages. */
export async function getStockList(): Promise<StockRow[]> {
  const { rows } = await queryListings([...cardColumns, 'country', 'cap_size', ...screenerColumns], listingOrder)
  return rows.map(row => {
    const stock = convertNumericFields(hideInsurerValue(row)) as unknown as Record<string, unknown>
    for (const field of ['qc_mechanical', 'qc_low', 'qc_total', 'qc_drawdown', 'qc_statement_years']) {
      const value = stock[field] == null ? null : Number(stock[field])
      stock[field] = Number.isNaN(value) ? null : value
    }
    return stock as unknown as StockRow
  })
}

export async function getTopPicks(limit: number = 10): Promise<TopPick[]> {
  const { rows } = await queryListings([...cardColumns, 'strengths', 'half_value'], `
    WHERE verdict IN ('STRONG BUY', 'BUY', 'ACCUMULATE')
    ORDER BY
      CASE verdict
        WHEN 'STRONG BUY' THEN 1
        WHEN 'BUY' THEN 2
        WHEN 'ACCUMULATE' THEN 3
        ELSE 4
      END,
      quality_score DESC NULLS LAST,
      -- MoS ratio = price / conservative value: LOWER = cheaper = better. Within a
      -- verdict+quality tier, surface the most-discounted stock first (ASC), not
      -- the most expensive. NULLS LAST so unknown-MoS rows never lead the picks.
      margin_of_safety ASC NULLS LAST
    LIMIT $1
  `, [limit])

  return rows.map(row => convertNumericFields(row))
}

/**
 * Get summary statistics from the most recent analysis.
 */
export async function getAnalysisStats(): Promise<{
  totalAnalyzed: number
  buyCount: number
  analysisDate: string | null
} | null> {
  const { rows } = await sql.query(`
    SELECT
      COUNT(*) as total_analyzed,
      COUNT(*) FILTER (WHERE verdict IN ('STRONG BUY', 'BUY', 'ACCUMULATE')) as buy_count,
      MAX(analysis_date) as analysis_date
    FROM (
      SELECT DISTINCT ON (ticker) ${RATING}, analysis_date
      FROM mosee_stock_analyses
      ORDER BY ticker, analysis_date DESC
    ) latest
  `)
  
  if (rows.length === 0) {
    return null
  }
  
  const row = rows[0]
  return {
    totalAnalyzed: Number(row.total_analyzed) || 0,
    buyCount: Number(row.buy_count) || 0,
    analysisDate: row.analysis_date ? String(row.analysis_date) : null,
  }
}

/**
 * Get a single stock analysis by ticker symbol.
 * Returns the most recent analysis for the ticker.
 * @param ticker - Stock ticker symbol (e.g., "AAPL")
 */
export async function getStockAnalysis(ticker: string): Promise<StockAnalysis | null> {
  const { rows } = await sql.query(`
    SELECT *, ${IS_OLD_RULES} AS old_rules
    FROM mosee_stock_analyses
    WHERE UPPER(ticker) = UPPER($1)
    ORDER BY analysis_date DESC
    LIMIT 1
  `, [ticker])

  if (rows.length === 0) {
    return null
  }

  return convertNumericFields(rows[0] as Record<string, unknown>)
}

/** The latest rating and buy price (in dollars) of each ticker MOSEE has analysed. */
export async function getRatings(tickers: string[]): Promise<Map<string, { verdict: Verdict; buy_below_price: number | null }>> {
  if (tickers.length === 0) return new Map()
  const { rows } = await sql.query(`
    SELECT DISTINCT ON (ticker) ticker, ${RATING}, buy_below_price
    FROM mosee_stock_analyses
    WHERE ticker = ANY($1)
    ORDER BY ticker, mosee_stock_analyses.analysis_date DESC
  `, [tickers])
  return new Map(rows.map(row => {
    const { verdict, buy_below_price } = convertNumericFields(row)
    return [row.ticker, { verdict, buy_below_price }]
  }))
}

/**
 * Get raw yfinance data for a stock (for data transparency/auditing).
 * Returns the most recent raw data for the ticker.
 */
export async function getStockRawData(ticker: string): Promise<StockRawData | null> {
  const { rows } = await sql`
    SELECT *
    FROM mosee_raw_data
    WHERE UPPER(ticker) = UPPER(${ticker})
    ORDER BY analysis_date DESC
    LIMIT 1
  `

  if (rows.length === 0) {
    return null
  }

  return rows[0] as unknown as StockRawData
}

/**
 * Get accumulated financial history from the warehouse.
 * Returns all years for all 3 statement types, reconstructed in
 * the same format as mosee_raw_data (line_items + years).
 */
export async function getFinancialHistory(ticker: string): Promise<{
  income_statement: RawFinancialStatement
  balance_sheet: RawFinancialStatement
  cash_flow: RawFinancialStatement
} | null> {
  const { rows } = await sql`
    SELECT statement_type, fiscal_year, data
    FROM mosee_financial_history
    WHERE UPPER(ticker) = UPPER(${ticker})
    ORDER BY statement_type, fiscal_year ASC
  `

  if (rows.length === 0) {
    return null
  }

  // Reconstruct {line_items, years} per statement type
  const result: Record<string, { line_items: Record<string, Record<string, number | null>>; years: string[] }> = {}

  for (const row of rows) {
    const stmtType = row.statement_type as string
    const year = String(row.fiscal_year)
    const data = (row.data || {}) as Record<string, number | null>

    if (!result[stmtType]) {
      result[stmtType] = { line_items: {}, years: [] }
    }
    result[stmtType].years.push(year)

    for (const [field, value] of Object.entries(data)) {
      if (!result[stmtType].line_items[field]) {
        result[stmtType].line_items[field] = {}
      }
      result[stmtType].line_items[field][year] = value
    }
  }

  return {
    income_statement: result['income_statement'] || { line_items: {}, years: [] },
    balance_sheet: result['balance_sheet'] || { line_items: {}, years: [] },
    cash_flow: result['cash_flow'] || { line_items: {}, years: [] },
  }
}

/**
 * Get stocks in the same industry for competitor comparison.
 * Returns the latest analysis for each peer, excluding the given ticker.
 */
export async function getIndustryPeers(industry: string, excludeTicker: string): Promise<StockAnalysis[]> {
  const { rows } = await sql.query(`
    SELECT * FROM (
      SELECT DISTINCT ON (ticker) *, ${IS_OLD_RULES} AS old_rules
      FROM mosee_stock_analyses
      WHERE industry = $1
        AND UPPER(ticker) != UPPER($2)
      ORDER BY ticker, analysis_date DESC
    ) latest
    ORDER BY quality_score DESC NULLS LAST
    LIMIT 10
  `, [industry, excludeTicker])

  return rows.map(row => convertNumericFields(row as Record<string, unknown>))
}

// ─── Deep-dive runs ────────────────────────────────────────────────────────

export type AnalysisRun = {
  id: string
  status: 'pending' | 'running' | 'completed' | 'failed'
  // 'on_demand' = a single-ticker web re-analyse. These are EXCLUDED from the
  // deep-dive cooldown/active checks (getLatestRun/getActiveRun) so a user
  // re-analysing one stock never suppresses or masks the full-market monthly run.
  kind: 'manual' | 'scheduled' | 'on_demand'
  triggered_by: string | null
  total_stocks: number
  current_index: number
  current_ticker: string | null
  stocks_analyzed: number
  error_message: string | null
  started_at: string | null
  finished_at: string | null
  created_at: string
  // Additive JSONB written by the Python runner (batch flags + the universe
  // snapshot: {file, sha256, rows_total, rows_after_filter}). Documents D7.
  scope: Record<string, unknown> | null
}

/**
 * Idempotent migration for the deep-dive run schema. Mirrors the additive DDL
 * in MOSEE/db_client.py:init_database so the API can insert 'pending' rows
 * before the Python script has ever booted in this environment.
 */
export async function ensureDeepDiveSchema(): Promise<void> {
  await sql`
    ALTER TABLE mosee_analysis_runs ADD COLUMN IF NOT EXISTS kind TEXT NOT NULL DEFAULT 'scheduled'
  `
  await sql`ALTER TABLE mosee_analysis_runs ADD COLUMN IF NOT EXISTS triggered_by TEXT`
  await sql`ALTER TABLE mosee_analysis_runs ADD COLUMN IF NOT EXISTS total_stocks INTEGER NOT NULL DEFAULT 0`
  await sql`ALTER TABLE mosee_analysis_runs ADD COLUMN IF NOT EXISTS current_index INTEGER NOT NULL DEFAULT 0`
  await sql`ALTER TABLE mosee_analysis_runs ADD COLUMN IF NOT EXISTS current_ticker TEXT`
  await sql`ALTER TABLE mosee_analysis_runs ADD COLUMN IF NOT EXISTS started_at TIMESTAMPTZ`
  await sql`ALTER TABLE mosee_analysis_runs ADD COLUMN IF NOT EXISTS finished_at TIMESTAMPTZ`
  await sql`ALTER TABLE mosee_analysis_runs ADD COLUMN IF NOT EXISTS scope JSONB DEFAULT '{}'::jsonb`

  await sql`
    DO $$
    BEGIN
      IF EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'mosee_analysis_runs'::regclass
          AND conname = 'mosee_analysis_runs_status_check'
      ) THEN
        ALTER TABLE mosee_analysis_runs DROP CONSTRAINT mosee_analysis_runs_status_check;
      END IF;
      ALTER TABLE mosee_analysis_runs
        ADD CONSTRAINT mosee_analysis_runs_status_check
        CHECK (status IN ('pending', 'running', 'completed', 'failed'));
    END $$;
  `
}

/**
 * Mark abandoned runs as failed so the UI doesn't show ghosts forever.
 *  - 'running' for >7h is past GitHub's 6h job limit — definitely dead.
 *  - 'pending' for >1h means dispatch silently failed or the runner never picked up.
 */
export async function sweepStaleRuns(): Promise<number> {
  const { rowCount } = await sql`
    UPDATE mosee_analysis_runs
    SET status = 'failed',
        error_message = COALESCE(error_message, 'Marked failed by stale-run sweep'),
        finished_at = COALESCE(finished_at, now())
    WHERE
      (status = 'running' AND COALESCE(started_at, created_at) < now() - interval '7 hours')
      OR
      (status = 'pending' AND created_at < now() - interval '1 hour')
  `
  return rowCount ?? 0
}

export async function getLatestRun(): Promise<AnalysisRun | null> {
  // Exclude on-demand single-ticker runs: the "latest deep dive" the cooldown
  // and status UI care about is a full-market/manual batch, never a one-stock
  // web re-analyse (which would otherwise perpetually re-arm the cooldown).
  // Debug runs (a handful of stocks) are left out for the same reason: a test must
  // not make the watchdog think the daily refresh has happened.
  const { rows } = await sql`
    SELECT id, status, kind, triggered_by, total_stocks, current_index, current_ticker,
           stocks_analyzed, error_message, started_at, finished_at, created_at, scope
    FROM mosee_analysis_runs
    WHERE kind <> 'on_demand'
      AND scope->>'debug' IS DISTINCT FROM 'true'
    ORDER BY created_at DESC
    LIMIT 1
  `
  return (rows[0] as AnalysisRun | undefined) ?? null
}

export async function getActiveRun(): Promise<AnalysisRun | null> {
  // On-demand single-ticker runs must not 409 a deep-dive trigger or masquerade
  // as an in-flight deep dive in the status UI.
  const { rows } = await sql`
    SELECT id, status, kind, triggered_by, total_stocks, current_index, current_ticker,
           stocks_analyzed, error_message, started_at, finished_at, created_at, scope
    FROM mosee_analysis_runs
    WHERE status IN ('pending', 'running') AND kind <> 'on_demand'
    ORDER BY created_at DESC
    LIMIT 1
  `
  return (rows[0] as AnalysisRun | undefined) ?? null
}

export type DataCoverage = {
  stocks_stored: number // stocks with at least one successful analysis
  stocks_failing: number // last attempt failed (mostly delisted symbols)
  stocks_priced: number // stocks with daily price history
}

/**
 * How much of the universe is stored. Reads mosee_ticker_status and
 * mosee_price_history, both created by MOSEE/db_client.py:init_database and written
 * only by the Python runner. Null until the first run has created them.
 */
export async function getDataCoverage(): Promise<DataCoverage | null> {
  try {
    const { rows } = await sql`
      SELECT
        COUNT(*) FILTER (WHERE last_success_at IS NOT NULL)::int AS stocks_stored,
        COUNT(*) FILTER (WHERE consecutive_failures > 0)::int AS stocks_failing,
        (SELECT COUNT(DISTINCT ticker) FROM mosee_price_history)::int AS stocks_priced
      FROM mosee_ticker_status
    `
    return rows[0] as DataCoverage
  } catch (e) {
    if ((e as { code?: string })?.code === '42P01') return null // undefined_table
    throw e
  }
}

export async function createPendingRun(args: {
  kind: 'manual' | 'scheduled'
  triggeredBy: string | null
}): Promise<AnalysisRun> {
  const { rows } = await sql`
    INSERT INTO mosee_analysis_runs (status, kind, triggered_by)
    VALUES ('pending', ${args.kind}, ${args.triggeredBy})
    RETURNING id, status, kind, triggered_by, total_stocks, current_index, current_ticker,
              stocks_analyzed, error_message, started_at, finished_at, created_at, scope
  `
  return rows[0] as AnalysisRun
}

export async function markRunFailed(runId: string, message: string): Promise<void> {
  await sql`
    UPDATE mosee_analysis_runs
    SET status = 'failed', error_message = ${message}, finished_at = now()
    WHERE id = ${runId}::uuid AND status IN ('pending', 'running')
  `
}

// ─── Verdict outcomes (prospective validation ledger) ──────────────────────
// Read-only consumer. The table + all writes are Python-only (enrollment in the
// analysis runner, marking in scripts/mark_verdict_outcomes.py); the web never
// writes here. Deploy-order safety comes from the 42P01 (undefined_table) guard
// below, not an ensure*Schema() — the Python migration is the sole creator.

export type VerdictOutcomeStatus =
  | 'OPEN' | 'PT_HIT' | 'STOP_HIT' | 'EXPIRED' | 'DELISTED' | 'ACQUIRED'

export type VerdictOutcome = {
  id: string
  ticker: string
  entry_analysis_date: string
  analysis_id: string | null
  run_id: string | null
  verdict: Exclude<Verdict, 'INSUFFICIENT DATA'>
  quality_grade: string | null
  quality_score: number | null
  margin_of_safety: number | null
  confidence_score: number | null
  entry_price_native: number | null
  entry_currency: string | null
  fx_native_to_eur: number | null
  entry_price_eur: number | null
  entry_price_usd: number | null
  entry_price_source: string
  barrier_up: number
  barrier_down: number
  horizon_days: number
  expiry_date: string
  benchmark_ticker: string
  status: VerdictOutcomeStatus
  label_date: string | null
  time_to_barrier_days: number | null
  terminal_return: number | null
  max_drawdown: number | null
  benchmark_return: number | null
  last_marked_at: string | null
  last_mark_date: string | null
  last_return: number | null
  mark_source: string | null
  mark_blocked_reason: string | null
  consecutive_blocked_marks: number
  notes: string | null
  created_at: string
  updated_at: string
}

export type OutcomeCohortSummary = {
  verdict: string
  total: number
  open: number
  pt_hit: number
  stop_hit: number
  expired: number
  delisted: number
  acquired: number
  median_last_return: number | null   // OPEN rows' marked-to-date median
}

// NUMERIC columns come back as strings from pg; INTEGER columns
// (horizon_days, time_to_barrier_days, consecutive_blocked_marks) already arrive
// as numbers, so they are deliberately absent from this list.
const OUTCOME_NUMERIC_FIELDS = [
  'quality_score', 'margin_of_safety', 'confidence_score',
  'entry_price_native', 'fx_native_to_eur', 'entry_price_eur', 'entry_price_usd',
  'barrier_up', 'barrier_down',
  'terminal_return', 'max_drawdown', 'benchmark_return', 'last_return',
]

function convertOutcomeNumericFields(row: Record<string, unknown>): VerdictOutcome {
  const result = { ...row } as Record<string, unknown>
  for (const field of OUTCOME_NUMERIC_FIELDS) {
    if (result[field] !== null && result[field] !== undefined) {
      const converted = Number(result[field])
      result[field] = isNaN(converted) ? null : converted
    }
  }
  return result as unknown as VerdictOutcome
}

// The table is created by the Python migration; a web deploy that lands first
// (or a fresh DB) simply has no table yet. Treat 42P01 (undefined_table) as
// "no data yet" rather than an error.
function isUndefinedTable(e: unknown): boolean {
  return (e as { code?: string })?.code === '42P01'
}

export async function getVerdictOutcomes(
  status?: VerdictOutcomeStatus,
): Promise<VerdictOutcome[]> {
  try {
    const { rows } = status
      ? await sql`
          SELECT * FROM mosee_verdict_outcomes
          WHERE status = ${status}
          ORDER BY ticker, entry_analysis_date DESC
        `
      : await sql`
          SELECT * FROM mosee_verdict_outcomes
          ORDER BY ticker, entry_analysis_date DESC
        `
    return rows.map(row => convertOutcomeNumericFields(row as Record<string, unknown>))
  } catch (e) {
    if (isUndefinedTable(e)) return []
    throw e
  }
}

export async function getOutcomeCohortSummary(): Promise<OutcomeCohortSummary[]> {
  try {
    const { rows } = await sql`
      SELECT
        verdict,
        COUNT(*)::int AS total,
        COUNT(*) FILTER (WHERE status = 'OPEN')::int AS open,
        COUNT(*) FILTER (WHERE status = 'PT_HIT')::int AS pt_hit,
        COUNT(*) FILTER (WHERE status = 'STOP_HIT')::int AS stop_hit,
        COUNT(*) FILTER (WHERE status = 'EXPIRED')::int AS expired,
        COUNT(*) FILTER (WHERE status = 'DELISTED')::int AS delisted,
        COUNT(*) FILTER (WHERE status = 'ACQUIRED')::int AS acquired,
        PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY last_return)
          FILTER (WHERE status = 'OPEN' AND last_return IS NOT NULL) AS median_last_return
      FROM mosee_verdict_outcomes
      GROUP BY verdict
      ORDER BY verdict
    `
    return rows.map(row => {
      const r = row as Record<string, unknown>
      const median = r.median_last_return
      return {
        ...r,
        median_last_return:
          median !== null && median !== undefined && !isNaN(Number(median))
            ? Number(median)
            : null,
      } as unknown as OutcomeCohortSummary
    })
  } catch (e) {
    if (isUndefinedTable(e)) return []
    throw e
  }
}

/**
 * The most recent Quality Capitulation narrative assessment for a ticker, for signed-in
 * people only. The author is left out: it is the email of whoever wrote it.
 *
 * Returns null when none exists — which is the normal state and the reason
 * qc_total is null for most rows. A missing assessment is not a failure; it means
 * the judgement has not been made yet.
 */
export async function getQCAssessment(ticker: string): Promise<QCAssessment | null> {
  try {
    const res = await sql`
      SELECT ticker, assessed_at, verdict, conviction, answers, notes,
             drawdown_at_assessment, qc_mechanical_at_assessment
      FROM mosee_qc_assessments
      WHERE ticker = ${ticker}
      ORDER BY assessed_at DESC
      LIMIT 1
    `
    const row = res.rows[0] as Record<string, unknown> | undefined
    if (!row) return null
    return {
      ticker: String(row.ticker),
      assessed_at: row.assessed_at instanceof Date
        ? row.assessed_at.toISOString().slice(0, 10)
        : String(row.assessed_at).slice(0, 10),
      verdict: row.verdict as QCAssessment['verdict'],
      conviction: row.conviction as QCAssessment['conviction'],
      answers: (row.answers as Record<string, string>) ?? {},
      notes: (row.notes as string) ?? null,
      drawdown_at_assessment:
        row.drawdown_at_assessment != null ? Number(row.drawdown_at_assessment) : null,
      qc_mechanical_at_assessment:
        row.qc_mechanical_at_assessment != null ? Number(row.qc_mechanical_at_assessment) : null,
    }
  } catch (e) {
    // The table may not exist yet on a pre-migration database. No assessment is
    // the correct, honest answer there. Any other failure must show as one: an empty
    // form would invite somebody to write over an assessment that is there.
    if (isUndefinedTable(e)) return null
    throw e
  }
}

// ─── My picks: each person's own list (mosee_user_picks) ───────────────────

export async function getUserPicks(userId: string): Promise<string[]> {
  const { rows } = await sql`
    SELECT ticker FROM mosee_user_picks
    WHERE user_id = ${userId}
    ORDER BY created_at DESC
  `
  return rows.map(row => String(row.ticker))
}

export async function addUserPick(userId: string, ticker: string): Promise<void> {
  await sql`
    INSERT INTO mosee_user_picks (user_id, ticker)
    VALUES (${userId}, ${ticker})
    ON CONFLICT (user_id, ticker) DO NOTHING
  `
}

export async function removeUserPick(userId: string, ticker: string): Promise<void> {
  await sql`DELETE FROM mosee_user_picks WHERE user_id = ${userId} AND ticker = ${ticker}`
}

// ─── FAF: AI scuttlebutt reports (mosee_faf_reports) ───────────────────────

export interface FafRun {
  id: string
  ticker: string
  status: 'running' | 'done' | 'failed'
  session_id: string | null
  requested_at: Date
  finished_at: Date | null
  report: FafReport | null
  error: string | null
}

/** The newest report for a stock, and the newest finished one. */
export async function getFafRuns(ticker: string): Promise<{ latest: FafRun | null; finished: FafRun | null }> {
  const { rows } = await sql<FafRun>`
    (SELECT id, ticker, status, session_id, requested_at, finished_at, report, error
     FROM mosee_faf_reports WHERE ticker = ${ticker}
     ORDER BY requested_at DESC LIMIT 1)
    UNION
    (SELECT id, ticker, status, session_id, requested_at, finished_at, report, error
     FROM mosee_faf_reports WHERE ticker = ${ticker} AND status = 'done'
     ORDER BY requested_at DESC LIMIT 1)
    ORDER BY requested_at DESC
  `
  return { latest: rows[0] ?? null, finished: rows.find(row => row.status === 'done') ?? null }
}

export interface FafListing {
  ticker: string
  company_name: string | null
  signal: FafReport['signal']
  headline: string
  dropped: number
  requested_at: Date
}

/** The newest finished report for each stock, newest first. */
export async function getFafListings(): Promise<FafListing[]> {
  const { rows } = await sql<FafListing>`
    SELECT ticker, requested_at, report->>'signal' AS signal, report->>'headline' AS headline,
           COALESCE((report->>'dropped')::int, 0) AS dropped,
           (SELECT company_name FROM mosee_stock_analyses s WHERE s.ticker = latest.ticker
            ORDER BY analysis_date DESC LIMIT 1) AS company_name
    FROM (SELECT DISTINCT ON (ticker) ticker, requested_at, report
          FROM mosee_faf_reports WHERE status = 'done' ORDER BY ticker, requested_at DESC) latest
    ORDER BY requested_at DESC LIMIT 100
  `
  return rows
}

export async function countFafRunsThisMonth(): Promise<number> {
  const { rows } = await sql`
    SELECT count(*)::int AS n FROM mosee_faf_reports WHERE requested_at >= date_trunc('month', now())
  `
  return Number(rows[0].n)
}

/** Reserves a report. Failed ones count towards the month, because they cost money too. */
export async function claimFafRun(
  ticker: string, userId: string, capCents: number, monthlyLimit: number,
): Promise<{ id: string } | 'busy' | 'limit'> {
  return inTransaction(async client => {
    // One request at a time, so two people cannot both take the month's last report.
    await client.query("SELECT pg_advisory_xact_lock(hashtext('mosee_faf_reports'))")
    const { rows: [now] } = await client.query<{ busy: boolean; used: number }>(`
      SELECT EXISTS (SELECT 1 FROM mosee_faf_reports WHERE ticker = $1 AND status = 'running') AS busy,
             (SELECT count(*)::int FROM mosee_faf_reports WHERE requested_at >= date_trunc('month', now())) AS used
    `, [ticker])
    if (now.busy) return 'busy'
    if (now.used >= monthlyLimit) return 'limit'
    const { rows } = await client.query<{ id: string }>(
      'INSERT INTO mosee_faf_reports (ticker, requested_by, cap_cents) VALUES ($1, $2, $3) RETURNING id',
      [ticker, userId, capCents])
    return rows[0]
  })
}

/** For a report that never started, and so cost nothing. */
export async function dropFafRun(id: string): Promise<void> {
  await sql`DELETE FROM mosee_faf_reports WHERE id = ${id} AND session_id IS NULL`
}

export async function setFafSession(id: string, sessionId: string): Promise<void> {
  await sql`UPDATE mosee_faf_reports SET session_id = ${sessionId} WHERE id = ${id}`
}

// Two open pages can both find the report finished. Only the first one saves it.
export async function finishFafRun(id: string, report: FafReport, costCents: number | null): Promise<void> {
  await sql`
    UPDATE mosee_faf_reports
    SET status = 'done', finished_at = now(), report = ${JSON.stringify(report)}::jsonb, cost_cents = ${costCents}
    WHERE id = ${id} AND status = 'running'
  `
}

export async function failFafRun(id: string, error: string, costCents: number | null): Promise<void> {
  await sql`
    UPDATE mosee_faf_reports
    SET status = 'failed', finished_at = now(), error = ${error}, cost_cents = ${costCents}
    WHERE id = ${id} AND status = 'running'
  `
}

// ─── FAF: chats (mosee_faf_chats) ──────────────────────────────────────────

export interface FafChat {
  id: string
  session_id: string | null
  /** The stock it is about, or null for a chat about nothing in particular. */
  ticker: string | null
  report: FafReport | null
  reported_at: Date | null
}

const FAF_CHAT = `
  SELECT chat.id, chat.session_id, COALESCE(chat.ticker, report.ticker) AS ticker, report.report, report.requested_at AS reported_at
  FROM mosee_faf_chats chat LEFT JOIN mosee_faf_reports report ON report.id = chat.report_id`

/** A person's own chat. Somebody else's is not found. */
export async function getFafChat(id: string, userId: string): Promise<FafChat | null> {
  const { rows } = await sql.query<FafChat>(`${FAF_CHAT} WHERE chat.id = $1 AND chat.user_id = $2`, [id, userId])
  return rows[0] ?? null
}

/** The newest chat about this report, this stock when it has no report, or nothing in particular. */
export async function getNewestFafChat(userId: string, ticker: string | null, reportId: string | null): Promise<FafChat | null> {
  const { rows } = await sql.query<FafChat>(`${FAF_CHAT}
    WHERE chat.user_id = $1 AND chat.session_id IS NOT NULL AND COALESCE(chat.report_id::text, chat.ticker, '') = $2
    ORDER BY chat.started_at DESC LIMIT 1
  `, [userId, reportId ?? ticker ?? ''])
  return rows[0] ?? null
}

export interface FafChatListing {
  id: string
  ticker: string | null
  title: string | null
  started_at: Date
}

export async function getFafChatListings(userId: string): Promise<FafChatListing[]> {
  const { rows } = await sql<FafChatListing>`
    SELECT chat.id, COALESCE(chat.ticker, report.ticker) AS ticker, chat.title, chat.started_at
    FROM mosee_faf_chats chat LEFT JOIN mosee_faf_reports report ON report.id = chat.report_id
    WHERE chat.user_id = ${userId} AND chat.session_id IS NOT NULL
    ORDER BY chat.started_at DESC LIMIT 50
  `
  return rows
}

export async function countFafChatsThisMonth(): Promise<number> {
  const { rows } = await sql`
    SELECT count(*)::int AS n FROM mosee_faf_chats WHERE started_at >= date_trunc('month', now())
  `
  return Number(rows[0].n)
}

/**
 * Keeps a place for a new chat before any money is spent. The page chooses the id, so the
 * same first question sent twice is one chat.
 */
export async function claimFafChat(
  chat: { id: string; userId: string; ticker: string | null; reportId: string | null; title: string; questionId: string }, capCents: number, monthlyLimit: number,
): Promise<'new' | 'busy' | 'limit'> {
  return inTransaction(async client => {
    await client.query("SELECT pg_advisory_xact_lock(hashtext('mosee_faf_chats'))")
    const { rows: [{ taken, used }] } = await client.query<{ taken: boolean; used: number }>(`
      SELECT EXISTS (SELECT 1 FROM mosee_faf_chats WHERE id = $1) AS taken,
             (SELECT count(*)::int FROM mosee_faf_chats WHERE started_at >= date_trunc('month', now())) AS used
    `, [chat.id])
    if (taken) return 'busy'
    if (used >= monthlyLimit) return 'limit'
    await client.query(
      'INSERT INTO mosee_faf_chats (id, user_id, ticker, report_id, title, question_ids, cap_cents) VALUES ($1, $2, $3, $4, $5, ARRAY[$6::uuid], $7)',
      [chat.id, chat.userId, chat.ticker, chat.reportId, chat.title, chat.questionId, capCents])
    return 'new'
  })
}

/** True for a question this chat has not been sent before. The same one twice is only passed on once. */
export async function claimFafQuestion(chatId: string, questionId: string): Promise<boolean> {
  const { rows } = await sql`
    UPDATE mosee_faf_chats SET question_ids = question_ids || ${questionId}::uuid
    WHERE id = ${chatId} AND NOT ${questionId}::uuid = ANY(question_ids) RETURNING id
  `
  return rows.length > 0
}

/** For a chat Claude refused to start, which cost nothing. */
export async function dropFafChat(id: string): Promise<void> {
  await sql`DELETE FROM mosee_faf_chats WHERE id = ${id} AND session_id IS NULL`
}

export async function setFafChatSession(id: string, sessionId: string): Promise<void> {
  await sql`UPDATE mosee_faf_chats SET session_id = ${sessionId} WHERE id = ${id}`
}

/** Every company MOSEE has analysed, by name. */
export async function getStockNames(): Promise<{ ticker: string; company_name: string | null }[]> {
  const { rows } = await sql`
    SELECT DISTINCT ON (ticker) ticker, company_name FROM mosee_stock_analyses ORDER BY ticker, analysis_date DESC
  `
  return rows.map(row => withCompanyDetails(row) as { ticker: string; company_name: string | null })
}
