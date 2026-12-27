'use client'

import { useState, type ReactNode } from 'react'

interface FilterPanelProps {
  /** Off until every stock has arrived: filtering a part of the list would mislead. */
  ready: boolean
  active?: boolean
  children: ReactNode
}

/** Filters: always open on a computer, behind a button on a phone. */
export function FilterPanel({ ready, active = false, children }: FilterPanelProps) {
  const [open, setOpen] = useState(false)
  return (
    <div>
      <button
        type="button"
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        className="md:hidden flex w-full items-center justify-between rounded-lg border border-gray-300 bg-white px-4 py-3 text-sm font-medium text-gray-700"
      >
        <span>
          Filters
          {active && <span className="ml-2 rounded-full bg-blue-100 px-2 py-0.5 text-xs text-blue-700">On</span>}
        </span>
        <span aria-hidden="true">{open ? '▲' : '▼'}</span>
      </button>
      <fieldset disabled={!ready} className={`${open ? 'mt-3' : 'hidden'} md:mt-0 md:block min-w-0 disabled:opacity-60`}>
        {children}
      </fieldset>
    </div>
  )
}

interface MobileSortProps<Field extends string> {
  options: [Field, string][]
  field: Field
  direction: 'asc' | 'desc'
  onSort: (field: Field) => void
  disabled?: boolean
}

/** The table headings' job on a phone. Choosing the current field again is the arrow's job. */
export function MobileSort<Field extends string>({ options, field, direction, onSort, disabled }: MobileSortProps<Field>) {
  return (
    <div className="md:hidden flex items-center gap-2 border-b border-gray-200 bg-gray-50 px-4 py-2">
      <label className="flex flex-1 items-center gap-2 text-sm text-gray-500">
        Sort
        <select
          value={field}
          disabled={disabled}
          onChange={event => onSort(event.target.value as Field)}
          className="flex-1 rounded-lg border border-gray-300 bg-white px-2 py-1.5 text-gray-900"
        >
          {options.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
      </label>
      <button
        type="button"
        disabled={disabled}
        onClick={() => onSort(field)}
        aria-label={direction === 'asc' ? 'Lowest first. Switch to highest first' : 'Highest first. Switch to lowest first'}
        className="h-10 w-10 rounded-lg border border-gray-300 bg-white text-gray-700"
      >
        {direction === 'asc' ? '↑' : '↓'}
      </button>
    </div>
  )
}

interface ListStatusProps {
  total: number
  ready: boolean
  failed: boolean
  onRetry: () => void
}

/** Shown while the full list is on its way, and whenever it could not be fetched. */
export function ListStatus({ total, ready, failed, onRetry }: ListStatusProps) {
  if (failed) {
    return (
      <p role="alert" className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
        {ready
          ? 'The list could not be refreshed, so these figures may be out of date.'
          : 'The full list did not load, so only the first stocks are shown.'}{' '}
        <button type="button" onClick={onRetry} className="font-semibold underline">Try again</button>
      </p>
    )
  }
  if (ready) return null
  return <p role="status" className="text-sm text-gray-500">Loading all {total.toLocaleString('en-US')} stocks…</p>
}
