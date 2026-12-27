'use client'

import Link from 'next/link'
import { TopPick, formatCurrency, formatMosee, formatMoS, belowCautious, moseeColor, moseeMeaning } from '@/types/mosee'
import { VerdictBadge } from './VerdictBadge'
import { QualityBadge } from './QualityBadge'

interface FeaturedStockCardProps {
  stock: TopPick
  rank: number
}

export function FeaturedStockCard({ stock, rank }: FeaturedStockCardProps) {
  return (
    <Link href={`/stock/${stock.ticker}`} className="block">
      <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5 hover:shadow-lg transition-all hover:border-blue-200 relative">
        {/* Rank badge */}
        <div className="absolute -top-2 -left-2 w-7 h-7 bg-gray-900 text-white rounded-full flex items-center justify-center text-xs font-bold">
          #{rank}
        </div>

        {/* Header */}
        <div className="flex items-start justify-between mb-3">
          <div>
            <h3 className="text-xl font-bold text-gray-900">{stock.ticker}</h3>
            <p className="text-sm text-gray-500 truncate max-w-[200px]">
              {stock.company_name || stock.ticker}
            </p>
          </div>
          <QualityBadge grade={stock.quality_grade} score={stock.quality_score} showScore />
        </div>

        {/* Verdict */}
        <div className="mb-4">
          <VerdictBadge verdict={stock.verdict} size="md" />
        </div>

        {/* MOSEE Score */}
        <div className="mb-4 p-3 rounded-lg bg-gray-50">
          <div className="flex items-center justify-between">
            <span className="text-xs text-gray-500 uppercase tracking-wide font-medium">MOSEE Score</span>
            <span className={`text-2xl font-bold ${moseeColor(stock.mosee_score, stock.verdict, stock.quality_grade)}`}>
              {formatMosee(stock.mosee_score)}
            </span>
          </div>
          {stock.mosee_score != null && <p className="mt-1 text-xs text-gray-500">{moseeMeaning(stock.mosee_score)}</p>}
        </div>

        {/* Price and metrics */}
        <div className="grid grid-cols-2 gap-3 text-sm mb-3">
          <div>
            <p className="text-gray-500 text-xs">Current Price</p>
            <p className="font-semibold text-gray-900">{formatCurrency(stock.current_price)}</p>
          </div>
          <div>
            <p className="text-gray-500 text-xs">Buy Below</p>
            <p className="font-semibold text-green-600">
              {stock.buy_below_price ? formatCurrency(stock.buy_below_price) : '—'}
            </p>
          </div>
          <div>
            <p className="text-gray-500 text-xs">Margin of Safety</p>
            <p className={`font-semibold ${belowCautious(stock.margin_of_safety) ? 'text-green-600' : 'text-orange-500'}`}>
              {formatMoS(stock.margin_of_safety)}
            </p>
          </div>
          <div>
            <p className="text-gray-500 text-xs">Industry</p>
            <p className="font-medium text-gray-700 truncate">{stock.industry || 'N/A'}</p>
          </div>
        </div>

        {/* Top strength */}
        {stock.strengths && stock.strengths.length > 0 && (
          <div className="pt-3 border-t border-gray-100">
            <p className="text-xs text-green-700 bg-green-50 px-2 py-1.5 rounded-md truncate">
              {stock.strengths[0]}
            </p>
          </div>
        )}
      </div>
    </Link>
  )
}
