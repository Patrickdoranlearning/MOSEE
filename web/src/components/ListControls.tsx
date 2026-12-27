'use client'

import { Suspense, type ReactNode } from 'react'
import { useSearchParams } from 'next/navigation'
import type { SortField } from '@/lib/stock-sort'
import type { StockView } from '@/lib/use-stock-view'
import type { ListStock } from '@/types/mosee'

function Query({ children }: { children: (query: string) => ReactNode }) {
  return children(useSearchParams().toString())
}

/**
 * Gives a list what follows the "?" in the web address. The pages are built ahead of time,
 * when there is no address to read, so they are built with the unfiltered list.
 */
export function WithQuery({ children }: { children: (query: string) => ReactNode }) {
  return <Suspense fallback={children('')}><Query>{children}</Query></Suspense>
}

interface MobileSortProps {
  options: [SortField, string][]
  view: Pick<StockView, 'sort' | 'setSort' | 'ready'>
}

/** The table headings' job on a phone. Choosing the current field again is the arrow's job. */
export function MobileSort({ options, view: { sort: { field, direction }, setSort, ready } }: MobileSortProps) {
  const disabled = !ready
  return (
    <div className="md:hidden flex items-center gap-2 border-b border-gray-200 bg-gray-50 px-4 py-2">
      <label className="flex flex-1 items-center gap-2 text-sm text-gray-500">
        Sort
        <select
          value={field}
          disabled={disabled}
          onChange={event => setSort(event.target.value as SortField)}
          className="flex-1 rounded-lg border border-gray-300 bg-white px-2 py-1.5 text-gray-900"
        >
          {options.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
      </label>
      <button
        type="button"
        disabled={disabled}
        onClick={() => setSort(field)}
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

/** A table heading that sorts. */
export function SortHeader({ field, label, view: { sort, setSort }, className = 'px-3 py-2' }: {
  field: SortField
  label: string
  view: Pick<StockView, 'sort' | 'setSort'>
  className?: string
}) {
  const active = sort.field === field
  return (
    <th
      aria-sort={active ? (sort.direction === 'asc' ? 'ascending' : 'descending') : undefined}
      className={`${className} text-left text-xs font-medium text-gray-500 uppercase tracking-wider hover:bg-gray-100`}
    >
      <button type="button" onClick={() => setSort(field)} className="flex items-center gap-1 uppercase tracking-wider">
        {label}
        <span aria-hidden="true" className="text-gray-400">{active ? (sort.direction === 'asc' ? '↑' : '↓') : '↕'}</span>
      </button>
    </th>
  )
}

/** Page numbers and rows per page. */
export function Pager({ view }: { view: Pick<StockView, 'rows' | 'page' | 'pageSize' | 'pageSizes' | 'setPage' | 'setPageSize' | 'ready'> }) {
  const { page, pageSize, setPage, setPageSize } = view
  const count = view.rows.length
  if (!view.ready || count === 0) return null
  const last = Math.ceil(count / pageSize)
  const current = Math.min(page, last)
  const first = (current - 1) * pageSize
  const near = [1, current - 1, current, current + 1, last]
  const numbers = Array.from({ length: last }, (_, i) => i + 1).filter(n => last <= 7 || near.includes(n))
  const button = 'px-3 py-1.5 text-sm rounded-lg border transition-colors disabled:opacity-40 disabled:cursor-not-allowed'
  const plain = 'border-gray-300 bg-white hover:bg-gray-50 text-gray-700'
  return (
    <div className="mt-6 flex flex-col sm:flex-row items-center justify-between gap-4">
      <div className="flex items-center gap-2 text-sm text-gray-600">
        <label className="flex items-center gap-2">
          Show
          <select
            value={pageSize}
            onChange={event => setPageSize(Number(event.target.value))}
            className="border border-gray-300 rounded-lg px-2 py-1 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            {view.pageSizes.map(size => <option key={size} value={size}>{size}</option>)}
          </select>
          per page
        </label>
        <span className="text-gray-400 ml-2">
          {first + 1}&ndash;{Math.min(first + pageSize, count)} of {count.toLocaleString('en-US')}
        </span>
      </div>
      {last > 1 && (
        <nav aria-label="Pages" className="flex flex-wrap items-center justify-center gap-1">
          <button type="button" onClick={() => setPage(current - 1)} disabled={current === 1} className={`${button} ${plain}`}>Prev</button>
          {numbers.map((number, i) => (
            <span key={number} className="contents">
              {i > 0 && number - numbers[i - 1] > 1 && <span className="px-2 text-gray-400">...</span>}
              <button
                type="button"
                onClick={() => setPage(number)}
                aria-current={number === current ? 'page' : undefined}
                className={`${button} ${number === current ? 'bg-gray-900 text-white border-gray-900' : plain}`}
              >
                {number}
              </button>
            </span>
          ))}
          <button type="button" onClick={() => setPage(current + 1)} disabled={current === last} className={`${button} ${plain}`}>Next</button>
        </nav>
      )}
    </div>
  )
}

/** The rows of the current page. */
export function pageRows<T extends ListStock>({ rows, page, pageSize }: Pick<StockView<T>, 'rows' | 'page' | 'pageSize'>): T[] {
  const first = (Math.min(page, Math.max(1, Math.ceil(rows.length / pageSize))) - 1) * pageSize
  return rows.slice(first, first + pageSize)
}

/** In place of the table when it has no rows. */
export function NoStocks({ view }: { view: Pick<StockView, 'waiting' | 'filtered' | 'clearFilters'> }) {
  return (
    <div className="p-12 text-center text-sm text-gray-500">
      <p>{view.waiting ? 'Your filters apply once every stock has loaded.' : view.filtered ? 'No stocks match your filters.' : 'No stocks to show.'}</p>
      {view.filtered && !view.waiting && (
        <button type="button" onClick={view.clearFilters} className="mt-2 font-medium text-blue-600 hover:text-blue-700">
          Clear all filters
        </button>
      )}
    </div>
  )
}

/** Shown while the full list is on its way, and whenever it could not be fetched. */
export function ListStatus({ total, ready, failed, onRetry }: ListStatusProps) {
  if (failed) {
    return (
      <p role="alert" className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
        {ready
          ? 'The list could not be refreshed, so these figures may be out of date.'
          : 'The full list did not load, so filters and sorting are not available.'}{' '}
        <button type="button" onClick={onRetry} className="font-semibold underline">Try again</button>
      </p>
    )
  }
  if (ready) return null
  return <p role="status" className="text-sm text-gray-500">Loading all {total.toLocaleString('en-US')} stocks…</p>
}
