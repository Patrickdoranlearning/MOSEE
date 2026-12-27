import Link from 'next/link'
import { bestReturns, hundredBecomes, MINIMUM_GRADE, MINIMUM_RETURN, type BestReturn } from '@/lib/best-returns'
import { isMoseeWarned, type StockRow } from '@/types/mosee'
import { QualityBadge } from './QualityBadge'
import { VerdictBadge } from './VerdictBadge'

const MINIMUM = MINIMUM_RETURN * 100
const ALL = `/stocks?returns=${MINIMUM}`

/** Stocks that could return the minimum or more a year: proven first, then what is still to prove. */
export function BestReturns({ stocks }: { stocks: StockRow[] }) {
  const { proven, unproven } = bestReturns(stocks)
  if (proven.length === 0 && unproven.length === 0) return null

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
      <Heading title="Best 5-year return" href={`${ALL}&grade=${MINIMUM_GRADE}`} />
      <p className="text-sm text-gray-500 mt-1 mb-5">
        {proven.length === 0 && `No stock at ${MINIMUM}% a year and grade ${MINIMUM_GRADE} or better passes every check today. `}
        Grade {MINIMUM_GRADE} or better, and {MINIMUM}% a year or more if the price reaches MOSEE&apos;s middle value
        in 5 years, dividends included.
        An estimate, not a promise.
      </p>
      <Cards items={proven} />

      {unproven.length > 0 && (
        <section className="mt-8">
          <Heading title="Not proven yet" href={`${ALL}&held=1`} small />
          <p className="text-sm text-gray-500 mt-1 mb-5">
            These show {MINIMUM}% a year or more, but do not rely on it until the checks named on each are settled.
          </p>
          <Cards items={unproven} />
        </section>
      )}
    </div>
  )
}

function Heading({ title, href, small = false }: { title: string; href: string; small?: boolean }) {
  const Tag = small ? 'h3' : 'h2'
  return (
    <div className="flex items-baseline justify-between gap-3">
      <Tag className={`${small ? 'text-base' : 'text-xl'} font-bold text-gray-900`}>{title}</Tag>
      <Link href={href} aria-label={`See all: ${title}`} className="text-sm font-medium text-blue-600 hover:text-blue-800">See all</Link>
    </div>
  )
}

function Cards({ items }: { items: BestReturn[] }) {
  if (items.length === 0) return null
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
      {items.map(({ stock, doubts }) => {
        // Green is for a return that passed the checks, on a stock whose rating carries no warning.
        const trusted = doubts.length === 0 && !isMoseeWarned(stock.verdict, stock.quality_grade)
        return (
          <Link
            key={stock.ticker}
            href={`/stock/${stock.ticker}`}
            className="block bg-white rounded-xl shadow-sm border border-gray-100 p-5 hover:shadow-lg hover:border-blue-200 transition-all"
          >
            <div className="flex items-start justify-between gap-3 mb-4">
              <div className="min-w-0">
                <h4 className="text-lg font-bold text-gray-900 truncate">{stock.company_name || stock.ticker}</h4>
                <p className="text-sm text-gray-500 truncate">
                  {stock.ticker}{stock.industry && ` · ${stock.industry}`}
                </p>
              </div>
              <QualityBadge grade={stock.quality_grade} score={stock.quality_score} showScore />
            </div>
            <div className="grid grid-cols-3 gap-3 text-sm">
              <div>
                <p className="text-gray-500 text-xs">Return a year</p>
                <p className={`font-semibold ${trusted ? 'text-green-600' : 'text-gray-900'}`}>
                  {(stock.implied_annual_return * 100).toFixed(0)}%
                </p>
              </div>
              <div>
                <p className="text-gray-500 text-xs">100 becomes</p>
                <p className="font-semibold text-gray-900">{hundredBecomes(stock.implied_annual_return)}</p>
              </div>
              <div>
                <p className="text-gray-500 text-xs mb-0.5">Rating</p>
                <VerdictBadge verdict={stock.verdict} size="sm" />
              </div>
            </div>
            {doubts.length > 0 && (
              <p className="mt-3 text-sm text-orange-700">To settle: {doubts.join(', ')}</p>
            )}
          </Link>
        )
      })}
    </div>
  )
}
