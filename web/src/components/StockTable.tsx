'use client'

import Link from 'next/link'
import { capSizeLabel } from '@/lib/cap-size'
import type { SortField } from '@/lib/stock-sort'
import type { StockView } from '@/lib/use-stock-view'
import { formatCurrency, formatMosee, formatMoS, belowCautious, moseeColor, type StockRow } from '@/types/mosee'
import { VerdictBadge } from './VerdictBadge'
import { QualityBadge } from './QualityBadge'
import { extraFigures } from './extra-figures'
import { MobileSort, NoStocks, pageRows, SortHeader } from './ListControls'
import { PickButton } from './PickButton'
import { StockRowCard } from './StockRowCard'

/** The current page of a list. */
export function StockTable({ view, compact = false }: { view: StockView<StockRow>; compact?: boolean }) {
  const extras = extraFigures(view.filters)
  const stocks = pageRows(view)

  const cellPad = compact ? 'px-3 py-2.5' : 'px-4 py-4'
  const headerPad = compact ? 'px-3 py-2' : 'px-4 py-3'

  const renderSortHeader = (field: SortField, label: string) => (
    <SortHeader key={field} field={field} label={label} view={view} className={headerPad} />
  )

  if (stocks.length === 0) return <NoStocks view={view} />

  return (
    <>
    <MobileSort
      options={[...[['verdict', 'Verdict'], ['quality', 'Quality'], ['mos', 'Margin of safety'], ['mosee', 'MOSEE score'], ['price', 'Price'], ['ticker', 'Ticker']] satisfies [SortField, string][], ...extras.map(({ field, label }): [SortField, string] => [field, label])]}
      view={view}
    />
    <div className="md:hidden divide-y divide-gray-200">
      {stocks.map(stock => (
        <StockRowCard
          key={stock.ticker}
          stock={stock}
          figures={[
            { label: 'MOSEE', value: formatMosee(stock.mosee_score), className: moseeColor(stock.mosee_score, stock.verdict, stock.quality_grade) },
            { label: 'Buy below', value: stock.buy_below_price ? formatCurrency(stock.buy_below_price) : '—', className: 'font-medium text-green-600' },
            { label: 'MoS', value: formatMoS(stock.margin_of_safety), className: belowCautious(stock.margin_of_safety) ? 'font-medium text-green-600' : 'text-orange-500' },
            ...extras.map(({ label, text, className }) => ({ label, value: text(stock), className: className?.(stock) })),
          ]}
        />
      ))}
    </div>
    <div className="hidden md:block overflow-x-auto">
      <table className="min-w-full divide-y divide-gray-200">
        <thead className="bg-gray-50">
          <tr>
            {renderSortHeader('ticker', 'Ticker')}
            {renderSortHeader('verdict', 'Verdict')}
            {renderSortHeader('quality', 'Quality')}
            {renderSortHeader('price', 'Price')}
            <th className={`${headerPad} text-left text-xs font-medium text-gray-500 uppercase tracking-wider`}>
              Buy Below
            </th>
            {renderSortHeader('mosee', 'MOSEE')}
            {renderSortHeader('mos', 'MoS')}
            {extras.map(({ field, label }) => renderSortHeader(field, label))}
            {renderSortHeader('industry', 'Industry')}
            {renderSortHeader('cap_size', 'Cap Size')}
            <th className={`${headerPad} text-left text-xs font-medium text-gray-500 uppercase tracking-wider`}>
              Report
            </th>
          </tr>
        </thead>
        <tbody className="bg-white divide-y divide-gray-200">
          {stocks.map((stock) => {
            return (
              <tr key={stock.ticker} className="hover:bg-gray-50 cursor-pointer">
                <td className={`${cellPad} whitespace-nowrap`}>
                  <div className="flex items-center gap-2">
                    <PickButton ticker={stock.ticker} />
                    <Link prefetch={false} href={`/stock/${encodeURIComponent(stock.ticker)}`} className="block">
                      <div className="font-medium text-gray-900">{stock.ticker}</div>
                      <div className="text-sm text-gray-500 max-w-[150px] truncate">
                        {stock.company_name}
                      </div>
                    </Link>
                  </div>
                </td>
                <td className={`${cellPad} whitespace-nowrap`}>
                  <Link prefetch={false} href={`/stock/${encodeURIComponent(stock.ticker)}`}>
                    <VerdictBadge verdict={stock.verdict} size="sm" />
                  </Link>
                </td>
                <td className={`${cellPad} whitespace-nowrap`}>
                  <Link prefetch={false} href={`/stock/${encodeURIComponent(stock.ticker)}`}>
                    <QualityBadge grade={stock.quality_grade} />
                  </Link>
                </td>
                <td className={`${cellPad} whitespace-nowrap text-sm`}>
                  <Link prefetch={false} href={`/stock/${encodeURIComponent(stock.ticker)}`} className="block">
                    {formatCurrency(stock.current_price)}
                  </Link>
                </td>
                <td className={`${cellPad} whitespace-nowrap text-sm text-green-600 font-medium`}>
                  <Link prefetch={false} href={`/stock/${encodeURIComponent(stock.ticker)}`} className="block">
                    {stock.buy_below_price ? formatCurrency(stock.buy_below_price) : '—'}
                  </Link>
                </td>
                <td className={`${cellPad} whitespace-nowrap text-sm`}>
                  <Link prefetch={false} href={`/stock/${encodeURIComponent(stock.ticker)}`} className="block">
                    <span className={moseeColor(stock.mosee_score, stock.verdict, stock.quality_grade)}>
                      {formatMosee(stock.mosee_score)}
                    </span>
                  </Link>
                </td>
                <td className={`${cellPad} whitespace-nowrap text-sm`}>
                  <Link prefetch={false} href={`/stock/${encodeURIComponent(stock.ticker)}`} className="block">
                    <span className={belowCautious(stock.margin_of_safety) ? 'text-green-600 font-medium' : 'text-orange-500'}>
                      {formatMoS(stock.margin_of_safety)}
                    </span>
                  </Link>
                </td>
                {extras.map(({ field, text, className }) => (
                  <td key={field} className={`${cellPad} whitespace-nowrap text-sm`}>
                    <Link prefetch={false} href={`/stock/${encodeURIComponent(stock.ticker)}`} className="block">
                      <span className={className?.(stock)}>{text(stock)}</span>
                    </Link>
                  </td>
                ))}
                <td className={`${cellPad} whitespace-nowrap text-sm text-gray-500`}>
                  <Link prefetch={false} href={`/stock/${encodeURIComponent(stock.ticker)}`} className="block max-w-[120px] truncate">
                    {stock.industry || 'N/A'}
                  </Link>
                </td>
                <td className={`${cellPad} whitespace-nowrap text-sm text-gray-500`}>
                  <Link prefetch={false} href={`/stock/${encodeURIComponent(stock.ticker)}`} className="block">
                    {capSizeLabel(stock.cap_size) ?? 'N/A'}
                  </Link>
                </td>
                <td className={`${cellPad} whitespace-nowrap text-sm`}>
                  <Link
                    prefetch={false}
                    href={`/stock/${encodeURIComponent(stock.ticker)}`}
                    className="inline-flex items-center px-3 py-1.5 bg-blue-600 hover:bg-blue-700 text-white text-xs font-medium rounded-md transition-colors"
                  >
                    View
                  </Link>
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
    </>
  )
}
