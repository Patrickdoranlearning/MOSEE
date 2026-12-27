import { NextRequest, NextResponse } from 'next/server'
import { auth } from '@/auth'
import { getFafRuns, getStockAnalysis } from '@/lib/db'
import { fafReady } from '@/lib/faf'
import { askInChat, MAX_QUESTION, readChat, type Said } from '@/lib/faf-chat'
import { parseTicker } from '@/lib/ticker'

export const maxDuration = 60

interface RouteContext {
  params: Promise<{ ticker: string }>
}

const refuse = (error: string, status: number) => NextResponse.json({ error }, { status })
const NOT_NOW = 'FAF is not available right now. Please try again later.'

const REFUSALS: Record<Exclude<Said, 'sent'>, [string, number]> = {
  busy: ['FAF is just starting this chat. Give it a moment.', 409],
  limit: ['No new chats left this month.', 429],
  ended: ['This chat is over. Start a new one.', 410],
  unsure: ['MOSEE lost contact with FAF. Check whether your question is there before you ask again.', 502],
}

/** The signed-in person's own chat about the newest report. */
export async function GET(_request: NextRequest, context: RouteContext) {
  const session = await auth()
  if (!session?.user?.id) return refuse('Please sign in.', 401)
  const ticker = parseTicker((await context.params).ticker)
  if (!ticker) return refuse('That is not a ticker.', 400)
  if (!fafReady()) return refuse(NOT_NOW, 503)

  try {
    const { finished } = await getFafRuns(ticker)
    if (!finished) return refuse('There is no report to talk about yet.', 404)
    return NextResponse.json(await readChat(finished, session.user.id), { headers: { 'Cache-Control': 'private, no-store' } })
  } catch (error) {
    console.error(`GET /api/faf/${ticker}/chat failed:`, error)
    return refuse(NOT_NOW, 502)
  }
}

/** Asks FAF a question: { question, report, replace? }, where `replace` is the chat to leave for a new one. This spends money, so it needs a signed-in person. */
export async function POST(request: NextRequest, context: RouteContext) {
  const session = await auth()
  if (!session?.user?.id) return refuse('Please sign in.', 401)
  const ticker = parseTicker((await context.params).ticker)
  if (!ticker) return refuse('That is not a ticker.', 400)
  if (!fafReady()) return refuse(NOT_NOW, 503)

  const body = await request.json().catch(() => null) as { question?: unknown; report?: unknown; replace?: unknown } | null
  const question = typeof body?.question === 'string' ? body.question.trim() : ''
  const replace = typeof body?.replace === 'string' ? body.replace : null
  if (!question) return refuse('Type a question first.', 400)
  if (question.length > MAX_QUESTION) return refuse(`Keep it under ${MAX_QUESTION} characters.`, 400)

  try {
    const [{ finished }, stock] = await Promise.all([getFafRuns(ticker), getStockAnalysis(ticker)])
    if (!finished?.report || !stock) return refuse('There is no report to talk about yet.', 404)
    // The page may still show an older report than the one the answer would be about.
    if (finished.requested_at.toISOString() !== body?.report) {
      return refuse('There is a newer report. Reload the page to talk about that one.', 409)
    }
    const said = await askInChat({ ...finished, report: finished.report }, stock, session.user.id, question, replace)
    if (said !== 'sent') return refuse(...REFUSALS[said])
    return NextResponse.json({ status: 'sent' }, { status: 202 })
  } catch (error) {
    console.error(`POST /api/faf/${ticker}/chat failed:`, error)
    return refuse(NOT_NOW, 502)
  }
}
