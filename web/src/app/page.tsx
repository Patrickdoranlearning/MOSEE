import { getTopPicks, getNearPicks, getAnalysisStats, getStockListings } from '@/lib/db'
import { HeroSearch } from '@/components/HeroSearch'
import { TopPicksShowcase } from '@/components/TopPicksShowcase'
import { NearPicks } from '@/components/NearPicks'
import { MarketPulse } from '@/components/MarketPulse'
import { StockDashboard } from '@/components/StockDashboard'

// A visit after this many seconds rebuilds the page. The daily refresh workflow opens the
// list pages when it finishes, so the first visitor does not get the previous day's page.
export const revalidate = 300

export default async function Home() {
  let summaries: Awaited<ReturnType<typeof getStockListings>> = []
  let topPicks: Awaited<ReturnType<typeof getTopPicks>> = []
  let nearPicks: Awaited<ReturnType<typeof getNearPicks>> = []
  let stats: Awaited<ReturnType<typeof getAnalysisStats>> = null
  let dbError: string | null = null

  try {
    ;[summaries, topPicks, nearPicks, stats] = await Promise.all([
      getStockListings(),
      getTopPicks(10),
      getNearPicks(),
      getAnalysisStats(),
    ])
  } catch (e) {
    dbError = e instanceof Error ? e.message : 'Failed to connect to database'
  }

  return (
    <div className="min-h-screen">
      {/* Error banner */}
      {dbError && (
        <div className="bg-red-50 border-b border-red-200 px-4 py-3">
          <div className="max-w-7xl mx-auto">
            <p className="text-red-800 font-medium text-sm">Unable to load stock data</p>
            <p className="text-red-600 text-xs mt-0.5">{dbError}</p>
          </div>
        </div>
      )}

      {/* 1. Command Center Search */}
      <HeroSearch stocks={summaries} stats={stats} />

      {/* 2. Top Picks Showcase */}
      <TopPicksShowcase topPicks={topPicks} />
      <NearPicks stocks={nearPicks} hasBuys={topPicks.length > 0} />

      {/* 3. Market Pulse */}
      <MarketPulse analyses={summaries} />

      {/* 4. All Stocks Dashboard */}
      <StockDashboard stocks={summaries} />
    </div>
  )
}
