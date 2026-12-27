import { amount, BadInput, forSignedIn, found, readBody, rowId, text } from '@/lib/wealth-api'
import { addRegular, changeRegular, stopRegular } from '@/lib/wealth-tree-db'
import type { RecurrenceFrequency, RegularKind } from '@/types/wealth-tree'

function readKind(value: unknown): RegularKind {
  if (value !== 'income' && value !== 'spending') throw new BadInput('Choose income or spending.')
  return value
}

function readFrequency(value: unknown): RecurrenceFrequency {
  if (value !== 'weekly' && value !== 'biweekly' && value !== 'monthly') throw new BadInput('Choose how often.')
  return value
}

export const POST = forSignedIn(async (request, userId) => {
  const body = await readBody(request)
  await addRegular(userId, readKind(body.kind), {
    label: text(body.label, 'Type'),
    amount: amount(body.amount, 'Amount'),
    frequency: readFrequency(body.frequency),
  })
})

export const PATCH = forSignedIn(async (request, userId) => {
  const body = await readBody(request)
  found(await changeRegular(userId, readKind(body.kind), rowId(body.id), amount(body.amount, 'Amount')))
})

export const DELETE = forSignedIn(async (request, userId) => {
  const { searchParams } = request.nextUrl
  found(await stopRegular(userId, readKind(searchParams.get('kind')), rowId(searchParams.get('id'))))
})
