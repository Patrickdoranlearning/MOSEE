import { getAnalysisStats, getStockList } from '@/lib/db'
import { pageError } from '@/lib/page-error'
import { FIRST_ROWS } from '@/lib/stock-list'
import { ScreenerClient } from './ScreenerClient'
import { compareValuation, type StockRow } from '@/types/mosee'

// A visit after this many seconds rebuilds the page. The daily refresh workflow opens the
// list pages when it finishes, so the first visitor does not get the previous day's page.
export const revalidate = 300

export const metadata = {
  title: 'Screener - MOSEE',
  description: 'Filter analyzed stocks by MOSEE metrics. Find "Doublers" priced to return 100% over 5 years.',
}

export default async function ScreenerPage() {
  let rows: StockRow[] = []
  let stats: Awaited<ReturnType<typeof getAnalysisStats>> = null
  let error: string | null = null

  try {
    const [screenerRows, analysisStats] = await Promise.all([
      getStockList(),
      getAnalysisStats(),
    ])
    // The order the screener opens with.
    rows = screenerRows.sort((a, b) => compareValuation(a.implied_annual_return, b.implied_annual_return, 'desc'))
    stats = analysisStats
  } catch (e) {
    error = pageError(e)
  }

  return (
    <div className="min-h-screen">
      {/* Header */}
      <div className="bg-white border-b border-gray-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
          <h1 className="text-3xl font-bold text-gray-900">Screener</h1>
          <p className="text-gray-500 mt-1">
            Filter analyzed stocks by your metrics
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
        </div>
      </div>

      {/* Error */}
      {error && (
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 mt-4">
          <div className="bg-red-50 border border-red-200 rounded-lg p-4">
            <p className="text-red-800 font-medium">Unable to load screener data</p>
            <p className="text-red-600 text-sm mt-1">{error}</p>
          </div>
        </div>
      )}

      {/* Screener filters + table */}
      {!error && <ScreenerClient firstStocks={rows.slice(0, FIRST_ROWS)} total={rows.length} />}
    </div>
  )
}
