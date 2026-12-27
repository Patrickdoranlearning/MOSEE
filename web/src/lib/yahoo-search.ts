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
