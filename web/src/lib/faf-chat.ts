/**
 * Talking to FAF. Every chat is its own Claude session, and Claude keeps its words: nothing
 * here waits for an answer, the page asks until it is there.
 */
import Anthropic from '@anthropic-ai/sdk'
import { plain } from '@/lib/report/facts'
import type { StockAnalysis, VerdictRationale } from '@/types/mosee'
import {
  claimFafChat, claimFafQuestion, countFafChatsThisMonth, dropFafChat, getFafChat, getFafRuns, getNewestFafChat, getStockAnalysis, getStockNames,
  setFafChatSession, type FafChat,
} from './db'
import { fafSubject, seenPages, settings, wholeNumber } from './faf'
import { chatBrief, companyBrief, fafForChat, LOOKUP_TOOL, type FafCompany, type FafRating } from './faf-agent'
import type { FafReport } from './faf-report'
import { unseenLinks } from './faf-reply'
import { searchStocks } from './search'
import { parseTicker } from './ticker'

type SessionEvent = Anthropic.Beta.Sessions.BetaManagedAgentsSessionEvent
type Lookup = Anthropic.Beta.Sessions.BetaManagedAgentsAgentCustomToolUseEvent

/** The most one chat may cost, in US cents. Claude stops answering when it is reached. */
const capCents = () => wholeNumber(process.env.FAF_CHAT_CENTS, 100)
const monthlyLimit = () => wholeNumber(process.env.FAF_MONTHLY_CHATS, 20)
export const MAX_QUESTION = 1_000
const MAX_TITLE = 80

/** What FAF did to answer a question. */
export interface FafSteps { lookups: number; searches: number; pagesOpened: number }

export interface FafMessage {
  id: string
  from: 'reader' | 'faf'
  text: string
  /** Links in the text to pages FAF never opened or found. */
  unseen?: string[]
  steps?: FafSteps
}

export interface FafConversation {
  /** Which chat this is. Null before the first question. */
  id: string | null
  /** The company it is about, or null for a chat about nothing in particular. */
  about: { ticker: string; name: string | null; reportedOn: string | null } | null
  messages: FafMessage[]
  working: FafSteps | null
  /** The reader stopped the last answer. */
  stopped: boolean
  /** Why FAF did not answer the last question. The chat can go on. */
  problem: string | null
  /** Why this chat is over. A new one can be started. */
  ended: string | null
  /** New chats left this month, for everyone together. */
  left: number
}

const NOT_THERE = 'This chat is no longer there.'
const CANNOT_SAY = 'FAF could not answer that. Try asking it another way.'
const TOO_LONG = 'FAF has been on this for a long time. You can ask again.'
const MAX_MINUTES = 10
const isGone = (error: unknown) => error instanceof Anthropic.APIError && error.status === 404
const wasRefused = (error: unknown) =>
  error instanceof Anthropic.APIError && error.status !== undefined && error.status < 500
const isOld = (time: number) => Date.now() - time > MAX_MINUTES * 60_000
const isoDay = (date: Date) => date.toISOString().slice(0, 10)

const words = (event: { content?: { type: string }[] }) =>
  (event.content ?? []).flatMap(block => (block.type === 'text' ? [(block as { type: string; text: string }).text] : []))

type Reading = Omit<FafConversation, 'id' | 'about' | 'left'>
const EMPTY: Reading = { messages: [], working: null, stopped: false, problem: null, ended: null }

