import Link from 'next/link'
import { NearPick, formatCurrency } from '@/types/mosee'
import { QualityBadge } from './QualityBadge'

/** Good companies with full data that pass every check except price. */
export function NearPicks({ stocks, hasBuys }: { stocks: NearPick[]; hasBuys: boolean }) {
  if (stocks.length === 0) return null

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
      <h2 className="text-xl font-bold text-gray-900">Closest to a buy</h2>
      <p className="text-sm text-gray-500 mt-1 mb-5">
        {!hasBuys && 'No stock passes every check today. '}
        These good companies fail on price alone.
      </p>
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {stocks.map((stock, i) => (
          <Link
            key={stock.ticker}
            href={`/stock/${stock.ticker}`}
            className="block bg-white rounded-xl shadow-sm border border-gray-100 p-5 hover:shadow-lg hover:border-blue-200 transition-all"
          >
            <div className="flex items-start justify-between gap-3 mb-4">
              <div className="min-w-0">
                <h3 className="text-lg font-bold text-gray-900 truncate">
                  {i + 1}. {stock.company_name || stock.ticker}
                </h3>
                <p className="text-sm text-gray-500 truncate">
                  {stock.ticker}{stock.industry && ` · ${stock.industry}`}
                </p>
              </div>
              <QualityBadge grade={stock.quality_grade} score={stock.quality_score} showScore />
            </div>
            <div className="grid grid-cols-3 gap-3 text-sm">
              <div>
                <p className="text-gray-500 text-xs">Price now</p>
                <p className="font-semibold text-gray-900">{formatCurrency(stock.current_price)}</p>
              </div>
              <div>
                <p className="text-gray-500 text-xs">Buy below</p>
                <p className="font-semibold text-green-600">{formatCurrency(stock.buy_below_price)}</p>
              </div>
              <div>
                <p className="text-gray-500 text-xs">Needs to fall</p>
                <p className="font-semibold text-orange-600">
                  {Math.round((1 - stock.buy_below_price / stock.current_price) * 100)}%
                </p>
              </div>
            </div>
          </Link>
        ))}
      </div>
    </div>
  )
}
