import { NextRequest, NextResponse } from 'next/server'
import { pythonUnavailable, runPythonScript } from '@/lib/python'

interface RouteContext {
  params: Promise<{ ticker: string }>
}

async function fetchPreview(ticker: string): Promise<Record<string, unknown>> {
  let code: number
  let stdout: string
  let stderr: string
  try {
    ({ code, stdout, stderr } = await runPythonScript('fetch_preview.py', [ticker], { timeoutMs: 20_000 }))
  } catch (err) {
    throw new Error(`Failed to start preview process: ${err instanceof Error ? err.message : String(err)}`)
  }

  if (stderr) {
    console.log(`[preview/${ticker}] ${stderr}`)
  }

  const lines = stdout.trim().split('\n')
  const lastLine = lines[lines.length - 1]

  try {
    return JSON.parse(lastLine)
  } catch {
    throw new Error(
      code !== 0
        ? `Preview failed with code ${code}`
        : 'Failed to parse preview output'
    )
  }
}

export async function GET(
  request: NextRequest,
  context: RouteContext
): Promise<NextResponse> {
  const unavailable = pythonUnavailable()
  if (unavailable) return unavailable

  const { ticker } = await context.params
  const sanitized = ticker.toUpperCase().replace(/[^A-Z0-9.\-]/g, '')

  if (!sanitized || sanitized.length > 10) {
    return NextResponse.json(
      { status: 'error', error: 'Invalid ticker symbol' },
      { status: 400 }
    )
  }

  try {
    const result = await fetchPreview(sanitized)
    return NextResponse.json(result)
  } catch (error) {
    console.error(`Preview of ${sanitized} failed:`, error)
    return NextResponse.json(
      { status: 'error', error: 'The preview could not be loaded. Please try again.' },
      { status: 500 }
    )
  }
}
