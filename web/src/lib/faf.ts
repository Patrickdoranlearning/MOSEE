/**
 * Runs FAF. Claude hosts the work, so nothing here waits for it: `startFaf` sets it going,
 * and `advanceFaf` is called each time the page asks how it is getting on.
 */
import Anthropic from '@anthropic-ai/sdk'
import { claimFafRun, dropFafRun, failFafRun, finishFafRun, setFafSession, type FafRun } from './db'
import { fafRequest, SUBMIT_TOOL, type FafSubject } from './faf-agent'
import { OLD_RULES, type StockAnalysis } from '@/types/mosee'
import { factsForFaf } from './quick-answers'
import { checkQuotes, readReport, type FafReport, type SeenPage } from './faf-report'

type SessionEvent = Anthropic.Beta.Sessions.BetaManagedAgentsSessionEvent
type Submission = Anthropic.Beta.Sessions.BetaManagedAgentsAgentCustomToolUseEvent

const MAX_MINUTES = 30
const MAX_SUBMISSIONS = 3
export const LOST_CONTACT = 'MOSEE lost contact with FAF as it started, so this report is lost. Asking again uses another one.'

/** A limit that is set but makes no sense counts as 0, which stops FAF: never as the default. */
export function wholeNumber(value: string | undefined, fallback: number): number {
  if (!value) return fallback
  const number = Number(value)
  return Number.isInteger(number) && number >= 0 ? number : 0
}
/** The most one report may cost, in US cents. Claude stops the work when it is reached. */
const capCents = () => wholeNumber(process.env.FAF_MAX_CENTS, 300)
export const monthlyLimit = () => wholeNumber(process.env.FAF_MONTHLY_REPORTS, 10)

/** Null when FAF is not set up, or switched off with a limit of 0. */
export function settings() {
  const { ANTHROPIC_API_KEY, FAF_AGENT_ID, FAF_ENVIRONMENT_ID } = process.env
  return ANTHROPIC_API_KEY && FAF_AGENT_ID && FAF_ENVIRONMENT_ID && capCents() > 0
    ? { agent: FAF_AGENT_ID, environment_id: FAF_ENVIRONMENT_ID }
    : null
}
export const fafReady = () => settings() !== null

const number = (value: unknown) => (typeof value === 'number' && Number.isFinite(value) ? value : null)

/** What FAF is told about a stock. */
export function fafSubject(stock: StockAnalysis): FafSubject {
  const metrics = (stock.all_metrics ?? {}) as Record<string, unknown>
  const years = (metrics.earnings_audit as { fiscal_years?: unknown } | undefined)?.fiscal_years
  return {
    ticker: stock.ticker,
    companyName: stock.company_name === stock.ticker ? null : stock.company_name ?? null,
    industry: stock.industry ?? null,
    country: stock.country ?? null,
    accountsYear: Array.isArray(years) ? number(years.at(-1)) : null,
    priceToEarnings: number(metrics.pe_ratio),
    netCashPerShareUsd: number(metrics.net_cash_per_share),
    prepaidTakenOut: (metrics.survival_checks as { customers_money?: { basis?: unknown } } | undefined)?.customers_money?.basis === 'reported',
    priceUsd: number(stock.current_price),
    facts: stock.verdict === OLD_RULES ? [] : factsForFaf(stock),
  }
}

export async function startFaf(subject: FafSubject, userId: string): Promise<'started' | 'busy' | 'limit' | 'unsure'> {
  const agent = settings()
  if (!agent) throw new Error('FAF is not set up')
  const cap = capCents()
  // Saved before any money is spent, so two taps cannot start two reports.
  const claim = await claimFafRun(subject.ticker, userId, cap, monthlyLimit())
  if (typeof claim === 'string') return claim

  let session: { id: string }
  try {
    session = await new Anthropic().beta.sessions.create({
      ...agent,
      title: `FAF: ${subject.ticker}`,
      budget: { type: 'limit', max_list_cost: { amount: String(cap), currency: 'USD' } },
      initial_events: [{
        type: 'user.message',
        content: [{ type: 'text', text: fafRequest(subject, new Date().toISOString().slice(0, 10)) }],
      }],
      // Never repeated by itself: if only the answer was lost, a second try would pay twice.
    }, { maxRetries: 0 })
  } catch (error) {
    const refused = error instanceof Anthropic.APIError && error.status !== undefined && error.status < 500
    if (refused) {
      await dropFafRun(claim.id)
      throw error
    }
    // Without a clear refusal the work may have started, so it counts towards the month.
    console.error(`[faf/${subject.ticker}] no answer when starting:`, error)
    await failFafRun(claim.id, LOST_CONTACT, null)
    return 'unsure'
  }
  await setFafSession(claim.id, session.id)
  return 'started'
}

