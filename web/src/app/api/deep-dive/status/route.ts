import { NextResponse } from 'next/server'
import { auth } from '@/auth'
import { getActiveRun, getDataCoverage, getLatestRun, sweepStaleRuns } from '@/lib/db'
import type { AnalysisRun } from '@/lib/db'

export const dynamic = 'force-dynamic'

/**
 * triggered_by holds a user email and error_message raw program output. The route stays public so DeepDiveButton can
 * poll without a session, but only signed-in
 * callers get either one.
 */
function redactRun(run: AnalysisRun | null, includePii: boolean): AnalysisRun | null {
  if (!run || includePii) return run
  return { ...run, triggered_by: null, error_message: run.error_message && 'The last update failed.' }
}

export async function GET() {
  try {
    await sweepStaleRuns()
    const [session, active, latest, coverage] = await Promise.all([
      auth(),
      getActiveRun(),
      getLatestRun(),
      getDataCoverage(),
    ])
    const includePii = Boolean(session?.user?.id)
    return NextResponse.json({
      active: redactRun(active, includePii),
      latest: redactRun(latest, includePii),
      coverage,
    })
  } catch (e) {
    console.error('GET /api/deep-dive/status error:', e)
    return NextResponse.json(
      { error: 'The update status is not available right now.' },
      { status: 500 }
    )
  }
}
