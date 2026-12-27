import { NextResponse } from 'next/server'
import { auth } from '@/auth'
import { getAccess, mayUseAi } from '@/lib/access'

/** What to show the signed-in person. Each route that spends money checks for itself. */
export async function GET() {
  const session = await auth()
  if (!session?.user?.id) return NextResponse.json({ error: 'Please sign in.' }, { status: 401 })
  try {
    const access = await getAccess(session.user.id)
    return NextResponse.json(
      { ai: mayUseAi(access), owner: access === 'owner' },
      { headers: { 'Cache-Control': 'private, no-store' } },
    )
  } catch (error) {
    console.error('GET /api/access failed:', error)
    return NextResponse.json({ error: 'Your access could not be checked.' }, { status: 503 })
  }
}
