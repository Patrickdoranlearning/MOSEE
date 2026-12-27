/**
 * One stock search for every search box: ticker or company name, best match first,
 * with small typos forgiven ("novatis" finds Novartis).
 */

export interface Searchable {
  ticker: string
  company_name?: string | null
  industry?: string | null
}

// Lower case, accents off ("Nestlé" -> "nestle"), punctuation to spaces.
function normalise(text: string): string {
  return text
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/['’]/g, '')
    .replace(/[^\p{L}\p{N}]+/gu, ' ')
    .trim()
}

// True when a and b are at most `limit` single-letter changes apart.
function within(a: string, b: string, limit: number): boolean {
  if (Math.abs(a.length - b.length) > limit) return false
  let previous = Array.from({ length: b.length + 1 }, (_, i) => i)
  for (let i = 1; i <= a.length; i++) {
    const row = [i]
    for (let j = 1; j <= b.length; j++) {
      row[j] = Math.min(
        previous[j] + 1,
        row[j - 1] + 1,
        previous[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1)
      )
    }
    if (Math.min(...row) > limit) return false
    previous = row
  }
  return previous[b.length] <= limit
}

// Lower is better; null is no match.
function rank(stock: Searchable, query: string): number | null {
  const ticker = normalise(stock.ticker)
  if (ticker === query) return 0
  // "nesn" is NESN.SW: the part after the dot is only the exchange.
  if (normalise(stock.ticker.split('.')[0]) === query) return 1
  const name = normalise(stock.company_name ?? '')
  if (name === query) return 1
  if (name.startsWith(`${query} `)) return 2
  if (ticker.startsWith(query)) return 3
  if (name.startsWith(query)) return 4
  if (` ${name}`.includes(` ${query}`)) return 5
  if (ticker.includes(query) || name.includes(query)) return 6
  return null
}

// Typos are only forgiven in longer words, where a near miss is not another company.
function isTypoOf(stock: Searchable, query: string): boolean {
  if (query.length < 5) return false
  const limit = query.length >= 8 ? 2 : 1
  const words = normalise(stock.company_name ?? '').split(' ')
  const size = query.split(' ').length
  for (let i = 0; i + size <= words.length; i++) {
    if (within(query, words.slice(i, i + size).join(' '), limit)) return true
  }
  return false
}

/** Matching stocks, best first. Equal matches keep the order they came in. */
export function searchStocks<T extends Searchable>(stocks: T[], text: string): T[] {
  if (!text.trim()) return stocks
  const query = normalise(text)
  if (!query) return []

  const matches: { stock: T; score: number }[] = []
  for (const stock of stocks) {
    const score = rank(stock, query)
    if (score !== null) matches.push({ stock, score })
  }
  if (matches.length === 0) return stocks.filter(stock => isTypoOf(stock, query))
  return matches.sort((a, b) => a.score - b.score).map(match => match.stock)
}

/** For the tables, which also find stocks by industry: those follow the name matches. */
export function searchStocksAndIndustries<T extends Searchable>(stocks: T[], text: string): T[] {
  const found = searchStocks(stocks, text)
  const query = normalise(text)
  if (!query) return found
  const seen = new Set(found)
  return [...found, ...stocks.filter(s => !seen.has(s) && normalise(s.industry ?? '').includes(query))]
}
