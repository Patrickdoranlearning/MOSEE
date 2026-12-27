'use client'

import type { StockRow } from '@/types/mosee'
import { useStockList } from '@/lib/use-stock-list'
import { useStockView } from '@/lib/use-stock-view'
import { FilterBar } from '@/components/FilterBar'
import { Pager, WithQuery } from '@/components/ListControls'
import { StockTable } from '@/components/StockTable'

interface PicksFilterProps {
  /** Shown until the full list arrives. */
  firstStocks: StockRow[]
  total: number
}

export function PicksFilter(props: PicksFilterProps) {
  return <WithQuery>{query => <Picks {...props} query={query} />}</WithQuery>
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
