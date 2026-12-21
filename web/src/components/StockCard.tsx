'use client'

import Link from 'next/link'
import { TopPick, formatCurrency, formatMoS } from '@/types/mosee'
import { VerdictBadge } from './VerdictBadge'
import { QualityBadge } from './QualityBadge'

interface StockCardProps {
  stock: Omit<TopPick, 'strengths'>
}

// Helper to get color based on MOSEE score quality
function getMoseeColor(score: number | null | undefined): string {
  if (score == null || !isFinite(score)) return 'text-gray-400'
  if (score >= 0.15) return 'text-green-600'
  if (score >= 0.10) return 'text-emerald-600'
  if (score >= 0.05) return 'text-yellow-600'
  if (score > 0) return 'text-orange-500'
  return 'text-red-500'
}

export function StockCard({ stock }: StockCardProps) {
  return (
    <Link href={`/stock/${stock.ticker}`}>
      <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-4 hover:shadow-md transition-shadow cursor-pointer">
        <div className="flex items-start justify-between mb-3">
          <div>
            <h3 className="text-lg font-bold text-gray-900">{stock.ticker}</h3>
            <p className="text-sm text-gray-500 truncate max-w-[180px]">
              {stock.company_name || stock.ticker}
            </p>
          </div>
          <QualityBadge grade={stock.quality_grade} />
        </div>
        
        <div className="mb-3">
          <VerdictBadge verdict={stock.verdict} size="sm" />
        </div>
        
        {/* MOSEE Score - Key One-Look Metric */}
        <div className="mb-3 p-2 rounded-lg bg-gray-50">
          <div className="flex items-center justify-between">
            <span className="text-xs text-gray-500 uppercase tracking-wide">MOSEE Score</span>
            <span className={`text-lg font-bold ${getMoseeColor(stock.pad_mosee)}`}>
              {stock.pad_mosee != null ? stock.pad_mosee.toFixed(3) : 'N/A'}
            </span>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-2 text-sm">
          <div>
            <p className="text-gray-500">Price</p>
            <p className="font-semibold">{formatCurrency(stock.current_price)}</p>
          </div>
          <div>
            <p className="text-gray-500">Buy Below</p>
            <p className="font-semibold text-green-600">
              {stock.buy_below_price ? formatCurrency(stock.buy_below_price) : 'N/A'}
            </p>
          </div>
          <div>
            <p className="text-gray-500">MoS</p>
            <p className={`font-semibold ${stock.has_margin_of_safety ? 'text-green-600' : 'text-orange-500'}`}>
              {formatMoS(stock.margin_of_safety)}
            </p>
          </div>
          <div>
            <p className="text-gray-500">Industry</p>
            <p className="font-medium truncate">{stock.industry || 'N/A'}</p>
          </div>
        </div>
      </div>
    </Link>
  )
}
