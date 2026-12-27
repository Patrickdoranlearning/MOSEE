import Link from 'next/link'
import { formatCurrency, type QualityGrade, type Verdict } from '@/types/mosee'
import { PickButton } from './PickButton'
import { QualityBadge } from './QualityBadge'
import { VerdictBadge } from './VerdictBadge'

export interface RowFigure {
  label: string
  value: string
  className?: string
}

interface StockRowCardProps {
  stock: {
    ticker: string
    company_name: string | null
    current_price: number | null
    verdict: Verdict | null
    quality_grade: QualityGrade | null
  }
  figures: RowFigure[]
}

/** One stock in a list on a phone, where the desktop tables do not fit. */
export function StockRowCard({ stock, figures }: StockRowCardProps) {
  return (
    <div className="flex items-center">
      <Link href={`/stock/${encodeURIComponent(stock.ticker)}`} prefetch={false} className="block min-w-0 flex-1 py-3 pl-4 active:bg-gray-50">
        <div className="flex items-start gap-3">
          {stock.quality_grade ? (
            <QualityBadge grade={stock.quality_grade} />
          ) : (
            <span className="inline-flex w-8 h-8 shrink-0 items-center justify-center rounded-lg bg-gray-100 text-gray-400">–</span>
          )}
          <div className="min-w-0 flex-1">
            <div className="flex items-baseline justify-between gap-2">
              <span className="font-semibold text-gray-900 truncate">
                {stock.company_name || stock.ticker}
              </span>
              <span className="font-semibold text-gray-900 shrink-0">
                {stock.current_price != null ? formatCurrency(stock.current_price) : ''}
              </span>
            </div>
            <div className="mt-0.5 flex items-center justify-between gap-2">
              <span className="text-sm text-gray-500 truncate">{stock.ticker}</span>
              {stock.verdict ? (
                <VerdictBadge verdict={stock.verdict} size="sm" />
              ) : (
                <span className="rounded-full bg-gray-100 px-2 py-0.5 text-xs font-medium text-gray-500">Not analysed</span>
              )}
            </div>
            {figures.length > 0 && (
              <dl className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm">
                {figures.map(figure => (
                  <div key={figure.label} className="flex gap-1">
                    <dt className="text-gray-500">{figure.label}</dt>
                    <dd className={figure.className ?? 'text-gray-900'}>{figure.value}</dd>
                  </div>
                ))}
              </dl>
            )}
          </div>
        </div>
      </Link>
      <PickButton ticker={stock.ticker} className="mx-1" />
    </div>
  )
}
