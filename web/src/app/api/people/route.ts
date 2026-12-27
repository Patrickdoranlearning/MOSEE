import { NextRequest, NextResponse } from 'next/server'
import { auth } from '@/auth'
import { getAccess, setApproved } from '@/lib/access'

const refuse = (error: string, status: number) => NextResponse.json({ error }, { status })
const isId = (value: unknown): value is string =>
  typeof value === 'string' && /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(value)

/** An owner approves an account for the AI, or takes that away: { id, approved }. */
export async function PUT(request: NextRequest) {
  const session = await auth()
  if (!session?.user?.id) return refuse('Please sign in.', 401)
  try {
    if (await getAccess(session.user.id) !== 'owner') return refuse('Only the owner can do this.', 403)
    const body = await request.json().catch(() => null) as { id?: unknown; approved?: unknown } | null
    if (!isId(body?.id) || typeof body.approved !== 'boolean') return refuse('That is not an account.', 400)
    if (!await setApproved(body.id, body.approved)) return refuse('That account cannot be changed.', 404)
    return new NextResponse(null, { status: 204 })
  } catch (error) {
    console.error('PUT /api/people failed:', error)
    return refuse('That did not work. Please try again.', 500)
  }
}
