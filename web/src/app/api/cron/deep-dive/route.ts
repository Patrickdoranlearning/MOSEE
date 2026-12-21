import { NextRequest, NextResponse } from 'next/server'
import { triggerDeepDive } from '@/lib/deep-dive'

/**
 * Daily watchdog (Vercel Cron). GitHub's own schedule normally runs the refresh; this
 * restarts it when a day has been missed, including after GitHub switches the
 * schedule off for repository inactivity. Vercel pings GET with a bearer token
 * matching CRON_SECRET. If the secret is not configured we refuse to trigger
 * rather than running unauthenticated — a missing secret is a misconfiguration,
 * not a license to fire.
 */
export async function GET(request: NextRequest) {
  const secret = process.env.CRON_SECRET
  if (!secret) {
    return NextResponse.json(
      { error: 'CRON_SECRET is not configured' },
      { status: 503 }
    )
  }
  const auth = request.headers.get('authorization')
  if (auth !== `Bearer ${secret}`) {
    return NextResponse.json({ error: 'Unauthorized' }, { status: 401 })
  }

  const result = await triggerDeepDive({
    kind: 'scheduled',
    triggeredBy: 'vercel-cron',
  })

  if (!result.ok) {
    // 409/429 here mean "we deliberately skipped" — return 200 so Vercel
    // doesn't keep retrying.
    const skipped = result.status === 409 || result.status === 429
    return NextResponse.json(
      { ok: false, skipped, error: result.error, run: result.run ?? null },
      { status: skipped ? 200 : result.status }
    )
  }

  return NextResponse.json({ ok: true, run: result.run })
}
