import { getQuotes } from '@/lib/quotes'
import { parseTicker } from '@/lib/ticker'
import { amount, BadInput, forSignedIn, found, readBody, rowId, text } from '@/lib/wealth-api'
import { createInvestment, updateShares } from '@/lib/wealth-tree-db'

function readShares(body: Record<string, unknown>) {
  const quantity = amount(body.quantity, 'Number of shares')
  if (quantity === 0) throw new BadInput('Number of shares must be more than 0.')
  const paid = body.paid == null ? null : amount(body.paid, 'Price paid')
  return { quantity, purchase_price: paid || null }
}

export const POST = forSignedIn(async (request, userId) => {
  const body = await readBody(request)
  const ticker = parseTicker(text(body.ticker, 'Stock'))
  const shares = readShares(body)
  // The price paid is in the currency the share trades in, so that has to be known.
  const quote = ticker ? (await getQuotes([ticker])).get(ticker) : undefined
  if (!ticker || !quote) throw new BadInput('No price found for that stock. Please try again, or pick another listing.')
  await createInvestment(userId, {
    ...shares,
    asset_type: 'stock',
    name: text(body.name, 'Name', 200),
    ticker,
    currency: quote.currency,
  })
})

export const PATCH = forSignedIn(async (request, userId) => {
  const body = await readBody(request)
  found(await updateShares(userId, rowId(body.id), readShares(body)))
})
