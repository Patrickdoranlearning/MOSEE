import { readFileSync } from 'node:fs'
import path from 'node:path'
import type { PendingStock } from '@/types/mosee'

/** The stock universe file, one array of cells per stock, header skipped. */
export function readUniverse(): string[][] {
  const file = path.join(process.cwd(), '..', 'data', 'ticker_data_enhanced.csv')
  return readFileSync(file, 'utf-8').trim().split('\n').slice(1).map(parseCSVLine)
}

function parseCSVLine(line: string): string[] {
  const fields: string[] = []
  let current = ''
  let inQuotes = false
  for (const ch of line) {
    if (ch === '"') inQuotes = !inQuotes
    else if (ch === ',' && !inQuotes) {
      fields.push(current)
      current = ''
    } else current += ch
  }
  fields.push(current)
  return fields
}

let universe: Map<string, string[]> | undefined

function universeEntry(ticker: string): string[] | undefined {
  if (!universe) {
    try {
      universe = new Map(readUniverse().map(cells => [cells[0].toUpperCase(), cells]))
    } catch (error) {
      console.error('Universe file unavailable', error)
      universe = new Map()
    }
  }
  return universe.get(ticker.toUpperCase())
}

/**
 * Fill gaps in a saved analysis from the universe file. Analyses saved before that file
 * had names hold the ticker as the company name; a few lack an industry, country or
 * size. Anything the analysis did store is left alone.
 */
export function withCompanyDetails<T extends Record<string, unknown>>(row: T): T {
  // Columns: ticker,cap,country,industry,financial_currency,currency,name
  const cells = universeEntry(String(row.ticker))
  if (!cells) return row
  const filled: Record<string, unknown> = { ...row }
  if (cells[6] && (!row.company_name || row.company_name === row.ticker)) filled.company_name = cells[6]
  for (const [field, column] of [['cap_size', 1], ['country', 2], ['industry', 3]] as const) {
    if (field in row && !row[field] && cells[column]) filled[field] = cells[column]
  }
  return filled as T
}

/** Stocks in the universe file that are not in the given analysed list. */
export function pendingStocks(analysed: { ticker: string }[]): PendingStock[] {
  const done = new Set(analysed.map(stock => stock.ticker.toUpperCase()))
  return readUniverse()
    .filter(cells => cells.length >= 6 && !done.has(cells[0].toUpperCase()))
    .map(([ticker, cap, country, industry, , , name]) => ({
      ticker,
      company_name: name || null,
      industry: industry || null,
      country: country || null,
      cap_size: cap || null,
    }))
}
