'use client'

import Link from 'next/link'
import { useEffect, useState, useCallback } from 'react'
import { useAccess } from '@/lib/use-access'

type RunStatus = 'pending' | 'running' | 'completed' | 'failed'

type Run = {
  id: string
  status: RunStatus
  kind: 'manual' | 'scheduled'
  triggered_by: string | null
  total_stocks: number
  current_index: number
  current_ticker: string | null
  stocks_analyzed: number
  error_message: string | null
  started_at: string | null
  finished_at: string | null
  created_at: string
  scope: { universe?: { rows_after_filter?: number } } | null
}

type Coverage = {
  stocks_stored: number
  stocks_failing: number
  stocks_priced: number
}

type StatusPayload = {
  active: Run | null
  latest: Run | null
  coverage: Coverage | null
}

const POLL_MS_ACTIVE = 5_000
const POLL_MS_IDLE = 60_000

// The refresh runs daily, so three quiet days means it has stopped.
const STALE_MS = 3 * 86_400_000

function fmtAge(iso: string | null): string {
  if (!iso) return ''
  const ms = Date.now() - new Date(iso).getTime()
  const days = Math.floor(ms / 86_400_000)
  if (days >= 1) return `${days}d ago`
  const hours = Math.floor(ms / 3_600_000)
  if (hours >= 1) return `${hours}h ago`
  const mins = Math.max(1, Math.floor(ms / 60_000))
  return `${mins}m ago`
}

function fmtEta(run: Run): string | null {
  if (!run.started_at || run.current_index <= 0 || run.total_stocks <= 0) return null
  const elapsed = Date.now() - new Date(run.started_at).getTime()
  const perStock = elapsed / run.current_index
  const remaining = perStock * (run.total_stocks - run.current_index)
  if (!Number.isFinite(remaining) || remaining <= 0) return null
  const hours = remaining / 3_600_000
  if (hours >= 1) return `~${hours.toFixed(1)}h left`
  const mins = Math.max(1, Math.round(remaining / 60_000))
  return `~${mins}m left`
}

export function DeepDiveButton() {
  const access = useAccess()
  const [active, setActive] = useState<Run | null>(null)
  const [latest, setLatest] = useState<Run | null>(null)
  const [coverage, setCoverage] = useState<Coverage | null>(null)
  const [stale, setStale] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [needsAuth, setNeedsAuth] = useState(false)

  const fetchStatus = useCallback(async () => {
    try {
      const res = await fetch('/api/deep-dive/status', { cache: 'no-store' })
      if (!res.ok) return
      const data = (await res.json()) as StatusPayload
      setActive(data.active)
      setLatest(data.latest)
      setCoverage(data.coverage)
      setStale(
        !data.active &&
          !!data.latest &&
          Date.now() - new Date(data.latest.created_at).getTime() > STALE_MS
      )
    } catch {
      // Network blips during polling are non-fatal.
    }
  }, [])

  // Not `active` itself: every answer brings a new one, which would ask again at once.
  const updating = active !== null
  useEffect(() => {
    fetchStatus()
    const interval = setInterval(fetchStatus, updating ? POLL_MS_ACTIVE : POLL_MS_IDLE)
    return () => clearInterval(interval)
  }, [fetchStatus, updating])

  const onClick = async () => {
    setSubmitting(true)
    setError(null)
    setNeedsAuth(false)
    try {
      const res = await fetch('/api/deep-dive/trigger', {
        method: 'POST',
      })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) {
        if (res.status === 401) {
          setNeedsAuth(true)
        } else {
          setError(data?.error ?? `Request failed (${res.status}).`)
        }
        if (data?.run) setActive(data.run.status === 'pending' || data.run.status === 'running' ? data.run : null)
      } else {
        setActive(data.run)
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Request failed.')
    } finally {
      setSubmitting(false)
    }
  }

  const isInFlight = active && (active.status === 'pending' || active.status === 'running')
  const eta = isInFlight ? fmtEta(active!) : null
  const pct =
    isInFlight && active!.total_stocks > 0
      ? Math.min(100, Math.round((active!.current_index / active!.total_stocks) * 100))
      : 0

  return (
    <div className="rounded-lg border border-gray-200 bg-white p-4 mb-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-gray-900">Market data</h2>
          <p className="text-sm text-gray-500 mt-0.5">
            Updates automatically every day, longest-waiting stocks first.
          </p>
        </div>

        {!isInFlight && access?.ai && (
          <button
            type="button"
            disabled={submitting}
            onClick={onClick}
            className="inline-flex items-center rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white shadow-sm hover:bg-blue-500 disabled:bg-blue-300"
          >
            {submitting ? 'Starting…' : 'Update now'}
          </button>
        )}
      </div>

      {isInFlight && (
        <div className="mt-4">
          <div className="flex items-center justify-between text-sm text-gray-700">
            <span>
              {active!.status === 'pending' ? 'Waiting for runner…' : 'Running'}
              {active!.current_ticker ? ` ✦ ${active!.current_ticker}` : ''}
            </span>
            <span className="tabular-nums text-gray-500">
              {active!.current_index}/{active!.total_stocks || '—'}
              {eta ? ` ✦ ${eta}` : ''}
            </span>
          </div>
          <div className="mt-2 h-2 w-full overflow-hidden rounded bg-gray-100">
            <div
              className="h-full bg-blue-600 transition-all"
              style={{ width: `${pct}%` }}
            />
          </div>
          <p className="mt-2 text-xs text-gray-500">
            Started {fmtAge(active!.started_at ?? active!.created_at)} • triggered by{' '}
            {active!.triggered_by ?? 'unknown'} ({active!.kind})
          </p>
        </div>
      )}

      {!isInFlight && latest && (
        <p className="mt-3 text-xs text-gray-500">
          Last run: {latest.status} • {fmtAge(latest.finished_at ?? latest.created_at)} •{' '}
          {latest.stocks_analyzed} stocks
          {latest.status === 'failed' && latest.error_message ? ` • ${latest.error_message}` : ''}
        </p>
      )}

      {coverage && (
        <p className="mt-1 text-xs text-gray-500">
          {coverage.stocks_stored.toLocaleString()}
          {latest?.scope?.universe?.rows_after_filter
            ? ` of ${latest.scope.universe.rows_after_filter.toLocaleString()}`
            : ''}{' '}
          stocks analysed • {coverage.stocks_priced.toLocaleString()} with daily prices •{' '}
          {coverage.stocks_failing.toLocaleString()} with no usable data
        </p>
      )}

      {stale && (
        <p className="mt-3 rounded-md bg-amber-50 border border-amber-200 p-3 text-sm text-amber-900">
          The daily update has not run since {fmtAge(latest!.created_at)}. Prices and verdicts
          below are out of date.
        </p>
      )}

      {needsAuth && (
        <div className="mt-3 rounded-md bg-amber-50 border border-amber-200 p-3 text-sm text-amber-900">
          You need to be signed in to start an update.{' '}
          <Link
            href={`/login?callbackUrl=${encodeURIComponent('/picks')}`}
            className="font-medium underline hover:text-amber-700"
          >
            Sign in
          </Link>
        </div>
      )}

      {error && (
        <div className="mt-3 rounded-md bg-amber-50 border border-amber-200 p-3 text-sm">
          <p className="text-amber-900">{error}</p>
        </div>
      )}
    </div>
  )
}
