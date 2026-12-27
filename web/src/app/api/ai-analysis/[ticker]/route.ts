import { NextRequest, NextResponse } from 'next/server'
import { auth } from '@/auth'
import { aiRefusal } from '@/lib/access'
import { pythonUnavailable, runPythonScript } from '@/lib/python'
import { sql } from '@/lib/pg'
import { parseTicker } from '@/lib/ticker'

interface RouteContext {
  params: Promise<{ ticker: string }>
}

// Track active AI analyses to prevent concurrent runs
const activeAnalyses = new Set<string>()

async function runAIAnalysis(ticker: string): Promise<void> {
  let code: number
  let stderr: string
  try {
    ({ code, stderr } = await runPythonScript('run_ai_analysis.py', [ticker, '--verbose'], { timeoutMs: 180_000 })) // 3 minutes — AI analysis takes longer
  } catch (err) {
    throw new Error(`Failed to start AI analysis process: ${err instanceof Error ? err.message : String(err)}`)
  }

  if (stderr) {
    console.log(`[ai-analysis/${ticker}] ${stderr}`)
  }

  if (code !== 0) {
    throw new Error(
      `AI analysis process exited with code ${code}: ${stderr.slice(-300)}`
    )
  }
}

async function fetchAIAnalysis(ticker: string) {
  const result = await sql`
    SELECT * FROM mosee_ai_analyses
    WHERE UPPER(ticker) = UPPER(${ticker})
    ORDER BY analysis_date DESC
    LIMIT 1
  `
  if (result.rows.length === 0) return null
  const row = result.rows[0]
  // composite_ai_score is NUMERIC(5,2); pg returns NUMERIC as a
  // string. The client calls .toFixed() on it, which throws on a string — coerce
  // to a real number here (same discipline as convertNumericFields in db.ts).
  if (row.composite_ai_score != null) {
    row.composite_ai_score = Number(row.composite_ai_score)
  }
  return row
}

/**
 * POST /api/ai-analysis/[ticker]
 * Trigger on-demand AI analysis of annual reports for a stock.
 */
export async function POST(
  request: NextRequest,
  context: RouteContext
): Promise<NextResponse> {
  // This route spawns a Python process and spends paid Gemini credits, so it
  // needs an approved person.
  const session = await auth()
  if (!session?.user?.id) {
    return NextResponse.json({ status: 'error', error: 'Unauthorized' }, { status: 401 })
  }
  const refusal = await aiRefusal(session.user.id)
  if (refusal) return refusal

  const unavailable = pythonUnavailable()
  if (unavailable) return unavailable

  const { ticker } = await context.params
  const sanitized = parseTicker(ticker)

  if (!sanitized) {
    return NextResponse.json(
      { status: 'error', error: 'Invalid ticker symbol' },
      { status: 400 }
    )
  }

  // Check for GEMINI_API_KEY
  if (!process.env.GEMINI_API_KEY) {
    return NextResponse.json(
      { status: 'error', error: 'GEMINI_API_KEY not configured on server' },
      { status: 503 }
    )
  }

  if (activeAnalyses.has(sanitized)) {
    return NextResponse.json(
      { status: 'error', error: 'AI analysis already in progress for this ticker' },
      { status: 409 }
    )
  }

  activeAnalyses.add(sanitized)

  try {
    await runAIAnalysis(sanitized)

    const analysis = await fetchAIAnalysis(sanitized)

    if (analysis) {
      return NextResponse.json({
        status: 'completed',
        analysis,
      })
    }

    return NextResponse.json({
      status: 'completed',
      analysis: null,
      message: 'Analysis completed but no results found in database',
    })
  } catch (error) {
    return NextResponse.json(
      { status: 'error', error: error instanceof Error ? error.message : 'AI analysis failed' },
      { status: 500 }
    )
  } finally {
    activeAnalyses.delete(sanitized)
  }
}

/**
 * GET /api/ai-analysis/[ticker]
 * Fetch existing AI analysis for a stock (if available).
 */
export async function GET(
  request: NextRequest,
  context: RouteContext
): Promise<NextResponse> {
  const { ticker } = await context.params
  const sanitized = parseTicker(ticker)

  if (!sanitized) {
    return NextResponse.json(
      { status: 'error', error: 'Invalid ticker symbol' },
      { status: 400 }
    )
  }

  try {
    const analysis = await fetchAIAnalysis(sanitized)

    if (analysis) {
      return NextResponse.json({
        status: 'found',
        analysis,
      })
    }

    return NextResponse.json({
      status: 'not_found',
      analysis: null,
    })
  } catch (error) {
    console.error(`AI analysis of ${sanitized} could not be read:`, error)
    return NextResponse.json(
      { status: 'error', error: 'The saved analysis could not be loaded.' },
      { status: 500 }
    )
  }
}
