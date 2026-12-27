import { getAnalysisStats, getStockList } from '@/lib/db'
import { pendingStocks } from '@/lib/company-names'
import { pageError } from '@/lib/page-error'
import { FIRST_ROWS } from '@/lib/stock-list'
import { StockLookup } from './StockLookup'

// A visit after this many seconds rebuilds the page. The daily refresh workflow opens the
// list pages when it finishes, so the first visitor does not get the previous day's page.
export const revalidate = 300

export const metadata = {
  title: 'Stock Lookup - MOSEE',
  description: 'Browse and filter all 7,000+ stocks by verdict, industry, quality grade, and more.',
}

export default async function StocksPage() {
  let analysed: Awaited<ReturnType<typeof getStockList>> = []
  let pendingCount = 0
  let stats: Awaited<ReturnType<typeof getAnalysisStats>> = null
  let error: string | null = null

  try {
    ;[analysed, stats] = await Promise.all([getStockList(), getAnalysisStats()])
    pendingCount = pendingStocks(analysed).length
  } catch (e) {
    error = pageError(e)
  }

  const total = analysed.length + pendingCount

  return (
    <div className="min-h-screen">
      {/* Header */}
      <div className="bg-white border-b border-gray-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
          <h1 className="text-3xl font-bold text-gray-900">Stock Lookup</h1>
          <p className="text-gray-500 mt-1">
            Browse all {total.toLocaleString('en-US')} stocks
            {stats?.analysisDate && (
              <span>
                {' '}&middot; Last analyzed{' '}
                {new Date(stats.analysisDate).toLocaleDateString('en-US', {
                  year: 'numeric',
                  month: 'long',
                  day: 'numeric',
                })}
              </span>
            )}
          </p>
          <div className="flex gap-6 mt-4">
            <div className="text-center">
              <p className="text-2xl font-bold text-gray-900">{total.toLocaleString('en-US')}</p>
              <p className="text-xs text-gray-500 uppercase tracking-wide">Total Tickers</p>
            </div>
            <div className="text-center">
              <p className="text-2xl font-bold text-blue-600">{analysed.length.toLocaleString('en-US')}</p>
              <p className="text-xs text-gray-500 uppercase tracking-wide">Analyzed</p>
            </div>
            {stats && (
              <div className="text-center">
                <p className="text-2xl font-bold text-green-600">{stats.buyCount}</p>
                <p className="text-xs text-gray-500 uppercase tracking-wide">Buy Signals</p>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Error */}
      {error && (
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 mt-4">
          <div className="bg-red-50 border border-red-200 rounded-lg p-4">
            <p className="text-red-800 font-medium">Unable to load stock data</p>
            <p className="text-red-600 text-sm mt-1">{error}</p>
          </div>
        </div>
      )}

      {/* Stock Lookup with filters and pagination */}
      <StockLookup firstStocks={analysed.slice(0, FIRST_ROWS)} total={total} />
    </div>
  )
}
