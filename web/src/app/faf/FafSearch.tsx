'use client'

import { useState } from 'react'
import Link from 'next/link'
import { useStockSearch } from '@/lib/use-market-search'
import { useStockList } from '@/lib/use-stock-list'

/** Finds a stock MOSEE has analysed and opens its FAF card. */
export function FafSearch() {
  const [query, setQuery] = useState('')
  const { list, failed } = useStockList(query !== '')
  const wanted = query.trim()
  const { results: found, searching } = useStockSearch(list?.analysed, query)

  return (
    <div className="mt-6">
      <input
        type="search"
        enterKeyHint="search"
        autoCapitalize="off"
        autoCorrect="off"
        aria-label="Find a stock for FAF"
        placeholder="Ticker or company name"
        value={query}
        onChange={event => setQuery(event.target.value)}
        className="w-full rounded-xl border border-gray-300 bg-white px-4 py-3 text-base text-gray-900 focus:outline-none focus:ring-2 focus:ring-indigo-500"
      />
      {wanted && (
        <div className="mt-2 overflow-hidden rounded-xl border border-gray-200 bg-white">
          {found.map(stock => (
            <Link
              key={stock.ticker}
              href={`/stock/${encodeURIComponent(stock.ticker)}#faf`}
              className="flex items-center gap-3 px-4 py-3 hover:bg-gray-50"
            >
              <span className="shrink-0 font-bold text-gray-900">{stock.ticker}</span>
              <span className="truncate text-sm text-gray-600">{stock.company_name}</span>
            </Link>
          ))}
          {found.length === 0 && (
            <p className="px-4 py-3 text-sm text-gray-600">
              {failed ? 'The stock list could not be loaded.' : list && !searching ? 'MOSEE has not analysed a stock by that name.' : 'Searching...'}
            </p>
          )}
        </div>
      )}
    </div>
  )
}
