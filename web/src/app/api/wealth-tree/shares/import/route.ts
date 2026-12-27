import { parseTicker } from '@/lib/ticker'
import { amount, BadInput, forSignedIn, readBody, text } from '@/lib/wealth-api'
import { importShares, type ImportedShares } from '@/lib/wealth-tree-db'

const MOST = 500

interface Sent {
  [field: string]: unknown
  had?: { quantity?: unknown; paid?: unknown; currency?: unknown } | null
}

function readStock(stock: Sent | null): ImportedShares {
  const ticker = parseTicker(text(stock?.ticker, 'Stock'))
  if (!ticker) throw new BadInput('One of the stocks has no valid ticker.')
  const quantity = amount(stock?.quantity, `${ticker}: number of shares`)
  if (quantity === 0) throw new BadInput(`${ticker}: the number of shares must be more than 0.`)
  const currency = text(stock?.currency, `${ticker}: currency`)
  if (!/^[A-Z]{3}$/.test(currency)) throw new BadInput(`${ticker}: unknown currency.`)
  return {
    ticker,
    name: text(stock?.name, `${ticker}: name`, 200),
    quantity,
    paid: stock?.paid == null ? null : amount(stock.paid, `${ticker}: price paid`) || null,
    currency,
    had: stock?.had == null ? null : {
      quantity: amount(stock.had.quantity, `${ticker}: number of shares before`),
      paid: stock.had.paid == null ? null : amount(stock.had.paid, `${ticker}: price paid before`),
      currency: text(stock.had.currency, `${ticker}: currency before`),
    },
  }
}

/** Saves the stocks of a broker's file, all or none. */
export const POST = forSignedIn(async (request, userId) => {
  const { stocks } = await readBody(request)
  if (!Array.isArray(stocks) || stocks.length === 0 || stocks.length > MOST) throw new BadInput(`Send 1 to ${MOST} stocks.`)
  const shares = stocks.map(readStock)
  const twice = shares.find(({ ticker }, at) => shares.findIndex(other => other.ticker === ticker) !== at)
  if (twice) throw new BadInput(`${twice.ticker} is in the list twice. Untick one of them.`)
  const changed = await importShares(userId, shares)
  if (changed) throw new BadInput(`Nothing was saved: ${changed} changed on My Money in the meantime. Check the list and save again.`)
})
