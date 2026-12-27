import { cookies } from 'next/headers'
import { NextRequest, NextResponse } from 'next/server'
import { INVITE_COOKIE, inviteProblem } from '@/lib/invite'

/** Checks the invite code, then keeps it for the trip to Google. src/auth.ts checks it again on return. */
export async function POST(request: NextRequest) {
  const body = await request.json().catch(() => null)
  const problem = inviteProblem(body?.inviteCode)
  if (problem) return NextResponse.json({ error: problem }, { status: 403 })

  const store = await cookies()
  store.set(INVITE_COOKIE, body.inviteCode.trim(), {
    httpOnly: true,
    secure: process.env.NODE_ENV === 'production',
    sameSite: 'lax', // "strict" would hold the cookie back on the return from Google
    path: '/api/auth',
    maxAge: 10 * 60,
  })
  return new NextResponse(null, { status: 204 })
}
