/**
 * Talking to FAF about a report. Each person has their own chat about each report, and
 * Claude keeps its words: nothing here waits for an answer, the page asks until it is there.
 */
import Anthropic from '@anthropic-ai/sdk'
import { plain } from '@/lib/report/facts'
import type { StockAnalysis, VerdictRationale } from '@/types/mosee'
import { claimFafChat, closeFafChat, countFafChatsThisMonth, dropFafChat, getFafChat, setFafChatSession, type FafRun } from './db'
import { fafSubject, seenPages, settings, wholeNumber, type FafProgress } from './faf'
import { chatBrief, fafForChat, type FafRating } from './faf-agent'
import type { FafReport } from './faf-report'
import { unseenLinks } from './faf-reply'

type SessionEvent = Anthropic.Beta.Sessions.BetaManagedAgentsSessionEvent

/** The most one chat may cost, in US cents. Claude stops answering when it is reached. */
const capCents = () => wholeNumber(process.env.FAF_CHAT_CENTS, 100)
const monthlyLimit = () => wholeNumber(process.env.FAF_MONTHLY_CHATS, 20)
export const MAX_QUESTION = 1_000

export interface FafMessage {
  id: string
  from: 'reader' | 'faf'
  text: string
  /** Links in the text to pages FAF never opened or found. */
  unseen?: string[]
}

export interface FafConversation {
  /** Which chat this is. Null before the first question. */
  id: string | null
  messages: FafMessage[]
  working: FafProgress | null
  /** Why FAF did not answer the last question. The chat can go on. */
  problem: string | null
  /** Why this chat is over. A new one can be started. */
  ended: string | null
  /** New chats left this month, for everyone together. */
  left: number
}

const NOT_THERE = 'This chat is no longer there.'
const cannotSay = 'FAF could not answer that. Try asking it another way.'
const TOO_LONG = 'FAF has been on this for a long time. You can ask again.'
const MAX_MINUTES = 10
const isGone = (error: unknown) => error instanceof Anthropic.APIError && error.status === 404
const wasRefused = (error: unknown) =>
  error instanceof Anthropic.APIError && error.status !== undefined && error.status < 500

const words = (event: { content: { type: string }[] }) =>
  event.content.flatMap(block => (block.type === 'text' ? [(block as { type: string; text: string }).text] : []))

/** What has been said, from the session's own record. */
export function readEvents(events: SessionEvent[], status: string, report: FafReport): Omit<FafConversation, 'id' | 'left'> {
  const messages: FafMessage[] = []
  const seen = [
    ...[...report.reasons_against, ...report.reasons_for, ...report.mosee_may_miss].map(claim => claim.url),
    ...seenPages(events).map(page => page.url),
  ]
  let progress: FafProgress = { pagesOpened: 0, searches: 0 }
  let waiting = false
  let askedAt = NaN
  let answered = true
  let stop: string | null = null
  for (const event of events) {
    if (event.type === 'user.message') {
      // The first one also carries the report, ahead of the question.
      messages.push({ id: event.id, from: 'reader', text: words(event).at(-1) ?? '' })
      progress = { pagesOpened: 0, searches: 0 }
      waiting = true
      askedAt = Date.parse(event.processed_at ?? '')
      answered = false
    } else if (event.type === 'agent.message') {
      const text = words(event).join('\n').trim()
      if (!text) continue
      messages.push({ id: event.id, from: 'faf', text, unseen: unseenLinks(text, seen) })
      answered = true
    } else if (event.type === 'agent.tool_use') {
      if (event.name === 'web_fetch') progress.pagesOpened++
      if (event.name === 'web_search') progress.searches++
    } else if (event.type === 'session.status_idle') {
      waiting = false
      stop = event.stop_reason.type
    }
  }
  const ended = status === 'terminated' ? 'This chat has stopped.'
    : !waiting && stop === 'budget_reached' ? 'This chat has reached its spending limit.' : null
  const tooLong = Date.now() - askedAt > MAX_MINUTES * 60_000
  const busy = ended === null && (waiting || status !== 'idle')
  const working = busy && !tooLong
  return {
    messages,
    working: working ? progress : null,
    // "I will check" and then a breakdown is no answer either.
    problem: busy && tooLong ? TOO_LONG : !working && !ended && (!answered || stop !== 'end_turn') ? cannotSay : null,
    ended,
  }
}

