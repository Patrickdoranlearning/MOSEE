'use client'

import { useMemo, type ReactNode } from 'react'
import Link from 'next/link'
import { useSession } from 'next-auth/react'
import { FilterBar } from '@/components/FilterBar'
import { Pager } from '@/components/ListControls'
import { StockRowCard } from '@/components/StockRowCard'
import { StockTable } from '@/components/StockTable'
import { loadMyPicks, useMyPicks } from '@/lib/use-my-picks'
import { applyFilters } from '@/lib/stock-filters'
import { toTickerEntries } from '@/lib/stock-list'
import { useStockList } from '@/lib/use-stock-list'
import { useStockView } from '@/lib/use-stock-view'

const SIGN_IN = `/login?callbackUrl=${encodeURIComponent('/picks?mine=1')}`
const link = 'font-medium text-blue-600 hover:text-blue-700'

/** The stocks this person starred. */
export function MyPicks({ query }: { query: string }) {
  const { status } = useSession()
  const { tickers, failed, signedOut } = useMyPicks()

  if (status === 'unauthenticated' || signedOut) {
    return <Note><Link href={SIGN_IN} className={link}>Sign in</Link> to keep your own list of stocks.</Note>
  }
  if (failed) {
    return <Note>Your picks did not load. <button type="button" onClick={() => void loadMyPicks()} className={link}>Try again</button></Note>
  }
  if (!tickers) return <Note>Loading your picks…</Note>
  if (tickers.size === 0) return <Note>No picks yet. Tap the star beside any stock to add it here.</Note>
  return <Starred tickers={tickers} query={query} />
}

function Note({ children }: { children: ReactNode }) {
  return <p role="status" className="rounded-xl border border-gray-100 bg-white p-12 text-center text-sm text-gray-500 shadow-sm">{children}</p>
}

function Starred({ tickers, query }: { tickers: ReadonlySet<string>; query: string }) {
  const { list, failed } = useStockList()
  const { stocks, unrated } = useMemo(() => {
    const stocks = (list?.analysed ?? []).filter(stock => tickers.has(stock.ticker.toUpperCase()))
    const rated = new Set(stocks.map(stock => stock.ticker.toUpperCase()))
    const waiting = new Map((list?.pending ?? []).map(stock => [stock.ticker.toUpperCase(), stock]))
    // Includes a stock MOSEE no longer holds, so that its star can still be removed.
    const unrated = list ? [...tickers].filter(ticker => !rated.has(ticker)) : []
    const unknown = { company_name: null, industry: null, country: null, cap_size: null }
    const pending = unrated.map(ticker => waiting.get(ticker) ?? { ticker, ...unknown })
    return { stocks, unrated: toTickerEntries({ analysed: [], pending }) }
  }, [list, tickers])
  const view = useStockView({ stocks, ready: list !== null, query, defaultSort: 'verdict' })
  const unratedShown = useMemo(() => applyFilters(unrated, view.filters).matches, [unrated, view.filters])

  return (
    <div>
      {(!list || stocks.length > 0 || view.filtered) && <FilterBar view={view} stocks={stocks} total={tickers.size} failed={failed} />}
      {stocks.length > 0 && (
        <div className="mt-4 bg-white rounded-xl shadow-sm border border-gray-100 overflow-hidden">
          <StockTable view={view} />
        </div>
      )}
      <Pager view={view} />
      {unratedShown.length > 0 && (
        <section className="mt-8">
          <h2 className="mb-3 text-base font-bold text-gray-900">Not analysed yet ({unratedShown.length})</h2>
          <div className="divide-y divide-gray-200 overflow-hidden rounded-xl border border-gray-100 bg-white shadow-sm">
            {unratedShown.map(stock => (
              <StockRowCard key={stock.ticker} stock={stock} figures={[]} />
            ))}
          </div>
        </section>
      )}
    </div>
  )
}
