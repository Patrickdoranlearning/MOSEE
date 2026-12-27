import { NextRequest, NextResponse } from 'next/server'
import { auth } from '@/auth'
import { aiRefusal } from '@/lib/access'
import { getFafChatListings } from '@/lib/db'
import { fafReady } from '@/lib/faf'
import { askInChat, MAX_QUESTION, readChat, readNewestChat, stopAnswer, type Said } from '@/lib/faf-chat'
import { parseTicker } from '@/lib/ticker'

export const maxDuration = 60

const refuse = (error: string, status: number) => NextResponse.json({ error }, { status })
const answer = (body: unknown) => NextResponse.json(body, { headers: { 'Cache-Control': 'private, no-store' } })
const NOT_NOW = 'FAF is not available right now. Please try again later.'
const isId = (value: unknown): value is string =>
  typeof value === 'string' && /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(value)

const REFUSALS: Record<Exclude<Said, 'sent'>, [string, number]> = {
  busy: ['FAF is just starting this chat. Give it a moment.', 409],
  limit: ['No new chats left this month.', 429],
  ended: ['This chat is over. Start a new one.', 410],
  unsure: ['MOSEE lost contact with FAF. Check whether your question is there before you ask again.', 502],
}

/**
 * The signed-in person's own chats: ?list=1 for all of them, ?id= for one, ?ticker= for the
 * newest about a company, and nothing for the newest that is not about one.
 */
export async function GET(request: NextRequest) {
  const session = await auth()
  if (!session?.user?.id) return refuse('Please sign in.', 401)
  if (!fafReady()) return refuse(NOT_NOW, 503)
  const query = request.nextUrl.searchParams
  const id = query.get('id')
  const named = query.get('ticker')
  const ticker = named === null ? null : parseTicker(named)
  if (named !== null && !ticker) return refuse('That is not a ticker.', 400)
  if (id !== null && !isId(id)) return refuse('That is not a chat.', 400)

  try {
    if (query.has('list')) return answer({ chats: await getFafChatListings(session.user.id) })
    const chat = id ? await readChat(id, session.user.id) : await readNewestChat(ticker, session.user.id)
    return chat ? answer(chat) : refuse('That chat is not there.', 404)
  } catch (error) {
    console.error('GET /api/faf-chat failed:', error)
    return refuse(NOT_NOW, 502)
  }
}

/**
 * Asks FAF a question: { id, question, questionId, ticker? }, where a new id starts a new chat. Or stops
 * its answer: { id, stop: true }. A question spends money, so it needs an
 * approved person. Stopping saves money, so anybody may stop their own.
 */
export async function POST(request: NextRequest) {
  const session = await auth()
  if (!session?.user?.id) return refuse('Please sign in.', 401)
  if (!fafReady()) return refuse(NOT_NOW, 503)

  const body = await request.json().catch(() => null) as { id?: unknown; question?: unknown; questionId?: unknown; ticker?: unknown; stop?: unknown } | null
  if (!isId(body?.id)) return refuse('That is not a chat.', 400)
  const ticker = typeof body.ticker === 'string' ? parseTicker(body.ticker) : null
  if (body.ticker != null && !ticker) return refuse('That is not a ticker.', 400)
  const question = typeof body.question === 'string' ? body.question.trim() : ''

  try {
    if (body.stop === true) {
      return await stopAnswer(body.id, session.user.id) ? answer({ status: 'stopping' }) : refuse('That chat is not there.', 404)
    }
    const refusal = await aiRefusal(session.user.id)
    if (refusal) return refusal
    if (!question) return refuse('Type a question first.', 400)
    if (!isId(body.questionId)) return refuse('That is not a question.', 400)
    if (question.length > MAX_QUESTION) return refuse(`Keep it under ${MAX_QUESTION} characters.`, 400)
    const said = await askInChat(body.id, session.user.id, ticker, question, body.questionId)
    if (said !== 'sent') return refuse(...REFUSALS[said])
    return NextResponse.json({ status: 'sent' }, { status: 202 })
  } catch (error) {
    console.error('POST /api/faf-chat failed:', error)
    return refuse(NOT_NOW, 502)
  }
}
