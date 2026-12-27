import { findListing } from '@/lib/find-listing'
import { askEach } from '@/lib/quotes'
import { BadInput, forSignedIn, readBody } from '@/lib/wealth-api'

const MOST = 25

const short = (value: unknown) => (typeof value === 'string' && value.trim() && value.length <= 200 ? value.trim() : null)

/** The listings behind the codes of a broker's file, in the same order. */
export const POST = forSignedIn(async request => {
  const { stocks } = await readBody(request)
  if (!Array.isArray(stocks) || stocks.length > MOST) throw new BadInput(`Send at most ${MOST} stocks at a time.`)
  const asked = stocks.map(stock => ({ isin: short(stock?.isin), ticker: short(stock?.ticker), name: short(stock?.name), currency: short(stock?.currency) }))
  return { listings: await askEach(asked, findListing) }
})
