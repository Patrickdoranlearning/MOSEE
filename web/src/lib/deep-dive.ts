/**
 * Shared logic for starting a market refresh on GitHub Actions:
 *  - guards against concurrent runs
 *  - inserts a 'pending' mosee_analysis_runs row
 *  - dispatches the workflow with that run id
 *  - rolls the row back to 'failed' if dispatch fails so the UI never gets stuck
 *
 * Used by:
 *  - POST /api/deep-dive/trigger  (auth'd users hitting the button)
 *  - GET  /api/cron/deep-dive     (daily watchdog)
 */

import {
  ensureDeepDiveSchema,
  getActiveRun,
  getLatestRun,
  createPendingRun,
  markRunFailed,
  sweepStaleRuns,
  type AnalysisRun,
} from '@/lib/db'

// GitHub's own schedule runs the refresh daily; the watchdog only steps in once a
// day has clearly been missed.
const WATCHDOG_STALE_HOURS = 36
// After a failure, retry at the next daily check rather than hours later: a run that
// was throttled should not be followed by another the same day.
const WATCHDOG_RETRY_HOURS = 20

// Both scheduled workflows are switched off together after 60 quiet days.
const SCHEDULED_WORKFLOWS = ['market-refresh.yml', 'mark-outcomes.yml']

export type TriggerResult =
  | { ok: true; run: AnalysisRun }
  | { ok: false; status: number; error: string; run?: AnalysisRun }

export async function triggerDeepDive(args: {
  kind: 'manual' | 'scheduled'
  triggeredBy: string | null
}): Promise<TriggerResult> {
  const repo = process.env.GITHUB_REPO          // e.g. "Patrickdoranlearning/MOSEE"
  const token = process.env.GITHUB_DISPATCH_TOKEN // PAT with `actions:write`

  if (!repo || !token) {
    return {
      ok: false,
      status: 500,
      error: 'Server is missing GITHUB_REPO or GITHUB_DISPATCH_TOKEN.',
    }
  }

  await ensureDeepDiveSchema()
  await sweepStaleRuns()

  // Block if a run is already in-flight.
  const active = await getActiveRun()
  if (active) {
    return {
      ok: false,
      status: 409,
      error: 'A deep-dive is already in progress.',
      run: active,
    }
  }

  const latest = args.kind === 'scheduled' ? await getLatestRun() : null
  if (latest) {
    const ageHours = (Date.now() - new Date(latest.created_at).getTime()) / 3_600_000
    if (ageHours < (latest.status === 'failed' ? WATCHDOG_RETRY_HOURS : WATCHDOG_STALE_HOURS)) {
      return {
        ok: false,
        status: 429,
        error: `Last refresh started ${Math.floor(ageHours)}h ago (${latest.status}); not due a restart yet.`,
        run: latest,
      }
    }
  }

  // Reserve the row first so the UI can show "pending" the instant the
  // dispatch fires (it might take a few seconds for Actions to spin up).
  const run = await createPendingRun({
    kind: args.kind,
    triggeredBy: args.triggeredBy,
  })

  const workflowUrl = (file: string) =>
    `https://api.github.com/repos/${repo}/actions/workflows/${file}`
  const headers = {
    Accept: 'application/vnd.github+json',
    Authorization: `Bearer ${token}`,
    'X-GitHub-Api-Version': '2022-11-28',
  }

  let resp: Response
  try {
    // GitHub refuses to dispatch a workflow it has switched off. Enabling one that
    // is already on is a no-op, and a failure here surfaces in the dispatch below.
    await Promise.all(
      SCHEDULED_WORKFLOWS.map(file => fetch(`${workflowUrl(file)}/enable`, { method: 'PUT', headers }))
    )

    resp = await fetch(`${workflowUrl(SCHEDULED_WORKFLOWS[0])}/dispatches`, {
      method: 'POST',
      headers,
      body: JSON.stringify({
        ref: process.env.GITHUB_REF || 'main',
        inputs: {
          run_id: run.id,
          run_kind: args.kind,
          triggered_by: args.triggeredBy ?? '',
          debug_mode: 'false',
        },
      }),
    })
  } catch (e) {
    await markRunFailed(run.id, `Workflow dispatch threw: ${e instanceof Error ? e.message : String(e)}`)
    return {
      ok: false,
      status: 502,
      error: 'Failed to reach GitHub Actions.',
      run,
    }
  }

  if (!resp.ok) {
    const detail = await resp.text().catch(() => '')
    await markRunFailed(run.id, `Workflow dispatch returned ${resp.status}: ${detail.slice(0, 500)}`)
    return {
      ok: false,
      status: 502,
      error: `GitHub returned ${resp.status} when dispatching the workflow.`,
      run,
    }
  }

  return { ok: true, run }
}
