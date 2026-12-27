'use client'

import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { useRouter } from 'next/navigation'
import { useSession } from 'next-auth/react'
import { useAccess } from '@/lib/use-access'
import { AskFafButton } from '@/components/faf/AskFafButton'
import { SIGNALS, SOURCE_KINDS, type FafClaim, type FafReport, type FafSignal } from '@/lib/faf-report'

interface FafState {
  ready: boolean
  running: { since: string; pagesOpened?: number; searches?: number } | null
  failure: string | null
  report: FafReport | null
  reportedAt: string | null
  left: number
}

const CHECK_EVERY_MS = 6_000

const SIGNAL_STYLE: Record<FafSignal, string> = {
  warning: 'bg-red-50 text-red-800 border-red-200',
  mixed: 'bg-amber-50 text-amber-900 border-amber-200',
  clean: 'bg-green-50 text-green-800 border-green-200',
  not_enough_found: 'bg-gray-50 text-gray-700 border-gray-200',
}

const day = (date: string) =>
  new Date(date).toLocaleDateString('en-IE', { day: 'numeric', month: 'long', year: 'numeric' })

function Claims({ title, claims }: { title: string; claims: FafClaim[] }) {
  if (claims.length === 0) return null
  return (
    <section>
      <h3 className="font-semibold text-gray-900 mb-2">{title}</h3>
      <ul className="space-y-3">
        {claims.map((claim, i) => (
          <li key={i} className="border-l-2 border-gray-200 pl-3">
            <p className="text-sm text-gray-800">{claim.text}</p>
            <details className="mt-1 text-sm text-gray-500">
              <summary className="cursor-pointer py-1">
                {SOURCE_KINDS[claim.source_kind]}: {claim.source_name}, {claim.date}
              </summary>
              <blockquote className="mt-1 italic break-words">&ldquo;{claim.quote}&rdquo;</blockquote>
              {claim.quote_checked === false && (
                <p className="mt-1 text-amber-800">MOSEE could not check this quote. Read the page yourself.</p>
              )}
              <a href={claim.url} target="_blank" rel="noopener noreferrer nofollow" className="inline-block py-1 text-blue-600 hover:text-blue-700">
                Open the page
              </a>
            </details>
          </li>
        ))}
      </ul>
    </section>
  )
}

function Report({ report }: { report: FafReport }) {
  return (
    <div className="space-y-6 mt-4">
      <Claims title="Reasons not to buy" claims={report.reasons_against} />
      <Claims title="Reasons to like it" claims={report.reasons_for} />
      <Claims title="What MOSEE's figures may miss" claims={report.mosee_may_miss} />
      {report.unknowns.length > 0 && (
        <section>
          <h3 className="font-semibold text-gray-900 mb-2">What FAF could not find</h3>
          <ul className="list-disc pl-5 space-y-1 text-sm text-gray-700">
            {report.unknowns.map((unknown, i) => <li key={i}>{unknown}</li>)}
          </ul>
        </section>
      )}
      {report.who_to_ring.length > 0 && (
        <section>
          <h3 className="font-semibold text-gray-900 mb-2">Who to ring</h3>
          <ul className="space-y-2 text-sm text-gray-700">
            {report.who_to_ring.map(({ who, question }, i) => (
              <li key={i}><strong className="text-gray-900">{who}:</strong> {question}</li>
            ))}
          </ul>
        </section>
      )}
      <p className="text-xs text-gray-500">
        Written by AI. MOSEE checks each quote against the page or search result FAF read, but not that FAF understood it.
        {' '}This report never changes MOSEE&apos;s rating.
      </p>
    </div>
  )
}

interface Faf {
  signedIn: boolean
  /** May ask for a report. Anybody signed in may read one. Null while it is not known yet. */
  approved: boolean | null
  state: FafState | null
  asking: boolean
  error: string | null
  ask: () => Promise<void>
}
const FafContext = createContext<Faf | null>(null)

const showCard = () => document.getElementById('faf')?.scrollIntoView({ behavior: 'smooth', block: 'start' })

/** Shares one FAF between the button at the top of a stock's page and the card below it. */
export function FafProvider({ ticker, children }: { ticker: string; children: ReactNode }) {
  const { status } = useSession()
  const [state, setState] = useState<FafState | null>(null)
  const [asking, setAsking] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const address = `/api/faf/${encodeURIComponent(ticker)}`

  const check = useCallback(async () => {
    try {
      const response = await fetch(address)
      if (response.ok) setState(await response.json())
    } catch {
      // Offline for a moment. The next check, or the next visit, picks it up.
    }
  }, [address])

  const signedIn = status === 'authenticated'
  const approved = useAccess()?.ai ?? null
  const running = Boolean(state?.running)
  useEffect(() => {
    if (!signedIn) return
    const first = setTimeout(check, 0)
    const timer = running ? setInterval(check, CHECK_EVERY_MS) : undefined
    return () => {
      clearTimeout(first)
      clearInterval(timer)
    }
  }, [signedIn, running, check])

  const ask = async () => {
    setAsking(true)
    setError(null)
    try {
      const response = await fetch(`${address}?seen=${encodeURIComponent(state?.reportedAt ?? '')}`, { method: 'POST' })
      if (!response.ok) setError((await response.json().catch(() => null))?.error ?? 'FAF could not start. Please try again.')
      await check()
    } catch {
      setError('MOSEE could not be reached. Please try again.')
    } finally {
      setAsking(false)
    }
  }

  // The card is not there yet when the browser itself looks for #faf.
  const loaded = state !== null
  const arrived = useRef(false)
  useEffect(() => {
    if (!loaded || arrived.current) return
    arrived.current = true
    if (window.location.hash === '#faf') showCard()
  }, [loaded])

  return <FafContext value={{ signedIn, approved, state, asking, error, ask }}>{children}</FafContext>
}

