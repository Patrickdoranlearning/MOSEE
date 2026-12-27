'use client'

import { useState, type ReactNode } from 'react'

export const inputStyle = 'w-full rounded-lg border border-gray-300 bg-white px-3 py-2.5 text-base outline-none focus:border-green-500 focus:ring-2 focus:ring-green-500 sm:text-sm'
export const addButton = 'rounded-lg bg-green-600 px-4 py-2.5 text-sm font-medium text-white hover:bg-green-700 disabled:opacity-50'

/** Sends a change and reloads the page's figures. Returns what went wrong, or null. */
export type Send = (method: string, path: string, body?: unknown) => Promise<string | null>

export function Section({ title, total, children }: { title: string; total?: string; children: ReactNode }) {
  return (
    <section className="rounded-xl border border-gray-200 bg-white">
      <div className="flex items-baseline justify-between gap-3 border-b border-gray-100 px-4 py-3">
        <h2 className="font-semibold text-gray-900">{title}</h2>
        {total && <span className="font-semibold tabular-nums text-gray-900">{total}</span>}
      </div>
      {children}
    </section>
  )
}

export function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="block min-w-0 flex-1">
      <span className="mb-1 block text-xs font-medium text-gray-600">{label}</span>
      {children}
    </label>
  )
}

export function AmountInput({ value, onChange, placeholder = '0.00' }: { value: string; onChange: (value: string) => void; placeholder?: string }) {
  return (
    <input type="text" inputMode="decimal" autoComplete="off" required value={value} placeholder={placeholder}
      onChange={event => onChange(event.target.value)} className={inputStyle} />
  )
}

export function Problem({ children }: { children: string | null }) {
  return children && <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{children}</p>
}

/** Runs one change at a time and keeps its error beside the form it belongs to. */
export function useSending() {
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  async function run(change: () => Promise<string | null>): Promise<boolean> {
    if (busy) return false
    setBusy(true)
    const wrong = await change()
    setProblem(wrong)
    setBusy(false)
    return wrong === null
  }
  return { busy, problem, setProblem, run }
}

interface RowProps {
  title: ReactNode
  detail: ReactNode
  amount: string
  below?: ReactNode
  /** What the edit form holds; `close` shuts it. */
  edit: (close: () => void) => ReactNode
  removeQuestion: string
  onRemove: () => Promise<string | null>
}

/** One line that opens into its edit form. */
export function Row({ title, detail, amount, below, edit, removeQuestion, onRemove }: RowProps) {
  const [open, setOpen] = useState(false)
  const [sure, setSure] = useState(false)
  const { busy, problem, run } = useSending()
  const close = () => {
    setOpen(false)
    setSure(false)
  }
  return (
    <li className="px-4 py-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="font-medium text-gray-900">{title}</div>
          <div className="text-sm text-gray-500">{detail}</div>
        </div>
        <div className="shrink-0 text-right">
          <div className="font-semibold tabular-nums text-gray-900">{amount}</div>
          <button type="button" onClick={open ? close : () => setOpen(true)} aria-expanded={open}
            className="-mr-2 px-2 py-1 text-sm font-medium text-green-700">
            {open ? 'Close' : 'Change'}
          </button>
        </div>
      </div>
      {below}
      {open && (
        <div className="mt-3 space-y-3 rounded-lg bg-gray-50 p-3">
          {edit(close)}
          <Problem>{problem}</Problem>
          {sure ? (
            <div className="flex flex-wrap items-center gap-3 text-sm">
              <span className="text-gray-700">{removeQuestion}</span>
              <button type="button" disabled={busy} onClick={() => void run(onRemove)} className="py-1 font-medium text-red-700">Yes, remove</button>
              <button type="button" onClick={() => setSure(false)} className="py-1 font-medium text-gray-600">No</button>
            </div>
          ) : (
            <button type="button" onClick={() => setSure(true)} className="py-1 text-sm font-medium text-red-700">Remove</button>
          )}
        </div>
      )}
    </li>
  )
}
