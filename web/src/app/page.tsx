import { getTopPicks, getAnalysisStats, getStockListings } from '@/lib/db'
import { HeroSearch } from '@/components/HeroSearch'
import { TopPicksShowcase } from '@/components/TopPicksShowcase'
import { MarketPulse } from '@/components/MarketPulse'
import { StockDashboard } from '@/components/StockDashboard'

export const revalidate = 3600

export default async function Home() {
  let summaries: Awaited<ReturnType<typeof getStockListings>> = []
  let topPicks: Awaited<ReturnType<typeof getTopPicks>> = []
  let stats: Awaited<ReturnType<typeof getAnalysisStats>> = null
  let dbError: string | null = null

  try {
    ;[summaries, topPicks, stats] = await Promise.all([
      getStockListings(),
      getTopPicks(10),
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

      {/* 3. Market Pulse */}
      <MarketPulse analyses={summaries} />

      {/* 4. All Stocks Dashboard */}
      <StockDashboard stocks={summaries} />
    </div>
  )
}
