import { amount, forSignedIn, found, readBody, text } from '@/lib/wealth-api'
import { deleteSavingsAccount, setSavingsBalance } from '@/lib/wealth-tree-db'

/** Adds the account, or changes its balance if it is there. */
export const PUT = forSignedIn(async (request, userId) => {
  const body = await readBody(request)
  await setSavingsBalance(userId, text(body.name, 'Account name'), amount(body.balance, 'Balance'))
})

export const DELETE = forSignedIn(async (request, userId) => {
  found(await deleteSavingsAccount(userId, request.nextUrl.searchParams.get('name') ?? ''))
})
