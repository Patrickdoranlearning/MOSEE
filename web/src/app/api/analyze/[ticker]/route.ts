import { NextRequest, NextResponse } from 'next/server'
import { auth } from '@/auth'
import { aiRefusal } from '@/lib/access'
import { analysisService, pythonUnavailable, runPythonScript } from '@/lib/python'
import { parseTicker } from '@/lib/ticker'

export const maxDuration = 130

interface RouteContext {
  params: Promise<{ ticker: string }>
}

// Track active analyses to prevent concurrent runs for the same ticker
const activeAnalyses = new Set<string>()

async function runRemoteAnalysis(service: { url: string; key: string }, ticker: string): Promise<NextResponse> {
  const response = await fetch(service.url, {
    method: 'POST',
    headers: { Authorization: `Bearer ${service.key}`, 'Content-Type': 'application/json' },
    body: JSON.stringify({ ticker }),
    signal: AbortSignal.timeout(122_000),
    cache: 'no-store',
  })
  const result = await response.json().catch(() => null)
  // A 401 here means the two projects' keys differ, not that the user is signed out.
  if (!result?.status || response.status === 401) {
    console.error(`[analyze/${ticker}] analysis service returned ${response.status}`)
    return NextResponse.json(
      { status: 'error', error: 'The analysis did not finish. Please try again in a few minutes.' },
      { status: 502 }
    )
  }
  return NextResponse.json(result, { status: response.status })
}

async function runAnalysis(ticker: string): Promise<{ status: string; ticker: string; [key: string]: unknown }> {
  let code: number
  let stdout: string
  let stderr: string
  try {
    ({ code, stdout, stderr } = await runPythonScript('run_on_demand.py', [ticker], { timeoutMs: 120_000 }))
  } catch (err) {
    throw new Error(`Failed to start analysis process: ${err instanceof Error ? err.message : String(err)}`)
  }

  if (stderr) {
    console.log(`[analyze/${ticker}] ${stderr}`)
  }

  // Parse the last line of stdout as JSON (in case there's extra output)
  const lines = stdout.trim().split('\n')
  const lastLine = lines[lines.length - 1]

  try {
    return JSON.parse(lastLine)
  } catch {
    throw new Error(
      code !== 0
        ? `Analysis process exited with code ${code}: ${stderr.slice(-200)}`
        : 'Failed to parse analysis output'
    )
  }
}

export async function POST(
  request: NextRequest,
  context: RouteContext
): Promise<NextResponse> {
  // This route spawns a Python process and overwrites stored verdicts in the
  // production DB, so it needs an approved person.
  const session = await auth()
  if (!session?.user?.id) {
    return NextResponse.json({ error: 'Unauthorized' }, { status: 401 })
  }
  const refusal = await aiRefusal(session.user.id)
  if (refusal) return refusal

  const service = analysisService()
  const unavailable = service ? null : pythonUnavailable()
  if (unavailable) return unavailable

  const { ticker } = await context.params
  const sanitized = parseTicker(ticker)

  if (!sanitized) {
    return NextResponse.json(
      { status: 'error', error: 'Invalid ticker symbol' },
      { status: 400 }
    )
  }

  if (activeAnalyses.has(sanitized)) {
    return NextResponse.json(
      { status: 'error', error: 'Analysis already in progress for this ticker' },
      { status: 409 }
    )
  }

  activeAnalyses.add(sanitized)

  try {
    if (service) return await runRemoteAnalysis(service, sanitized)
    const result = await runAnalysis(sanitized)
    return NextResponse.json(result)
  } catch (error) {
    return NextResponse.json(
      { status: 'error', error: error instanceof Error ? error.message : 'Analysis failed' },
      { status: 500 }
    )
  } finally {
    activeAnalyses.delete(sanitized)
  }
}
