import { NextRequest, NextResponse } from 'next/server'
import { auth } from '@/auth'
import { addUserPick, getUserPicks, removeUserPick } from '@/lib/db'
import { parseTicker } from '@/lib/ticker'

const signedInUser = async () => (await auth())?.user?.id

function failed(action: string, error: unknown) {
  console.error(`${action} /api/my-picks failed:`, error)
  return NextResponse.json({ error: 'My picks is not available right now.' }, { status: 500 })
}

/** The signed-in person's tickers, newest first. */
export async function GET() {
  try {
    const userId = await signedInUser()
    if (!userId) return NextResponse.json({ error: 'Please sign in.' }, { status: 401 })
    return NextResponse.json(await getUserPicks(userId), { headers: { 'Cache-Control': 'private, no-store' } })
  } catch (error) {
    return failed('GET', error)
  }
}

async function change(request: NextRequest, save: (userId: string, ticker: string) => Promise<void>) {
  try {
    const userId = await signedInUser()
    if (!userId) return NextResponse.json({ error: 'Please sign in.' }, { status: 401 })
    const ticker = parseTicker(request.nextUrl.searchParams.get('ticker') ?? '')
    if (!ticker) return NextResponse.json({ error: 'That is not a ticker.' }, { status: 400 })
    await save(userId, ticker)
    return new NextResponse(null, { status: 204 })
  } catch (error) {
    return failed(request.method, error)
  }
}

export async function PUT(request: NextRequest) {
  return change(request, addUserPick)
}

export async function DELETE(request: NextRequest) {
  return change(request, removeUserPick)
}