/** FAF's report, beside a stock's other buttons: asks for one when there is none. Talking to FAF is AskFafButton. */
export function FafButton() {
  const faf = useContext(FafContext)
  const router = useRouter()
  const { status } = useSession()
  if (!faf || status === 'loading') return null
  const { signedIn, approved, state, asking, ask } = faf
  if (signedIn && (!state || (!state.report && !(state.ready && approved)))) return null

  const onClick = () => {
    if (!signedIn) {
      router.push(`/login?callbackUrl=${encodeURIComponent(window.location.pathname)}`)
      return
    }
    showCard()
    if (!state!.report && !state!.running && state!.left > 0) ask()
  }
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={asking}
      className="cursor-pointer rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
    >
      {asking ? 'Starting...' : state?.running ? 'FAF is working' : state?.report ? "FAF's report" : signedIn ? "Get FAF's report" : 'Ask FAF'}
    </button>
  )
}

/** The scuttlebutt card, and FAF's report once there is one. */
export function FafPanel() {
  const faf = useContext(FafContext)
  // Nothing to offer until FAF is set up, unless there is already a report to read.
  if (!faf?.signedIn || !faf.state || (!faf.state.ready && !faf.state.report)) return null
  const { approved, state, asking, error, ask } = faf
  const running = Boolean(state.running)

  const { report, reportedAt, left } = state
  const problem = error ?? (running ? null : state.failure)
  return (
    <section id="faf" aria-label="Scuttlebutt" className="scroll-mt-20 bg-white rounded-xl shadow-sm border border-gray-100 p-4 sm:p-6 mb-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-gray-900">Scuttlebutt</h2>
          <p className="text-sm text-gray-600">
            {report && reportedAt
              ? `FAF's report, ${day(reportedAt)}`
              : 'FAF reads the latest results, then what competitors, customers and staff say.'}
          </p>
        </div>
        {state.ready && approved && !running && (
          <button
            onClick={ask}
            disabled={asking || left === 0}
            className={`min-h-11 px-5 rounded-lg text-sm font-medium cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed ${
              report ? 'border border-gray-300 text-gray-700 hover:bg-gray-50' : 'bg-indigo-600 text-white hover:bg-indigo-700'
            }`}
          >
            {asking ? 'Starting...' : report ? 'New report' : 'Get the report'}
          </button>
        )}
      </div>

      <div aria-live="polite">
        {state.running && (
          <p className="mt-3 text-sm text-blue-800 bg-blue-50 border border-blue-100 rounded-lg px-4 py-3">
            FAF is working: {state.running.searches ?? 0} searches, {state.running.pagesOpened ?? 0} pages opened.
            This takes several minutes. You can leave this page and come back.
          </p>
        )}
        {problem && <p role="alert" className="mt-3 text-sm text-red-700">{problem}</p>}
      </div>
      {state.ready && approved === false && (
        <p className="mt-2 text-sm text-gray-700">Only approved people can ask FAF or re-analyse a stock. Ask Patrick for access.</p>
      )}
      {state.ready && approved && !running && (
        <p className="mt-2 text-xs text-gray-500">
          {left === 0 ? 'No reports left this month.' : `${left} ${left === 1 ? 'report' : 'reports'} left this month.`}
        </p>
      )}

      {report && (
        <>
          <div className={`mt-4 rounded-lg border px-4 py-3 ${SIGNAL_STYLE[report.signal]}`}>
            <p className="text-sm font-semibold">{SIGNALS[report.signal]}</p>
            <p className="text-sm mt-1">{report.headline}</p>
            {report.dropped ? (
              <p className="text-xs mt-2">
                {report.dropped} {report.dropped === 1 ? 'claim was' : 'claims were'} removed because the quote was not found. The summary above may still lean on {report.dropped === 1 ? 'it' : 'them'}.
              </p>
            ) : null}
          </div>
          <details className="mt-3">
            <summary className="cursor-pointer py-2 text-sm font-medium text-blue-600">Read the full report</summary>
            <Report report={report} />
          </details>
          {state.ready && (
            <div className="mt-3 flex flex-wrap items-center gap-3 border-t border-gray-100 pt-4">
              <AskFafButton />
              <p className="text-sm text-gray-600">Talk it over with FAF.</p>
            </div>
          )}
        </>
      )}
    </section>
  )
}
