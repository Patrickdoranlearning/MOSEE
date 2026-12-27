'use client'

/**
 * The reserved ten points, written by hand.
 *
 * Everything else in the Quality Capitulation score is arithmetic. This is the
 * judgement — temporary distress or destroyed earning power — and it is the one
 * part where a patient owner has an edge a model does not: you can wait five
 * years, you have no client to explain a drawdown to, and you are not marked to
 * market in December.
 *
 * The form refuses short answers on purpose. The ">80 out of 100" band is meant
 * to mean the investigation happened, so it has to actually happen.
 */

import { useEffect, useState } from 'react'
import Link from 'next/link'
import { useSession } from 'next-auth/react'
import { useAccess } from '@/lib/use-access'
import {
  ASSESSMENT_QUESTIONS,
  MIN_ANSWER_CHARS,
  type QCAssessment,
  type AssessmentVerdict,
  type AssessmentConviction,
} from '@/types/mosee'

const VERDICT_OPTIONS: { value: AssessmentVerdict; label: string; hint: string }[] = [
  { value: 'TEMPORARY', label: 'Temporary', hint: 'The earning power survives this' },
  { value: 'UNCERTAIN', label: "Can't tell yet", hint: 'Honest — and worth few points' },
  { value: 'PERMANENT', label: 'Permanent', hint: 'Earning power destroyed — rejects the candidate' },
]

const CONVICTION_OPTIONS: AssessmentConviction[] = ['HIGH', 'MEDIUM', 'LOW']

interface Props {
  ticker: string
  currentDrawdown: number | null
  qcMechanical: number | null
}

const NOTE = 'mt-5 rounded-lg border border-gray-200 bg-gray-50 p-4 text-sm text-gray-700'
const addressOf = (ticker: string) => `/api/qc-assessment/${encodeURIComponent(ticker)}`

/**
 * Loads the written judgement for signed-in people. It is never part of the stock's page:
 * anyone can open that, and a stored copy of it would show one person's words to everybody.
 */
export function NarrativeAssessment(props: Props) {
  const { data, status } = useSession()
  if (status === 'loading') return null
  // Starts afresh for each person, so nobody edits what was loaded for somebody else.
  if (data?.user) return <SignedInAssessment key={data.user.id} {...props} />
  return (
    <p className={NOTE}>
      The last 10 points are a written judgement.{' '}
      <Link href={`/login?callbackUrl=${encodeURIComponent(`/stock/${props.ticker}`)}`} className="font-medium text-blue-600 hover:text-blue-700">
        Sign in
      </Link>{' '}
      to read it.
    </p>
  )
}

function SignedInAssessment(props: Props) {
  const { ticker } = props
  const access = useAccess()
  // undefined until loaded: an empty form must not hide an assessment that is there.
  const [existing, setExisting] = useState<QCAssessment | null | undefined>(undefined)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    fetch(addressOf(ticker), { signal: controller.signal })
      .then(async response => {
        if (!response.ok) throw new Error(String(response.status))
        setExisting((await response.json()).assessment)
      })
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true)
      })
    return () => controller.abort()
  }, [ticker])

  // Who may write is asked separately, so an empty form waits for that answer too.
  if (existing || (existing === null && access)) {
    return <AssessmentForm {...props} existing={existing} mayWrite={Boolean(access?.ai)} onSaved={setExisting} />
  }
  return (
    <p role={failed ? 'alert' : undefined} className={NOTE}>
      {failed ? 'The written judgement could not be loaded. Please reload the page.' : 'Loading the written judgement...'}
    </p>
  )
}

