/**
 * Live prices and exchange rates from Yahoo, for the person's own holdings.
 * Server only. A price Yahoo cannot give falls back to the last close MOSEE stored.
 */

import { sql } from '@/lib/pg'
import { toMajorUnits, type Quote, type UsdRates } from '@/lib/holdings'

const FRESH_MS = 10 * 60 * 1000
const AT_ONCE = 8

interface YahooMeta {
  currency?: string
  regularMarketPrice?: number
  regularMarketTime?: number
}

// Kept here and not in Next's cache, which would first show the previous visit's price.
const recent = new Map<string, { quote: Quote; until: number }>()

async function fromYahoo(symbol: string): Promise<Quote | null> {
  const known = recent.get(symbol)
  if (known && known.until > Date.now()) return known.quote
  try {
    const response = await fetch(
      `https://query1.finance.yahoo.com/v8/finance/chart/${encodeURIComponent(symbol)}?range=1d&interval=1d`,
      // Yahoo refuses the default user agent; see /api/ticker-search.
      { headers: { 'User-Agent': 'Mozilla/5.0' }, signal: AbortSignal.timeout(6_000), cache: 'no-store' },
    )
    if (!response.ok) return null
    const meta = (await response.json())?.chart?.result?.[0]?.meta as YahooMeta | undefined
    const price = meta?.regularMarketPrice
    if (!meta?.currency || !meta.regularMarketTime || !price || !Number.isFinite(price) || price <= 0) return null
    const quote = {
      ...toMajorUnits(price, meta.currency),
      day: new Date(meta.regularMarketTime * 1000).toISOString().slice(0, 10),
    }
    recent.set(symbol, { quote, until: Date.now() + FRESH_MS })
    return quote
  } catch {
    return null
  }
}

/** A few at a time, so Yahoo does not refuse. */
export async function askEach<Item, Answer>(items: Item[], ask: (item: Item) => Promise<Answer>): Promise<Answer[]> {
  const answers: Answer[] = []
  for (let i = 0; i < items.length; i += AT_ONCE) {
    answers.push(...(await Promise.all(items.slice(i, i + AT_ONCE).map(ask))))
  }
  return answers
}

/** Closes are stored in major units; `days` are days of the year. */
async function storedCloses(tickers: string[]): Promise<Map<string, Quote>> {
  const { rows } = await sql`
    SELECT DISTINCT ON (ticker) ticker, currency, closes[cardinality(closes)] AS price,
           (make_date(year, 1, 1) + days[cardinality(days)]::int - 1)::text AS day
    FROM mosee_price_history
    WHERE ticker = ANY(${tickers})
    ORDER BY ticker, year DESC
  `
  return new Map(rows
    .filter(row => Number(row.price) > 0)
    .map(row => [row.ticker, { price: Number(row.price), currency: row.currency, day: row.day }]))
}

/** Tickers without any price are absent. */
export async function getQuotes(tickers: string[]): Promise<Map<string, Quote>> {
  const wanted = [...new Set(tickers)]
  const answers = await askEach(wanted, fromYahoo)
  const quotes = new Map<string, Quote>()
  answers.forEach((quote, i) => {
    if (quote) quotes.set(wanted[i], quote)
  })
  const missing = wanted.filter(ticker => !quotes.has(ticker))
  if (missing.length > 0) {
    for (const [ticker, quote] of await storedCloses(missing)) quotes.set(ticker, quote)
  }
  return quotes
}

/** Currencies without a rate are absent, so whatever needs them stays unknown. */
export async function getUsdRates(currencies: string[]): Promise<UsdRates> {
  const wanted = [...new Set(currencies)].filter(currency => currency !== 'USD')
  const answers = await askEach(wanted, currency => fromYahoo(`${currency}USD=X`))
  const rates = new Map([['USD', 1]])
  answers.forEach((rate, i) => {
    if (rate?.currency === 'USD') rates.set(wanted[i], rate.price)
  })
  return rates
}
