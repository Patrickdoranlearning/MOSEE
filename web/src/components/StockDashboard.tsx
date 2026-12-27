'use client'

import { useState } from 'react'
import type { StockRow } from '@/types/mosee'
import { useStockList } from '@/lib/use-stock-list'
import { useStockView } from '@/lib/use-stock-view'
import { FilterBar } from './FilterBar'
import { NoStocks, Pager, pageRows, WithQuery } from './ListControls'
import { StockTable } from './StockTable'
import { StockCard } from './StockCard'

const PAGE_SIZES = [25, 50, 100]
const VIEWS = [
  { mode: 'table', label: 'Table view', icon: 'M4 6h16M4 10h16M4 14h16M4 18h16' },
  { mode: 'cards', label: 'Card view', icon: 'M4 6a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2H6a2 2 0 01-2-2V6zM14 6a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2h-2a2 2 0 01-2-2V6zM4 16a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2H6a2 2 0 01-2-2v-2zM14 16a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2h-2a2 2 0 01-2-2v-2z' },
] as const

interface StockDashboardProps {
  /** Shown until the full list arrives. */
  firstStocks: StockRow[]
  total: number
}

export function StockDashboard(props: StockDashboardProps) {
  return <WithQuery>{query => <Dashboard {...props} query={query} />}</WithQuery>
}

function Dashboard({ firstStocks, total, query }: StockDashboardProps & { query: string }) {
  const { list, failed } = useStockList()
  const stocks = list?.analysed ?? firstStocks
  const view = useStockView({ stocks, ready: list !== null, query, defaultSort: 'verdict', pageSizes: PAGE_SIZES })
  const [mode, setMode] = useState<'table' | 'cards'>('table')
  const rows = pageRows(view)

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
      <div className="mb-4 flex items-center justify-between">
        <h2 className="text-xl font-bold text-gray-900">All Stocks</h2>
        <div className="hidden md:flex items-center bg-gray-100 rounded-lg p-0.5">
          {VIEWS.map(({ mode: option, label, icon }) => (
            <button
              key={option}
              type="button"
              onClick={() => setMode(option)}
              aria-pressed={mode === option}
              title={label}
              className={`p-1.5 rounded-md transition-colors ${mode === option ? 'bg-white shadow-sm text-gray-900' : 'text-gray-400 hover:text-gray-600'}`}
            >
              <svg aria-hidden="true" className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d={icon} />
              </svg>
            </button>
          ))}
        </div>
      </div>

      <FilterBar view={view} stocks={stocks} total={total} failed={failed} />

      <div className="mt-4">
        {mode === 'table' || rows.length === 0 ? (
          <div className="bg-white rounded-xl shadow-sm border border-gray-100 overflow-hidden">
            {rows.length === 0 ? <NoStocks view={view} /> : <StockTable view={view} compact />}
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5 gap-4">
            {rows.map(stock => <StockCard key={stock.ticker} stock={stock} />)}
          </div>
        )}
      </div>

      <Pager view={view} />
    </div>
  )
}
