import { getQuotes } from '@/lib/quotes'
import { parseTicker } from '@/lib/ticker'
import { BadInput, forSignedIn } from '@/lib/wealth-api'

/** The price and currency of one share, shown while adding it. */
export const GET = forSignedIn(async request => {
  const ticker = parseTicker(request.nextUrl.searchParams.get('ticker') ?? '')
  const quote = ticker ? (await getQuotes([ticker])).get(ticker) : undefined
  if (!quote) throw new BadInput('No price found for that stock. Please try again, or pick another listing.')
  return quote
})
