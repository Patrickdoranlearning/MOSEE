/**
 * The stock list as it travels to the browser: one array per column instead of one
 * object per stock, so 6,000 stocks do not repeat every field name. Figures are sent
 * exactly as stored, because the screens compare them with fixed limits.
 */

import type { PendingStock, StockRow, TickerEntry } from '@/types/mosee'

/** How many rows a page renders itself before the full list arrives. */
export const FIRST_ROWS = 50

export interface Columns {
  names: string[]
  values: unknown[][] // values[i] holds every row's value for names[i]
}

export interface StockListPayload {
  analysed: Columns
  pending: Columns
}

export interface StockList {
  analysed: StockRow[]
  pending: PendingStock[]
}

export function toColumns(rows: object[]): Columns {
  const names = Object.keys(rows[0] ?? {})
  return { names, values: names.map(name => rows.map(row => (row as Record<string, unknown>)[name] ?? null)) }
}

export function fromColumns<T>({ names, values }: Columns): T[] {
  return (values[0] ?? []).map((_, row) =>
    Object.fromEntries(names.map((name, column) => [name, values[column][row]])) as T
  )
}

const NOT_RATED: Omit<TickerEntry, keyof PendingStock | 'analyzed'> = {
  analysis_date: null, current_price: null, verdict: null, quality_grade: null, quality_score: null,
  margin_of_safety: null, has_margin_of_safety: false, buy_below_price: null, mosee_score: null,
  valuation_conservative: null, valuation_base: null, valuation_confidence: null,
  confidence_score: null, confidence_level: null, implied_annual_return: null, return_screen: null,
  qc_mechanical: null, qc_low: null, qc_total: null, qc_status: null, qc_band: null,
  qc_drawdown: null, qc_statement_years: null,
}

/** Rows for the Stocks page, which also lists stocks MOSEE has not analysed. */
export function toTickerEntries({ analysed, pending }: StockList): TickerEntry[] {
  return [
    ...analysed.map(stock => ({ ...stock, analyzed: true })),
    ...pending.map(stock => ({
      ...stock,
      analyzed: false,
      ...NOT_RATED,
    })),
  ]
}
