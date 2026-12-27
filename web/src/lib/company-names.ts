import { readFileSync } from 'node:fs'
import path from 'node:path'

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

let names: Map<string, string> | undefined

/**
 * Analyses saved before the universe file had names hold the ticker as the company
 * name. Show the real one. A name the analysis did store is left alone.
 */
export function withCompanyName<T extends { ticker?: unknown; company_name?: unknown }>(row: T): T {
  if (row.company_name && row.company_name !== row.ticker) return row
  if (!names) {
    try {
      // Columns: ticker,cap,country,industry,financial_currency,currency,name
      names = new Map(readUniverse().filter(c => c[6]).map(c => [c[0].toUpperCase(), c[6]]))
    } catch (error) {
      console.error('Company names unavailable', error)
      names = new Map()
    }
  }
  const name = names.get(String(row.ticker).toUpperCase())
  return name ? { ...row, company_name: name } : row
}
