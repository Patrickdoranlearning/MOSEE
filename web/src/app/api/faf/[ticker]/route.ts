import { NextRequest, NextResponse } from 'next/server'
import { auth } from '@/auth'
import { countFafRunsThisMonth, getFafRuns, getStockAnalysis } from '@/lib/db'
import { advanceFaf, fafReady, LOST_CONTACT, monthlyLimit, startFaf, type FafProgress } from '@/lib/faf'
import { parseTicker } from '@/lib/ticker'

export const maxDuration = 60

interface RouteContext {
  params: Promise<{ ticker: string }>
}

const refuse = (error: string, status: number) => NextResponse.json({ error }, { status })
const NOT_NOW = 'FAF is not available right now. Please try again later.'

/** Where FAF has got to on this stock. Asking also moves a running report on. */
export async function GET(_request: NextRequest, context: RouteContext) {
  const session = await auth()
  if (!session?.user?.id) return refuse('Please sign in.', 401)
  const ticker = parseTicker((await context.params).ticker)
  if (!ticker) return refuse('That is not a ticker.', 400)

  try {
    let runs = await getFafRuns(ticker)
    let progress: FafProgress | null = null
    if (runs.latest?.status === 'running' && fafReady()) {
      try {
        progress = await advanceFaf(runs.latest)
        runs = await getFafRuns(ticker)
      } catch (error) {
        // The work goes on at Claude's side, so the next check can still succeed.
        console.error(`[faf/${ticker}] check failed:`, error)
      }
    }
    const { latest, finished } = runs
    return NextResponse.json({
      ready: fafReady(),
      running: latest?.status === 'running' ? { since: latest.requested_at, ...progress } : null,
      failure: latest?.status === 'failed' ? latest.error : null,
      report: finished?.report ?? null,
      // When it was asked for: a report nobody came back for can be collected days later.
      reportedAt: finished?.requested_at ?? null,
      left: Math.max(0, monthlyLimit() - await countFafRunsThisMonth()),
    }, { headers: { 'Cache-Control': 'private, no-store' } })
  } catch (error) {
    console.error(`GET /api/faf/${ticker} failed:`, error)
    return refuse(NOT_NOW, 500)
  }
}

/**
 * Starts a report. This spends money, so it needs a signed-in person. `?seen=` is the date of
 * the report on that person's screen: if a newer one exists, they get that instead of a new bill.
 */
export async function POST(request: NextRequest, context: RouteContext) {
  const session = await auth()
  if (!session?.user?.id) return refuse('Please sign in.', 401)
  const ticker = parseTicker((await context.params).ticker)
  if (!ticker) return refuse('That is not a ticker.', 400)
  if (!fafReady()) return refuse(NOT_NOW, 503)

  try {
    const { finished } = await getFafRuns(ticker)
    if (finished && finished.requested_at.toISOString() !== request.nextUrl.searchParams.get('seen')) {
      return NextResponse.json({ status: 'exists' })
    }

    const stock = await getStockAnalysis(ticker)
    if (!stock) return refuse('MOSEE has no analysis of this stock yet.', 404)
    const metrics = (stock.all_metrics ?? {}) as Record<string, unknown>
    const number = (value: unknown) => (typeof value === 'number' && Number.isFinite(value) ? value : null)
    const years = (metrics.earnings_audit as { fiscal_years?: unknown } | undefined)?.fiscal_years
    const outcome = await startFaf({
      ticker: stock.ticker,
      companyName: stock.company_name === stock.ticker ? null : stock.company_name ?? null,
      industry: stock.industry ?? null,
      country: stock.country ?? null,
      accountsYear: Array.isArray(years) ? number(years.at(-1)) : null,
      priceToEarnings: number(metrics.pe_ratio),
      netCashPerShareUsd: number(metrics.net_cash_per_share),
      priceUsd: number(stock.current_price),
    }, session.user.id)
    if (outcome === 'limit') return refuse('FAF has used all its reports for this month.', 429)
    if (outcome === 'unsure') return refuse(LOST_CONTACT, 502)
    // Already running is what the person asked for, so the page simply starts watching it.
    return NextResponse.json({ status: outcome }, { status: 202 })
  } catch (error) {
    console.error(`POST /api/faf/${ticker} failed:`, error)
    return refuse(NOT_NOW, 502)
  }
}
