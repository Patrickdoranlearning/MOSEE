'use client'

import Link from 'next/link'
import type { StockRow } from '@/types/mosee'
import { useStockList } from '@/lib/use-stock-list'
import { useStockView } from '@/lib/use-stock-view'
import { FilterBar } from '@/components/FilterBar'
import { Pager, WithQuery } from '@/components/ListControls'
import { StockTable } from '@/components/StockTable'
import { MyPicks } from './MyPicks'

interface PicksFilterProps {
  /** Shown until the full list arrives. */
  firstStocks: StockRow[]
  total: number
}

export function PicksFilter(props: PicksFilterProps) {
  return (
    <WithQuery>
      {query => {
        const mine = new URLSearchParams(query).get('mine') === '1'
        return (
          <>
            <nav aria-label="Which picks" className="mb-4 inline-flex rounded-lg border border-gray-200 bg-white p-1 text-sm font-medium">
              <Tab href="/picks" current={!mine}>All picks</Tab>
              <Tab href="/picks?mine=1" current={mine}>My picks</Tab>
            </nav>
            {mine ? <MyPicks query={query} /> : <Picks {...props} query={query} />}
          </>
        )
      }}
    </WithQuery>
  )
}

function Tab({ href, current, children }: { href: string; current: boolean; children: string }) {
  return (
    <Link
      href={href}
      scroll={false}
      aria-current={current ? 'page' : undefined}
      className="rounded-md px-4 py-2 text-gray-600 hover:text-gray-900 aria-[current=page]:bg-gray-900 aria-[current=page]:text-white"
    >
      {children}
    </Link>
  )
}

function Picks({ firstStocks, total, query }: PicksFilterProps & { query: string }) {
  const { list, failed } = useStockList()
  const stocks = list?.analysed ?? firstStocks
  const view = useStockView({ stocks, ready: list !== null, query, defaultSort: 'verdict' })

  return (
    <div>
      <FilterBar view={view} stocks={stocks} total={total} failed={failed} />
      <div className="mt-4 bg-white rounded-xl shadow-sm border border-gray-100 overflow-hidden">
        <StockTable view={view} />
      </div>
      <Pager view={view} />
    </div>
  )
}