/** What has been said, from the session's own record, and what FAF is waiting to be told. */
export function readEvents(events: SessionEvent[], status: string, report: FafReport | null): Reading & { lookups: Lookup[] } {
  const messages: FafMessage[] = []
  const seen = [
    ...(report ? [...report.reasons_against, ...report.reasons_for, ...report.mosee_may_miss].map(claim => claim.url) : []),
    ...seenPages(events).map(page => page.url),
    // Reports MOSEE handed over in this chat.
    ...events.flatMap(event => event.type === 'user.custom_tool_result' ? words(event).join('\n').match(/https?:\/\/[^\s"\\]+/g) ?? [] : []),
  ]
  let steps: FafSteps = { lookups: 0, searches: 0, pagesOpened: 0 }
  let lookups: Lookup[] = []
  let waiting = false
  let stopped = false
  let lastAt = NaN
  let answered = true
  let stop: string | null = null
  for (const event of events) {
    if ('processed_at' in event && event.processed_at) lastAt = Date.parse(event.processed_at)
    if (event.type === 'user.message') {
      // The first one also carries what the chat is about, ahead of the question.
      messages.push({ id: event.id, from: 'reader', text: words(event).at(-1) ?? '' })
      steps = { lookups: 0, searches: 0, pagesOpened: 0 }
      lookups = []
      waiting = true
      stopped = false
      answered = false
    } else if (event.type === 'agent.message') {
      const text = words(event).join('\n').trim()
      if (!text) continue
      messages.push({ id: event.id, from: 'faf', text, unseen: unseenLinks(text, seen), steps: { ...steps } })
      answered = true
    } else if (event.type === 'agent.tool_use') {
      if (event.name === 'web_fetch') steps.pagesOpened++
      if (event.name === 'web_search') steps.searches++
    } else if (event.type === 'agent.custom_tool_use') {
      if (event.evaluated_permission === 'deny') continue
      steps.lookups++
      lookups.push(event)
    } else if (event.type === 'user.custom_tool_result') {
      lookups = lookups.filter(lookup => lookup.id !== event.custom_tool_use_id)
    } else if (event.type === 'user.interrupt') {
      stopped = waiting
      lookups = []
    } else if (event.type === 'session.status_idle') {
      stop = event.stop_reason.type
      // Waiting for MOSEE's own figures is not the end of an answer.
      if (stop !== 'requires_action' || lookups.length === 0) waiting = false
    }
  }
  const ended = status === 'terminated' ? 'This chat has stopped.'
    : !waiting && stop === 'budget_reached' ? 'This chat has reached its spending limit.' : null
  if (ended) lookups = []
  const busy = ended === null && (waiting || status !== 'idle')
  // A chat left while FAF waited for MOSEE goes on as soon as it is opened again.
  const tooLong = lookups.length === 0 && isOld(lastAt)
  const working = busy && !tooLong
  return {
    messages,
    working: working ? steps : null,
    stopped: stopped && !working,
    // "I will check" and then a breakdown is no answer either.
    problem: busy && tooLong ? TOO_LONG
      : !working && !ended && !stopped && (!answered || stop !== 'end_turn') ? CANNOT_SAY : null,
    ended,
    lookups: working ? lookups : [],
  }
}

const EVENTS: Anthropic.Beta.Sessions.BetaManagedAgentsSessionEventType[] = [
  'user.message', 'user.interrupt', 'user.custom_tool_result',
  'agent.message', 'agent.tool_use', 'agent.tool_result', 'agent.custom_tool_use', 'session.status_idle',
]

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

interface Known extends FafCompany { reportId: string | null }

/** What MOSEE has on a company, which may be nothing. */
async function company(ticker: string): Promise<Known> {
  const [{ finished }, stock] = await Promise.all([getFafRuns(ticker), getStockAnalysis(ticker)])
  return {
    subject: stock ? fafSubject(stock) : {
      ticker, companyName: null, industry: null, country: null, accountsYear: null,
      priceToEarnings: null, netCashPerShareUsd: null, prepaidTakenOut: false, priceUsd: null,
    },
    rating: stock && ratingOf(stock),
    report: finished?.report ?? null,
    reportId: finished?.report ? finished.id : null,
    reportedOn: finished?.report ? isoDay(finished.requested_at) : null,
  }
}

/** The answer to FAF's question about a company. Only what any visitor to MOSEE can see, and FAF's own report. */
async function lookUp(wanted: unknown): Promise<string> {
  const name = typeof wanted === 'string' ? wanted.trim().slice(0, 100) : ''
  if (!name) return 'Give a ticker or a company name.'
  const today = isoDay(new Date())
  const exact = parseTicker(name)
  if (exact) {
    const known = await company(exact)
    if (known.rating) return companyBrief(known, today)
  }
  const [best, ...others] = searchStocks(await getStockNames(), name)
  if (!best) return `MOSEE has not analysed a company by the name "${name}".`
  const similar = others.slice(0, 5).map(stock => `${stock.company_name ?? 'no name'} (${stock.ticker})`).join(', ')
  return `${companyBrief(await company(best.ticker), today)}${similar ? `\n\nOther companies that match "${name}": ${similar}` : ''}`
}

/** Tells FAF what it asked MOSEE for. False when Claude would not take it: often because another page was first. */
async function answerLookups(sessionId: string, lookups: Lookup[]): Promise<boolean> {
  const events = await Promise.all(lookups.map(async lookup => {
    const text = lookup.name === LOOKUP_TOOL
      ? await lookUp(lookup.input.company).catch(error => {
        console.error('[faf chat] look-up failed:', error)
        return null
      })
      : null
    return {
      type: 'user.custom_tool_result' as const,
      custom_tool_use_id: lookup.id,
      is_error: text === null,
      content: [{ type: 'text' as const, text: text ?? "MOSEE's figures could not be read just now." }],
    }
  }))
  try {
    await new Anthropic().beta.sessions.events.send(sessionId, { events })
    return true
  } catch (error) {
    if (!wasRefused(error)) throw error
    return false
  }
}

/** One of this person's chats, or null when there is no such chat. */
export async function readChat(id: string, userId: string): Promise<FafConversation | null> {
  const chat = await getFafChat(id, userId)
  return chat && conversation(chat)
}

/** This person's newest chat about a company, or about nothing in particular. */
export async function readNewestChat(ticker: string | null, userId: string): Promise<FafConversation> {
  const known = ticker ? await company(ticker) : null
  const chat = await getNewestFafChat(userId, ticker, known?.reportId ?? null)
  if (chat) return conversation(chat, known)
  return { id: null, about: known && aboutOf(known), ...EMPTY, left: await chatsLeft() }
}

const chatsLeft = async () => Math.max(0, monthlyLimit() - await countFafChatsThisMonth())
const aboutOf = ({ subject, reportedOn }: FafCompany) => ({ ticker: subject.ticker, name: subject.companyName, reportedOn })

async function conversation(chat: FafChat, known?: FafCompany | null): Promise<FafConversation> {
  const [left, stock] = await Promise.all([chatsLeft(), chat.ticker && !known ? getStockAnalysis(chat.ticker) : null])
  const about = chat.ticker ? {
    ticker: chat.ticker,
    name: known?.subject.companyName ?? stock?.company_name ?? null,
    reportedOn: chat.reported_at && isoDay(chat.reported_at),
  } : null
  if (!chat.session_id) return { id: chat.id, about, ...EMPTY, left }

  const sessions = new Anthropic().beta.sessions
  try {
    // Status first: an answer given before the stop is then sure to be in the list.
    const { status } = await sessions.retrieve(chat.session_id)
    const events: SessionEvent[] = []
    for await (const event of sessions.events.list(chat.session_id, { types: EVENTS, order: 'asc' })) events.push(event)
    const { lookups, ...reading } = readEvents(events, status, chat.report)
    if (lookups.length > 0 && !await answerLookups(chat.session_id, lookups)
      && lookups.some(lookup => isOld(Date.parse(lookup.processed_at)))) {
      return { id: chat.id, about, ...reading, working: null, problem: TOO_LONG, left }
    }
    return { id: chat.id, about, ...reading, left }
  } catch (error) {
    if (!isGone(error)) throw error
    return { id: chat.id, about, ...EMPTY, ended: NOT_THERE, left }
  }
}

export type Said = 'sent' | 'busy' | 'limit' | 'ended' | 'unsure'

/**
 * Passes a question on, in the chat with this id. When there is none yet it is started,
 * about `ticker` or about nothing in particular. `questionId` tells a repeat from a new one.
 */
export async function askInChat(id: string, userId: string, ticker: string | null, question: string, questionId: string): Promise<Said> {
  const faf = settings()
  const cap = capCents()
  // Either limit at 0 switches chats off, open ones too.
  if (!faf || cap === 0 || monthlyLimit() === 0) return 'limit'
  const sessions = new Anthropic().beta.sessions
  const text = (said: string) => ({ type: 'text' as const, text: said })

  const chat = await getFafChat(id, userId)
  if (chat) {
    if (!chat.session_id) return 'busy'
    if (!await claimFafQuestion(id, questionId)) return 'sent'
    try {
      // Not repeated by itself: a second try could ask, and pay for, the same question twice.
      await sessions.events.send(chat.session_id, { events: [{ type: 'user.message', content: [text(question)] }] }, { maxRetries: 0 })
      return 'sent'
    } catch (error) {
      // Refused: out of money, stopped or deleted.
      if (error instanceof Anthropic.APIError && (error.status === 400 || error.status === 404)) return 'ended'
      console.error('[faf chat] message not sent:', error)
      return 'unsure'
    }
  }

  const about = ticker ? await company(ticker) : null
  const title = question.length > MAX_TITLE ? `${question.slice(0, MAX_TITLE - 1).trimEnd()}…` : question
  const claim = await claimFafChat({ id, userId, ticker, reportId: about?.reportId ?? null, title, questionId }, cap, monthlyLimit())
  if (claim !== 'new') return claim

  let session: { id: string }
  try {
    session = await sessions.create({
      agent: fafForChat(faf.agent),
      environment_id: faf.environment_id,
      title: `FAF chat${ticker ? `: ${ticker}` : ''}`,
      budget: { type: 'limit', max_list_cost: { amount: String(cap), currency: 'USD' } },
      initial_events: [{ type: 'user.message', content: [text(chatBrief(about, isoDay(new Date()))), text(question)] }],
    }, { maxRetries: 0 })
  } catch (error) {
    if (wasRefused(error)) {
      await dropFafChat(id)
      throw error
    }
    // It may have started, so its place stays and counts towards the month.
    console.error('[faf chat] no answer when starting:', error)
    return 'unsure'
  }
  await setFafChatSession(id, session.id)
  return 'sent'
}

/** Stops the answer FAF is working on. What was said so far stays. */
export async function stopAnswer(id: string, userId: string): Promise<boolean> {
  const chat = await getFafChat(id, userId)
  if (!chat?.session_id) return false
  await new Anthropic().beta.sessions.events.send(chat.session_id, { events: [{ type: 'user.interrupt' }] })
  return true
}
