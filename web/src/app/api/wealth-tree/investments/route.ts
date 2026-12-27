import { amount, forSignedIn, found, readBody, rowId, text } from '@/lib/wealth-api'
import { createInvestment, deleteInvestment, getInvestments } from '@/lib/wealth-tree-db'

export const GET = forSignedIn(async (_request, userId) => (await getInvestments(userId)).investments)

const optionalAmount = (value: unknown, what: string) => (value == null ? null : amount(value, what))
const optionalText = (value: unknown) => (typeof value === 'string' && value ? value : null)

/** Property, pensions and the like, with a typed value. Shares go to /api/wealth-tree/shares. */
export const POST = forSignedIn(async (request, userId) => {
  const body = await readBody(request)
  return createInvestment(userId, {
    asset_type: text(body.asset_type, 'Type'),
    name: text(body.name, 'Name', 200),
    current_value: amount(body.current_value, 'Current value'),
    purchase_price: optionalAmount(body.purchase_price, 'Purchase price'),
    quantity: optionalAmount(body.quantity, 'Quantity'),
    purchase_date: optionalText(body.purchase_date),
    account: optionalText(body.account) ?? undefined,
    notes: optionalText(body.notes),
  })
})

export const DELETE = forSignedIn(async (request, userId) => {
  found(await deleteInvestment(userId, rowId(request.nextUrl.searchParams.get('id'))))
})
