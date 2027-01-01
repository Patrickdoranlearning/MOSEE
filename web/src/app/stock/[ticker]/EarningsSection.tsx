'use client'

import { useState } from 'react'
import { EarningsChart, EarningsKeyMetrics } from '@/components/EarningsChart'
import { formatCurrency, formatPercent, StockAnalysis } from '@/types/mosee'

interface EarningsSectionProps {
  stock: StockAnalysis
}

interface EarningsDataPoint {
  year: number
  net_income: number
  conservative?: number
  optimistic?: number
}

export function EarningsSection({ stock }: EarningsSectionProps) {
  const [showChart, setShowChart] = useState(true)
  const metrics = stock.all_metrics || {}

  // Extract earnings data from all_metrics
  const historicalEarnings: EarningsDataPoint[] = (metrics.historical_earnings as EarningsDataPoint[]) || []
  const padProjections: EarningsDataPoint[] = (metrics.pad_projections as EarningsDataPoint[]) || []
  const dcfProjections: EarningsDataPoint[] = (metrics.dcf_projections as EarningsDataPoint[]) || []
  const hasBasis = 'normal_earnings' in metrics
  const earningsBase = (hasBasis ? metrics.normal_earnings : metrics.net_income_average) as number | null
  const comparisons = [
    ['Common earnings', metrics.normal_earnings, metrics.latest_common_income, formatCurrency],
    ['EPS', metrics.eps, metrics.latest_eps, formatCurrency],
    ['ROE', hasBasis ? metrics.normal_roe : metrics.roe, metrics.latest_roe, formatPercent],
    ['Earnings yield', hasBasis ? metrics.normal_earnings_yield : metrics.earnings_yield, metrics.latest_earnings_yield, formatPercent],
    ['Owner earnings per share', metrics.owner_earnings_per_share, metrics.latest_owner_earnings_per_share, formatCurrency],
  ] as const
  const growthRate = (metrics.net_income_growth_rate as number) || 0

  const latestEarnings = hasBasis ? metrics.latest_common_income as number | null
    : historicalEarnings.at(-1)?.net_income ?? null

  // Show the engine's own totals; recomputing here let the discount rate drift.
  const basis = metrics.valuation_basis as {
    pad?: { total_present_value?: number | null } | null
    dcf?: { total_present_value?: number | null } | null
    book_value?: { latest?: { book_value?: number | null } | null } | null
  } | null | undefined
  const padValue = basis?.pad?.total_present_value ?? null
  const dcfValue = basis?.dcf?.total_present_value ?? null
  const bookValue = basis?.book_value?.latest?.book_value ?? null

  // If no earnings data available, show placeholder
  if (historicalEarnings.length === 0 && padProjections.length === 0) {
    return (
      <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
        <h2 className="text-xl font-bold text-gray-900 mb-4">Earnings & Valuation</h2>
        <div className="text-center py-8 text-gray-500">
          <p>Earnings data not available for this stock.</p>
          <p className="text-sm mt-2">Run a new analysis to generate earnings projections.</p>
        </div>
      </div>
    )
  }

  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
      <div className="flex items-center justify-between mb-6">
        <h2 className="text-xl font-bold text-gray-900">Earnings & Valuation</h2>
        <div className="flex items-center gap-2">
          <button
            onClick={() => setShowChart(true)}
            className={`px-3 py-1 rounded-lg text-sm font-medium transition-colors ${
              showChart
                ? 'bg-blue-100 text-blue-700'
                : 'text-gray-500 hover:bg-gray-100'
            }`}
          >
            Chart
          </button>
          <button
            onClick={() => setShowChart(false)}
            className={`px-3 py-1 rounded-lg text-sm font-medium transition-colors ${
              !showChart
                ? 'bg-blue-100 text-blue-700'
                : 'text-gray-500 hover:bg-gray-100'
            }`}
          >
            Summary
          </button>
        </div>
      </div>

      <table className="w-full text-sm text-right mb-6">
        <thead><tr>
          <th className="text-left">USD</th><th>{hasBasis ? 'Normal' : 'Model'}</th><th>Latest</th>
        </tr></thead>
        <tbody>
          {comparisons.map(([label, normal, latest, format]) => (
            <tr key={label}>
              <th scope="row" className="text-left font-normal">{label}</th>
              <td>{format(typeof normal === 'number' ? normal : null)}</td>
              <td>{format(typeof latest === 'number' ? latest : null)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {metrics.profit_from_eps === true && (
        <p className="-mt-4 mb-6 text-sm text-amber-700">
          Latest profit is worked out from earnings per share. The full accounts are not out yet.
        </p>
      )}
      {showChart ? (
        <EarningsChart
          historicalEarnings={historicalEarnings}
          padProjections={padProjections}
          dcfProjections={dcfProjections}
          earningsBase={earningsBase}
          growthRate={growthRate}
        />
      ) : (
        <EarningsKeyMetrics
          earningsBase={earningsBase}
          growthRate={growthRate}
          latestEarnings={latestEarnings}
          padValue={padValue}
          dcfValue={dcfValue}
          bookValue={bookValue}
          marketCap={stock.market_cap || 0}
        />
      )}

      {/* Additional Metrics Row */}
      <div className="grid grid-cols-2 gap-4 mt-6 pt-6 border-t border-gray-100">
        <div className="text-center">
          <div className="text-xs text-gray-500 uppercase tracking-wide">P/E on an average year</div>
          <div className="text-lg font-semibold text-gray-900">
            {metrics.pe_ratio && typeof metrics.pe_ratio === 'number'
              ? metrics.pe_ratio.toFixed(1)
              : 'N/A'}
          </div>
        </div>
        <div className="text-center">
          <div className="text-xs text-gray-500 uppercase tracking-wide">Growth Rate</div>
          <div className="text-lg font-semibold text-gray-900">
            {growthRate
              ? `${(growthRate * 100).toFixed(1)}%`
              : 'N/A'}
          </div>
        </div>
      </div>
    </div>
  )
}