function AssessmentForm({ ticker, existing, mayWrite, onSaved, currentDrawdown, qcMechanical }: Props & {
  existing: QCAssessment | null
  mayWrite: boolean
  onSaved: (assessment: QCAssessment) => void
}) {
  // Stays open if approval is taken away meanwhile, so nothing typed is lost.
  const [open, setOpen] = useState(!existing && mayWrite)
  const [verdict, setVerdict] = useState<AssessmentVerdict | ''>(existing?.verdict ?? '')
  const [conviction, setConviction] = useState<AssessmentConviction | ''>(existing?.conviction ?? '')
  const [answers, setAnswers] = useState<Record<string, string>>(existing?.answers ?? {})
  const [notes, setNotes] = useState(existing?.notes ?? '')
  const [saving, setSaving] = useState(false)
  const [problems, setProblems] = useState<string[]>([])
  const [saved, setSaved] = useState(false)

  const setAnswer = (key: string, value: string) =>
    setAnswers(prev => ({ ...prev, [key]: value }))

  const complete =
    verdict !== '' &&
    conviction !== '' &&
    ASSESSMENT_QUESTIONS.every(q => (answers[q.key] ?? '').trim().length >= MIN_ANSWER_CHARS)

  const submit = async () => {
    setSaving(true)
    setProblems([])
    setSaved(false)
    try {
      const res = await fetch(addressOf(ticker), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          verdict,
          conviction,
          answers,
          notes: notes || null,
          // Frozen with the judgement so a thesis written at −55% is not silently
          // reused at −80%.
          drawdown_at_assessment: currentDrawdown,
          qc_mechanical_at_assessment: qcMechanical,
        }),
      })
      const data = await res.json()
      if (!res.ok) {
        setProblems(data.problems ?? [data.error ?? 'Could not save'])
        return
      }
      onSaved(data.assessment)
      setSaved(true)
      setOpen(false)
    } catch {
      setProblems(['Could not reach the server'])
    } finally {
      setSaving(false)
    }
  }

  if (!existing && !open && !mayWrite) {
    return <p className={NOTE}>Nobody has written this stock&apos;s judgement yet. Only approved people can write one. Ask Patrick for access.</p>
  }

  // --- collapsed view of an existing assessment ---
  if (existing && !open) {
    return (
      <div className="mt-5 rounded-lg border border-emerald-200 bg-emerald-50 p-4">
        <div className="flex items-start justify-between gap-4">
          <div>
            <div className="text-sm font-medium text-emerald-900">
              Assessed {existing?.verdict.toLowerCase()} · {existing?.conviction.toLowerCase()} conviction
            </div>
            <div className="text-xs text-emerald-800 mt-0.5">
              {existing?.assessed_at}
              {existing?.drawdown_at_assessment != null &&
                ` · written at −${(existing.drawdown_at_assessment * 100).toFixed(0)}%`}
            </div>
          </div>
          {mayWrite && (
            <button
              onClick={() => { setOpen(true); setSaved(false) }}
              className="text-sm text-emerald-800 underline hover:text-emerald-900 whitespace-nowrap"
            >
              Revisit
            </button>
          )}
        </div>
        {saved && (
          <p className="mt-2 text-xs text-emerald-800">Saved. The score updates on the next analysis run.</p>
        )}
        <div className="mt-3 space-y-2">
          {ASSESSMENT_QUESTIONS.map(q => (
            <div key={q.key}>
              <div className="text-xs font-medium text-emerald-900">{q.prompt}</div>
              <p className="text-sm text-emerald-800 whitespace-pre-wrap">{existing?.answers?.[q.key]}</p>
            </div>
          ))}
          {existing.notes && (
            <div>
              <div className="text-xs font-medium text-emerald-900">Notes</div>
              <p className="text-sm text-emerald-800 whitespace-pre-wrap">{existing.notes}</p>
            </div>
          )}
        </div>
      </div>
    )
  }

  // --- the form ---
  return (
    <div className="mt-5 rounded-lg border border-amber-200 bg-amber-50 p-4">
      <div className="text-sm font-medium text-amber-900">
        The last 10 points: temporary or permanent?
      </div>
      <p className="mt-1 text-sm text-amber-800">
        This is the judgement the whole strategy consists of, and no margin slope can stand in for
        it. Answer all three and the score becomes a total out of 100.
      </p>

      <div className="mt-4 space-y-4">
        {ASSESSMENT_QUESTIONS.map(q => {
          const value = answers[q.key] ?? ''
          const short = value.trim().length > 0 && value.trim().length < MIN_ANSWER_CHARS
          return (
            <div key={q.key}>
              <label className="block text-sm font-medium text-amber-900">
                {q.prompt}
              </label>
              <p className="text-xs text-amber-700 mt-0.5">{q.help}</p>
              <textarea
                value={value}
                onChange={e => setAnswer(q.key, e.target.value)}
                rows={3}
                className="mt-1.5 w-full rounded-lg border border-amber-300 bg-white px-3 py-2 text-sm text-gray-900 focus:outline-none focus:ring-2 focus:ring-amber-500"
                placeholder="Write it in your own words…"
              />
              <div className={`text-xs mt-0.5 ${short ? 'text-red-600' : 'text-amber-600'}`}>
                {value.trim().length}/{MIN_ANSWER_CHARS} characters minimum
              </div>
            </div>
          )
        })}

        <div>
          <span className="block text-sm font-medium text-amber-900 mb-1.5">Your judgement</span>
          <div className="flex flex-wrap gap-2">
            {VERDICT_OPTIONS.map(o => (
              <button
                key={o.value}
                type="button"
                onClick={() => setVerdict(o.value)}
                className={`flex flex-col items-start px-3 py-2 rounded-lg border text-sm transition-colors ${
                  verdict === o.value
                    ? 'bg-amber-600 text-white border-amber-600'
                    : 'bg-white text-amber-900 border-amber-300 hover:bg-amber-100'
                }`}
              >
                <span className="font-medium">{o.label}</span>
                <span className={`text-[11px] ${verdict === o.value ? 'text-amber-50' : 'text-amber-700'}`}>
                  {o.hint}
                </span>
              </button>
            ))}
          </div>
        </div>

        <div>
          <span className="block text-sm font-medium text-amber-900 mb-1.5">How sure are you?</span>
          <div className="flex gap-2">
            {CONVICTION_OPTIONS.map(c => (
              <button
                key={c}
                type="button"
                onClick={() => setConviction(c)}
                className={`px-3 py-1.5 rounded-lg border text-sm transition-colors ${
                  conviction === c
                    ? 'bg-amber-600 text-white border-amber-600'
                    : 'bg-white text-amber-900 border-amber-300 hover:bg-amber-100'
                }`}
              >
                {c[0] + c.slice(1).toLowerCase()}
              </button>
            ))}
          </div>
        </div>

        <div>
          <label className="block text-sm font-medium text-amber-900">Anything else (optional)</label>
          <textarea
            value={notes}
            onChange={e => setNotes(e.target.value)}
            rows={2}
            className="mt-1.5 w-full rounded-lg border border-amber-300 bg-white px-3 py-2 text-sm text-gray-900 focus:outline-none focus:ring-2 focus:ring-amber-500"
          />
        </div>
      </div>

      {problems.length > 0 && (
        <ul className="mt-3 list-disc list-inside text-sm text-red-700 space-y-0.5">
          {problems.map((p, i) => <li key={i}>{p}</li>)}
        </ul>
      )}

      <div className="mt-4 flex items-center gap-3">
        <button
          onClick={submit}
          disabled={!complete || saving || !mayWrite}
          className="px-4 py-2 rounded-lg text-sm font-medium bg-amber-600 text-white disabled:bg-amber-300 disabled:cursor-not-allowed hover:bg-amber-700 transition-colors"
        >
          {saving ? 'Saving…' : existing ? 'Update assessment' : 'Record assessment'}
        </button>
        {existing && (
          <button
            onClick={() => { setOpen(false); setProblems([]) }}
            className="text-sm text-amber-800 underline hover:text-amber-900"
          >
            Cancel
          </button>
        )}
        {!mayWrite ? (
          <span role="status" className="text-xs text-red-700">
            Your account is no longer approved to save this. Copy your words if you want to keep them.
          </span>
        ) : !complete && (
          <span className="text-xs text-amber-700">
            All three answers, a judgement and a conviction are required.
          </span>
        )}
      </div>

      <p className="mt-3 text-xs text-amber-700">
        Assessments expire after 12 months, and sooner if the drawdown moves more than 15 points —
        a thesis written at one price is not a thesis about the same company at another.
      </p>
    </div>
  )
}