const EVENTS: Anthropic.Beta.Sessions.BetaManagedAgentsSessionEventType[] =
  ['user.message', 'agent.message', 'agent.tool_use', 'agent.tool_result', 'session.status_idle']

export async function readChat(run: FafRun, userId: string): Promise<FafConversation> {
  const [chat, used] = await Promise.all([getFafChat(run.id, userId), countFafChatsThisMonth()])
  const left = Math.max(0, monthlyLimit() - used)
  // Until its session is there, a chat is only a place kept by another page: nothing to replace.
  const id = chat?.session_id ? chat.id : null
  if (!chat?.session_id || !run.report) return { id, messages: [], working: null, problem: null, ended: null, left }

  const sessions = new Anthropic().beta.sessions
  try {
    // Status first: an answer given before the stop is then sure to be in the list.
    const { status } = await sessions.retrieve(chat.session_id)
    const events: SessionEvent[] = []
    for await (const event of sessions.events.list(chat.session_id, { types: EVENTS, order: 'asc' })) events.push(event)
    return { id, ...readEvents(events, status, run.report), left }
  } catch (error) {
    if (!isGone(error)) throw error
    return { id, messages: [], working: null, problem: null, ended: NOT_THERE, left }
  }
}

function ratingOf(stock: StockAnalysis): FafRating {
  const rationale = stock.all_metrics?.verdict_rationale as VerdictRationale | undefined
  return {
    verdict: stock.verdict ?? null,
    summary: rationale?.summary ? plain(rationale.summary) : null,
    buyBelowUsd: stock.buy_below_price ?? null,
    middleValueUsd: stock.valuation_base ?? null,
    held: (rationale?.gates ?? []).filter(gate => !gate.passed).map(gate => `${gate.gate}: ${plain(gate.detail)}`),
  }
}

export type Said = 'sent' | 'busy' | 'limit' | 'ended' | 'unsure'

/** Passes a question on, in this person's open chat about the report or in a new one. */
export async function askInChat(
  run: FafRun & { report: FafReport }, stock: StockAnalysis, userId: string, question: string, replace: string | null,
): Promise<Said> {
  const faf = settings()
  const cap = capCents()
  // Either limit at 0 switches chats off, open ones too.
  if (!faf || cap === 0 || monthlyLimit() === 0) return 'limit'
  const chat = await claimFafChat(run.id, userId, cap, monthlyLimit(), replace)
  if (typeof chat === 'string') return chat

  const sessions = new Anthropic().beta.sessions
  const text = (words: string) => ({ type: 'text' as const, text: words })
  if (chat.session_id) {
    try {
      // Not repeated by itself: a second try could ask, and pay for, the same question twice.
      await sessions.events.send(chat.session_id, { events: [{ type: 'user.message', content: [text(question)] }] }, { maxRetries: 0 })
      return 'sent'
    } catch (error) {
      // Refused: out of money, stopped or deleted.
      if (error instanceof Anthropic.APIError && (error.status === 400 || error.status === 404)) return 'ended'
      console.error(`[faf/${run.ticker}] chat message not sent:`, error)
      return 'unsure'
    }
  }

  const today = new Date().toISOString().slice(0, 10)
  const brief = chatBrief(fafSubject(stock), ratingOf(stock), run.report, run.requested_at.toISOString().slice(0, 10), today)
  let session: { id: string }
  try {
    session = await sessions.create({
      agent: fafForChat(faf.agent),
      environment_id: faf.environment_id,
      title: `FAF chat: ${run.ticker}`,
      budget: { type: 'limit', max_list_cost: { amount: String(cap), currency: 'USD' } },
      initial_events: [{ type: 'user.message', content: [text(brief), text(question)] }],
    }, { maxRetries: 0 })
  } catch (error) {
    if (wasRefused(error)) {
      await dropFafChat(chat.id)
      throw error
    }
    console.error(`[faf/${run.ticker}] no answer when starting a chat:`, error)
    await closeFafChat(chat.id)
    return 'unsure'
  }
  await setFafChatSession(chat.id, session.id)
  return 'sent'
}
