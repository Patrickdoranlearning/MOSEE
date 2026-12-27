/**
 * MOSEE Database Client for Next.js
 *
 * Connects to PostgreSQL (Supabase) to retrieve stock analysis data
 * written by the Python weekly analysis scripts.
 */

import { sql } from '@/lib/pg'
import { withCompanyName } from '@/lib/company-names'
import { hideOldRating, OLD_RULES } from '@/types/mosee'
import type { StockAnalysis, StockSummary, DashboardRow, PickRow, TopPick, NearPick, StockRawData, RawFinancialStatement, ScreenerRow, Verdict, QCAssessment } from '@/types/mosee'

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

  const result = withCompanyName(hideOldRating(row))

  for (const field of numericFields) {
    if (result[field] !== null && result[field] !== undefined) {
      const converted = Number(result[field])
      // Guard against NaN from bad data
      result[field] = isNaN(converted) ? null : converted
    }
  }

  return result as unknown as StockAnalysis
}

// Only interpolate column names from the fixed lists below. Older databases
// may lack a display field. Retry undefined-column errors with nulls for those
// fields, keeping ticker, analysis_date and verdict mandatory for ranking.
async function queryListings(columns: string[], order: string, params: number[] = []) {
  const select = (fields: string[]) => sql.query(`
    SELECT ticker, verdict, ${columns.join(', ')} FROM (
      SELECT DISTINCT ON (ticker) ticker, ${RATING}, ${fields.join(', ')}
      FROM mosee_stock_analyses
      ORDER BY ticker, analysis_date DESC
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
    return select(columns.map(name => available.has(name) ? name : `NULL AS ${name}`))
  }
}

const cardColumns = [
  'company_name', 'industry', 'current_price', 'quality_grade', 'quality_score',
  'margin_of_safety', 'has_margin_of_safety', 'buy_below_price', 'pad_mosee', 'dcf_mosee', 'book_mosee',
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
    (margin_of_safety IS NULL),
    quality_score DESC NULLS LAST
`

export async function getStockListings(): Promise<DashboardRow[]> {
  const { rows } = await queryListings([...cardColumns, 'country', 'cap_size'], listingOrder)
  return rows.map(row => convertNumericFields(row))
}

export async function getPickRows() {
  const columns = [...cardColumns, 'country', 'cap_size', 'analysis_date']
  const { rows } = await queryListings(columns, listingOrder)
  const picks: PickRow[] = rows.map(row => {
    const stock = { ...row }
    delete stock.analysis_date
    delete stock.quality_score
    return convertNumericFields(stock)
  })
  return { picks, analysisDate: rows[0]?.analysis_date as string | undefined }
}

export async function getTopPicks(limit: number = 10): Promise<TopPick[]> {
  const { rows } = await queryListings([...cardColumns, 'strengths'], `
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
 * Good companies that are only too dear, nearest to their buy price first.
 *
 * Wrong or missing data is what makes a stock look cheapest, so only price may fail:
 * the margin of safety, and an earnings score that is known and merely low. Unknown or
 * negative earnings, short history and unproven survival all keep a stock out.
 */
export async function getNearPicks(limit: number = 6): Promise<NearPick[]> {
  const { rows } = await sql.query(`
    SELECT a.ticker, a.company_name, a.industry, a.current_price, a.quality_grade,
           a.quality_score, a.buy_below_price
    FROM (
      SELECT DISTINCT ON (ticker) id, quality_score, margin_of_safety, ${IS_OLD_RULES} AS old_rules
      FROM mosee_stock_analyses
      ORDER BY ticker, analysis_date DESC
    ) latest
    JOIN mosee_stock_analyses a ON a.id = latest.id
    WHERE NOT latest.old_rules
      AND latest.quality_score >= 65
      AND latest.margin_of_safety > 0
      AND a.buy_below_price > 0
      AND a.current_price > a.buy_below_price
      AND jsonb_array_length(a.all_metrics->'verdict_rationale'->'gates') > 0
      AND NOT EXISTS (
        SELECT 1 FROM jsonb_array_elements(a.all_metrics->'verdict_rationale'->'gates') gate
        WHERE gate->>'passed' = 'false'
          AND gate->>'gate' <> 'Margin of Safety'
          AND NOT (gate->>'gate' = 'Earnings Power' AND gate->>'detail' LIKE 'MOSEE score%')
      )
      AND a.all_metrics->'return_screen' @>
        '{"short_history": false, "research_capped": false, "survival_capped": false}'
    ORDER BY a.buy_below_price / a.current_price DESC
    LIMIT $1
  `, [limit])

  return rows.map(row => convertNumericFields(row) as unknown as NearPick)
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

/**
 * Get lightweight stock summaries for search and dashboard.
 * Excludes heavy JSON fields (all_metrics, perspectives, concerns, action_items).
 */
export async function getStockSummaries(): Promise<StockSummary[]> {
  // implied_annual_return is added by a Python migration that runs on the next
  // analysis. In a DB that hasn't migrated yet the column is missing, so we try
  // the full SELECT first and fall back to the legacy column list on error.
  let rows: Record<string, unknown>[]
  try {
    const res = await sql.query(`
      SELECT * FROM (
        SELECT DISTINCT ON (ticker)
          id, ticker, company_name, industry, country, cap_size,
          current_price, market_cap, ${RATING}, quality_grade, quality_score,
          margin_of_safety, has_margin_of_safety, buy_below_price,
          valuation_conservative, valuation_base, valuation_optimistic,
          pad_mosee, dcf_mosee, book_mosee,
          confidence_level, confidence_score, implied_annual_return, strengths
        FROM mosee_stock_analyses
        ORDER BY ticker, analysis_date DESC
      ) latest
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
        quality_score DESC NULLS LAST
    `)
    rows = res.rows as Record<string, unknown>[]
  } catch {
    const res = await sql.query(`
      SELECT * FROM (
        SELECT DISTINCT ON (ticker)
          id, ticker, company_name, industry, country, cap_size,
          current_price, market_cap, ${RATING}, quality_grade, quality_score,
          margin_of_safety, has_margin_of_safety, buy_below_price,
          valuation_conservative, valuation_base, valuation_optimistic,
          pad_mosee, dcf_mosee, book_mosee,
          confidence_level, confidence_score, strengths
        FROM mosee_stock_analyses
        ORDER BY ticker, analysis_date DESC
      ) latest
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
        quality_score DESC NULLS LAST
    `)
    rows = res.rows as Record<string, unknown>[]
  }

  const summaryNumericFields = [
    'current_price', 'market_cap', 'quality_score', 'margin_of_safety',
    'buy_below_price', 'valuation_conservative', 'valuation_base', 'valuation_optimistic',
    'pad_mosee', 'dcf_mosee', 'book_mosee', 'confidence_score', 'implied_annual_return'
  ]

  const qcFields = [
    'qc_mechanical', 'qc_low', 'qc_total', 'qc_status', 'qc_band',
    'qc_drawdown', 'qc_normalized_ebit', 'qc_net_debt_ebitda', 'qc_statement_years',
  ]

  return rows.map(row => {
    const result = withCompanyName(hideOldRating(row))
    if (!('implied_annual_return' in result)) result.implied_annual_return = null
    // The fallback query above (pre-migration DB) selects none of the QC columns.
    // Fill them explicitly so a row reads "not assessed" rather than undefined.
    for (const f of qcFields) if (!(f in result)) result[f] = null
    for (const field of summaryNumericFields) {
      if (result[field] !== null && result[field] !== undefined) {
        const converted = Number(result[field])
        result[field] = isNaN(converted) ? null : converted
      }
    }
    return result as unknown as StockSummary
  })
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
// "no data yet" rather than an error — mirrors getStockSummaries' fallback.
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
 * Get latest-per-ticker rows for the Screener page.
 *
 * implied_annual_return is added by a Python migration that runs on the next
 * analysis. In a DB that hasn't migrated yet the column is missing, so we try
 * the SELECT that includes it first and fall back to the same SELECT without
 * it on error — those rows then carry implied_annual_return: null.
 */
export async function getScreenerRows(): Promise<ScreenerRow[]> {
  let rows: Record<string, unknown>[]
  try {
    const res = await sql.query(`
      SELECT DISTINCT ON (ticker)
        ticker, company_name, industry, country, cap_size, analysis_date,
        current_price, market_cap, ${RATING}, quality_grade, quality_score,
        margin_of_safety, valuation_conservative, valuation_base, valuation_optimistic,
        all_metrics->'return_screen' AS return_screen,
        valuation_confidence, confidence_score, confidence_level, implied_annual_return,
        qc_mechanical, qc_low, qc_total, qc_status, qc_band,
        qc_drawdown, qc_normalized_ebit, qc_net_debt_ebitda, qc_statement_years
      FROM mosee_stock_analyses
      ORDER BY ticker, analysis_date DESC
    `)
    rows = res.rows as Record<string, unknown>[]
  } catch {
    const res = await sql.query(`
      SELECT DISTINCT ON (ticker)
        ticker, company_name, industry, country, cap_size, analysis_date,
        current_price, market_cap, ${RATING}, quality_grade, quality_score,
        margin_of_safety, valuation_conservative, valuation_base, valuation_optimistic,
        all_metrics->'return_screen' AS return_screen,
        valuation_confidence, confidence_score, confidence_level
      FROM mosee_stock_analyses
      ORDER BY ticker, analysis_date DESC
    `)
    rows = res.rows as Record<string, unknown>[]
  }

  const screenerNumericFields = [
    'current_price', 'market_cap', 'quality_score', 'margin_of_safety',
    'valuation_conservative', 'valuation_base', 'valuation_optimistic',
    'confidence_score', 'implied_annual_return',
    'qc_mechanical', 'qc_low', 'qc_total', 'qc_drawdown',
    'qc_normalized_ebit', 'qc_net_debt_ebitda', 'qc_statement_years'
  ]

  return rows.map(row => {
    const result = withCompanyName(hideOldRating(row))
    if (!('implied_annual_return' in result)) result.implied_annual_return = null
    for (const field of screenerNumericFields) {
      if (result[field] !== null && result[field] !== undefined) {
        const converted = Number(result[field])
        result[field] = isNaN(converted) ? null : converted
      }
    }
    return result as unknown as ScreenerRow
  })
}

/**
 * The most recent Quality Capitulation narrative assessment for a ticker.
 *
 * Returns null when none exists — which is the normal state and the reason
 * qc_total is null for most rows. A missing assessment is not a failure; it means
 * the judgement has not been made yet.
 */
export async function getQCAssessment(ticker: string): Promise<QCAssessment | null> {
  try {
    const res = await sql`
      SELECT ticker, assessed_at, author, verdict, conviction, answers, notes,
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
      author: (row.author as string) ?? null,
      verdict: row.verdict as QCAssessment['verdict'],
      conviction: row.conviction as QCAssessment['conviction'],
      answers: (row.answers as Record<string, string>) ?? {},
      notes: (row.notes as string) ?? null,
      drawdown_at_assessment:
        row.drawdown_at_assessment != null ? Number(row.drawdown_at_assessment) : null,
      qc_mechanical_at_assessment:
        row.qc_mechanical_at_assessment != null ? Number(row.qc_mechanical_at_assessment) : null,
    }
  } catch {
    // The table may not exist yet on a pre-migration database. No assessment is
    // the correct, honest answer there.
    return null
  }
}
