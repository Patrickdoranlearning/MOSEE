/**
 * Which listing a line of a broker's file is about. Server only.
 * An ISIN is the same share on every exchange, so its main listing gives the right value,
 * also when it was bought elsewhere in another currency.
 */

import { brokerCurrency, type Quote } from '@/lib/holdings'
import { getQuotes } from '@/lib/quotes'
import { parseTicker } from '@/lib/ticker'
import { isSmallGerman, listingsOfGermanCode, sameCompany, searchYahoo, type Listing } from '@/lib/yahoo-search'

export interface FoundListing {
  ticker: string
  name: string
  exchange: string
  quote: Quote | null
  /** False when it was found by its ticker or name alone, which another company may share. */
  sure: boolean
}

/** 'no answer': Yahoo did not reply, so it is worth asking again. */
export type ListingAnswer = FoundListing | 'not found' | 'no answer'

const HELD = ['EQUITY', 'ETF', 'MUTUALFUND']

async function withQuote(listing: Listing, sure: boolean): Promise<FoundListing | null> {
  const ticker = parseTicker(listing.symbol)
  if (!ticker) return null
  return { ticker, name: listing.name, exchange: listing.exchange, quote: (await getQuotes([ticker])).get(ticker) ?? null, sure }
}

export async function findListing({ isin, ticker, name, currency }: Record<'isin' | 'ticker' | 'name' | 'currency', string | null>): Promise<ListingAnswer> {
  if (isin) {
    const listings = await searchYahoo(isin, HELD, { typos: false })
    if (listings === null) return 'no answer'
    const found = listings[0] && await withQuote(listings[0], true)
    if (found) return found
  }
  // "LSE:VOD" is VOD, and "BRK.B" or "BRK B" is BRK-B at Yahoo.
  const wanted = ticker?.split(':').at(-1)?.trim().replace(/\.US$/, '').replace(/[. ]([AB])$/, '-$1')
  if (!wanted) {
    if (isin || !name) return 'not found'
    const named = await searchYahoo(name, HELD)
    if (named === null) return 'no answer'
    return (named[0] && await withQuote(named[0], false)) ?? 'not found'
  }
  const listings = await searchYahoo(wanted, HELD, { typos: false })
  if (listings === null) return 'no answer'

  const same = [
    ...listings.filter(({ symbol }) => symbol === wanted),
    ...listings.filter(({ symbol }) => symbol !== wanted && !wanted.includes('.') && symbol.split('.')[0] === wanted),
  ]
  // NOV1 is only on small German exchanges, at a price that is not that of the shares a broker
  // sells under that code. The main listing is, but it was found by name, so a person checks it.
  const guessed = same.every(({ symbol }) => isSmallGerman(symbol))
  const listed = guessed ? await listingsOfGermanCode(wanted, listings, HELD) : []
  if (listed === null) return 'no answer'
  const candidates = (await Promise.all((listed.length > 0 ? listed : same).map(listing => withQuote(listing, false)))).filter(found => found !== null)
  if (currency === null) return candidates[0] ?? 'not found'
  // VOD in dollars is New York, VOD in pounds is London.
  const paidIn = brokerCurrency(currency)
  const matching = candidates.filter(({ quote }) => quote?.currency === paidIn)
  if (matching.length === 0) return 'not found'
  // ANT is one company in New York and another in Germany, and the file may name a third.
  const oneCompany = [...same.map(listing => listing.name), ...(name ? [name] : [])].every(each => sameCompany(each, matching[0].name))
  // "LSE:VOD" names an exchange that is not checked here.
  return { ...matching[0], sure: !guessed && oneCompany && matching.length === 1 && !ticker!.includes(':') }
}