/** The text of every page and search result FAF was shown. */
export function seenPages(events: SessionEvent[]): SeenPage[] {
  const opened = new Map<string, string>()
  const pages: SeenPage[] = []
  for (const event of events) {
    if (event.type === 'agent.tool_use' && typeof event.input.url === 'string') opened.set(event.id, event.input.url)
    if (event.type !== 'agent.tool_result' || event.is_error) continue
    const url = opened.get(event.tool_use_id)
    for (const block of event.content ?? []) {
      if (block.type === 'search_result') {
        pages.push({ url: block.source, text: block.content.map(part => part.text).join('\n') })
      } else if (url && block.type === 'text') {
        pages.push({ url, text: block.text })
      } else if (url && block.type === 'document') {
        pages.push({ url, text: block.source.type === 'text' ? block.source.data : null })
      }
    }
  }
  return pages
}

export interface FafProgress { pagesOpened: number; searches: number }

/** Moves a running report on, and saves it when it is finished. */
export async function advanceFaf(run: FafRun): Promise<FafProgress> {
  const progress = { pagesOpened: 0, searches: 0 }
  const minutes = (Date.now() - run.requested_at.getTime()) / 60_000
  if (!run.session_id) {
    // The server stopped between saving the row and starting the work.
    if (minutes > 2) await failFafRun(run.id, LOST_CONTACT, null)
    return progress
  }

  const sessions = new Anthropic().beta.sessions
  const sessionId = run.session_id
  const list = async (types: Anthropic.Beta.Sessions.BetaManagedAgentsSessionEventType[]) => {
    const events: SessionEvent[] = []
    for await (const event of sessions.events.list(sessionId, { types, order: 'asc' })) events.push(event)
    return events
  }
  // Status first: anything handed in before a stop is then sure to be in the list.
  const session = await sessions.retrieve(sessionId)
  const events = await list(['agent.tool_use', 'agent.custom_tool_use', 'user.custom_tool_result', 'session.status_idle'])
  for (const event of events) {
    if (event.type !== 'agent.tool_use') continue
    if (event.name === 'web_fetch') progress.pagesOpened++
    if (event.name === 'web_search') progress.searches++
  }

  const cents = Number(session.usage.list_cost?.amount)
  const cost = Number.isFinite(cents) ? cents : null
  const lastIdle = events.findLast(event => event.type === 'session.status_idle')
  const waitingForUs = lastIdle?.type === 'session.status_idle' && lastIdle.stop_reason.type === 'requires_action'
  const stopped = session.status === 'terminated' || (session.status === 'idle' && lastIdle !== undefined && !waitingForUs)
  const tooLong = minutes > MAX_MINUTES

  const submissions = events.filter((event): event is Submission =>
    event.type === 'agent.custom_tool_use' && event.name === SUBMIT_TOOL && event.evaluated_permission !== 'deny')
  const answered = new Set(events.flatMap(event => event.type === 'user.custom_tool_result' ? [event.custom_tool_use_id] : []))
  const latest = submissions.at(-1)
  const pending = latest !== undefined && !answered.has(latest.id)
  if (!pending && !stopped && !tooLong) return progress

  const stopWork = async () => {
    if (stopped) return
    // The report is safe by now, and the spending limit still holds if this fails.
    await sessions.events.send(sessionId, { events: [{ type: 'user.interrupt' }] })
      .catch(error => console.error(`[faf/${run.ticker}] could not stop the session:`, error))
  }

  if (latest) {
    let read = readReport(latest.input)
    const check = async (report: FafReport) =>
      checkQuotes(report, seenPages(await list(['agent.tool_use', 'agent.tool_result'])))
    let checked = 'report' in read ? await check(read.report) : null
    const wrong = 'problems' in read ? read.problems : checked!.failures
    // One chance to correct quotes, whether or not an earlier report was too muddled to read.
    const quotesSentBack = submissions.slice(0, -1).some(({ input }) => 'report' in readReport(input))
    const mayRetry = pending && !stopped && !tooLong && submissions.length < MAX_SUBMISSIONS && !(checked && quotesSentBack)
    if (wrong.length > 0 && mayRetry) {
      await sessions.events.send(sessionId, {
        events: [{
          type: 'user.custom_tool_result',
          custom_tool_use_id: latest.id,
          is_error: true,
          content: [{ type: 'text', text: `Not accepted yet. Correct or remove these, then hand in the whole report again:\n${wrong.join('\n')}` }],
        }],
      })
      return progress
    }
    if (!checked) {
      // The corrections were unreadable, but an earlier hand-in may still hold good claims.
      read = submissions.map(({ input }) => readReport(input)).findLast(earlier => 'report' in earlier) ?? read
      if ('report' in read) checked = await check(read.report)
    }
    if (checked) {
      await finishFafRun(run.id, checked.report, cost)
      await stopWork()
      return progress
    }
  }

  const reason = lastIdle?.type === 'session.status_idle' ? lastIdle.stop_reason.type : null
  await failFafRun(run.id, reason === 'budget_reached'
    ? 'FAF reached its spending limit before it finished.'
    : tooLong ? 'FAF took too long and was stopped.' : 'FAF stopped without handing in a report.', cost)
  await stopWork()
  return progress
}
