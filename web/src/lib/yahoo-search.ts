/** Yahoo's public search: a company name, a ticker or an ISIN to its listings. Server only. */

export interface Listing {
  symbol: string
  name: string
  exchange: string
  type: string
}

interface YahooQuote {
  symbol?: string
  shortname?: string
  longname?: string
  exchDisp?: string
  typeDisp?: string
  quoteType?: string
}

/** Null when Yahoo gave no answer, which is not the same as nothing found. */
export async function searchYahoo(query: string, types: string[], { typos = true } = {}): Promise<Listing[] | null> {
  // The typo tolerance finds EVPL.L for "evenplay". For a code it would find the wrong company.
  const url = `https://query2.finance.yahoo.com/v1/finance/search?q=${encodeURIComponent(query)}&quotesCount=8&newsCount=0${typos ? '&enableFuzzyQuery=true' : ''}`
  try {
    // Yahoo 429s default fetch user agents; mimic a browser.
    const response = await fetch(url, { headers: { 'User-Agent': 'Mozilla/5.0' }, signal: AbortSignal.timeout(5000) })
    if (!response.ok) return null
    const data = await response.json()
    const quotes: YahooQuote[] = Array.isArray(data?.quotes) ? data.quotes : []
    return quotes
      .filter(quote => types.includes(quote.quoteType ?? '') && quote.symbol)
      .map(quote => ({
        symbol: quote.symbol as string,
        name: quote.shortname || quote.longname || (quote.symbol as string),
        exchange: quote.exchDisp || '',
        type: quote.typeDisp || '',
      }))
  } catch {
    return null
  }
}

/** Small German exchanges, where a share hardly trades and its price can be old or for another listing. */
const SMALL_GERMAN = /\.(F|SG|MU|DU|HM|HA|BE)$/
export const isSmallGerman = (symbol: string) => SMALL_GERMAN.test(symbol)
const isGerman = (symbol: string) => isSmallGerman(symbol) || symbol.endsWith('.DE')

const NOT_A_NAME = new Set(['the', 'as', 'sa', 'se', 'nv', 'ag', 'plc', 'inc', 'corp', 'corporation', 'co', 'company', 'ltd', 'limited', 'kgaa', 'spa', 'ab', 'asa', 'oyj', 'ord', 'adr', 'na'])
const nameWords = (name: string) => name.toLowerCase().split(/[^\p{L}\p{N}]+/u).filter(word => word.length > 1 && !NOT_A_NAME.has(word))
/** Whether two names start with the same two words: "Novo-Nordisk AS" and "Novo Nordisk A/S", not "Apple Inc." and "Apple Hospitality". */
export function sameCompany(a: string, b: string): boolean {
  const [one, two] = [a, b].map(name => nameWords(name).slice(0, 2).join(' '))
  return one !== '' && one === two
}

/**
 * Brokers such as Revolut show German codes: EYX is Exor, NOV1 is Novo Nordisk. Yahoo knows
 * those only in Germany, or only as "PER.DE". This finds the company's other listings by its
 * name, main ones first. Empty when `code` is not such a code, null when Yahoo gave no answer.
 * `listings` is what it found.
 */
export async function listingsOfGermanCode(code: string, listings: Listing[], types: string[]): Promise<Listing[] | null> {
  const wanted = code.toUpperCase()
  if (!/^[A-Z0-9]{2,5}$/.test(wanted)) return []
  let german = listings.filter(({ symbol }) => symbol.split('.')[0] === wanted)
  if (german.some(({ symbol }) => !isGerman(symbol))) return []
  if (german.length === 0) {
    const xetra = await searchYahoo(`${wanted}.DE`, types, { typos: false })
    if (xetra === null) return null
    german = xetra.filter(({ symbol }) => symbol === `${wanted}.DE`)
  }
  if (german.length === 0) return []
  // Yahoo pads these names ("Novo-Nordisk AS                Na"), and finds more without the legal form.
  const name = german[0].name.split(/\s{2,}/)[0].trim().replace(/[\s,]+(S\.?A\.?|SE|N\.?V\.?|AG|A\/?S|PLC|INC\.?)$/i, '')
  const found = await searchYahoo(name, types)
  if (found === null) return null
  const named = found.filter(listing => sameCompany(listing.name, name))
  const all = new Map([...named, ...german].map(listing => [listing.symbol, listing]))
  return [...all.values()].sort((a, b) => Number(isSmallGerman(a.symbol)) - Number(isSmallGerman(b.symbol)))
}
