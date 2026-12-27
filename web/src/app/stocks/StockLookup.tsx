'use client'

import { useMemo } from 'react'
import Link from 'next/link'
import { capSizeLabel } from '@/lib/cap-size'
import { toTickerEntries } from '@/lib/stock-list'
import type { SortField } from '@/lib/stock-sort'
import { useStockList } from '@/lib/use-stock-list'
import { useStockView } from '@/lib/use-stock-view'
import { extraFigures } from '@/components/extra-figures'
import { FilterBar } from '@/components/FilterBar'
import { MobileSort, NoStocks, Pager, pageRows, SortHeader, WithQuery } from '@/components/ListControls'
import { PickButton } from '@/components/PickButton'
import { StockRowCard } from '@/components/StockRowCard'
import { VerdictBadge } from '@/components/VerdictBadge'
import { QualityBadge } from '@/components/QualityBadge'
import { formatCurrency, formatMosee, formatMoS, belowCautious, moseeColor, type StockRow, type TickerEntry } from '@/types/mosee'

const PAGE_SIZES = [50, 100, 200]

interface StockLookupProps {
  /** Shown until the full list arrives. */
  firstStocks: StockRow[]
  total: number
}

export function StockLookup(props: StockLookupProps) {
  return <WithQuery>{query => <Lookup {...props} query={query} />}</WithQuery>
}

function Lookup({ firstStocks, total, query }: StockLookupProps & { query: string }) {
  const { list, failed } = useStockList()
  const ready = list !== null
  const stocks: TickerEntry[] = useMemo(
    () => toTickerEntries(list ?? { analysed: firstStocks, pending: [] }),
    [list, firstStocks],
  )
  const view = useStockView({ stocks, ready, query, defaultSort: 'analyzed', pageSizes: PAGE_SIZES })
  const extras = extraFigures(view.filters)
  const rows = pageRows(view)
  const renderSortHeader = (field: SortField, label: string) => <SortHeader key={field} field={field} label={label} view={view} />

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
      <div className="mb-4">
        <FilterBar view={view} stocks={stocks} total={total} failed={failed} showStatus />
      </div>

      {/* Table */}
      <div className="bg-white rounded-xl shadow-sm border border-gray-100 overflow-hidden">
        <MobileSort
          options={[...[['analyzed', 'Best verdict first'], ['quality', 'Quality'], ['mos', 'Margin of safety'], ['mosee', 'MOSEE score'], ['price', 'Price'], ['ticker', 'Ticker'], ['country', 'Country']] satisfies [SortField, string][], ...extras.map(({ field, label }): [SortField, string] => [field, label])]}
          view={view}
        />
        <div className="md:hidden divide-y divide-gray-200">
          {rows.map(stock => (
            <StockRowCard
              key={stock.ticker}
              stock={stock}
              figures={stock.analyzed ? [
                { label: 'MoS', value: formatMoS(stock.margin_of_safety), className: belowCautious(stock.margin_of_safety) ? 'font-medium text-green-600' : 'text-orange-500' },
                { label: 'MOSEE', value: formatMosee(stock.mosee_score), className: moseeColor(stock.mosee_score, stock.verdict, stock.quality_grade) },
                { label: 'Country', value: stock.country || 'N/A' },
                ...extras.map(({ label, text, className }) => ({ label, value: text(stock), className: className?.(stock) })),
              ] : []}
            />
          ))}
        </div>
        <div className="hidden md:block overflow-x-auto">
          <table className="min-w-full divide-y divide-gray-200">
            <thead className="bg-gray-50">
              <tr>
                {renderSortHeader('ticker', 'Ticker')}
                {renderSortHeader('analyzed', 'Status')}
                {renderSortHeader('verdict', 'Verdict')}
                {renderSortHeader('quality', 'Quality')}
                {renderSortHeader('price', 'Price')}
                {renderSortHeader('mosee', 'MOSEE')}
                {renderSortHeader('mos', 'MoS')}
                {extras.map(({ field, label }) => renderSortHeader(field, label))}
                {renderSortHeader('industry', 'Industry')}
                {renderSortHeader('country', 'Country')}
                {renderSortHeader('cap_size', 'Cap Size')}
                <th className="px-3 py-2 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Action</th>
              </tr>
            </thead>
            <tbody className="bg-white divide-y divide-gray-200">
              {rows.map((stock) => {
                return (
                  <tr key={stock.ticker} className={`hover:bg-gray-50 ${stock.analyzed ? '' : 'bg-gray-50/30'}`}>
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      <div className="flex items-center gap-2">
                        <PickButton ticker={stock.ticker} />
                        <div>
                          <div className="font-medium text-gray-900">{stock.ticker}</div>
                          {stock.company_name && (
                            <div className="text-sm text-gray-500 max-w-[150px] truncate">{stock.company_name}</div>
                          )}
                        </div>
                      </div>
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      {stock.analyzed ? (
                        <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium bg-green-100 text-green-700">
                          Analyzed
                        </span>
                      ) : (
                        <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium bg-gray-100 text-gray-500">
                          Pending
                        </span>
                      )}
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      {stock.verdict ? <VerdictBadge verdict={stock.verdict} size="sm" /> : <span className="text-gray-300">-</span>}
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      {stock.quality_grade ? <QualityBadge grade={stock.quality_grade} /> : <span className="text-gray-300">-</span>}
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap text-sm">
                      {stock.current_price ? formatCurrency(stock.current_price) : <span className="text-gray-300">-</span>}
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap text-sm">
                      <span className={moseeColor(stock.mosee_score, stock.verdict, stock.quality_grade)}>
                        {formatMosee(stock.mosee_score)}
                      </span>
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap text-sm">
                      {stock.analyzed ? (
                        <span className={belowCautious(stock.margin_of_safety) ? 'text-green-600 font-medium' : 'text-orange-500'}>
                          {formatMoS(stock.margin_of_safety)}
                        </span>
                      ) : <span className="text-gray-300">-</span>}
                    </td>
                    {extras.map(({ field, text, className }) => (
                      <td key={field} className="px-3 py-2.5 whitespace-nowrap text-sm">
                        <span className={className?.(stock)}>{text(stock)}</span>
                      </td>
                    ))}
                    <td className="px-3 py-2.5 whitespace-nowrap text-sm text-gray-500 max-w-[140px] truncate">
                      {stock.industry || 'N/A'}
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap text-sm text-gray-500">
                      {stock.country || 'N/A'}
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap text-sm text-gray-500">
                      {capSizeLabel(stock.cap_size) ?? 'N/A'}
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap text-sm">
                      {stock.analyzed ? (
                        <Link
                          prefetch={false}
                          href={`/stock/${encodeURIComponent(stock.ticker)}`}
                          className="inline-flex items-center px-3 py-1.5 bg-blue-600 hover:bg-blue-700 text-white text-xs font-medium rounded-md transition-colors"
                        >
                          View
                        </Link>
                      ) : (
                        <Link
                          prefetch={false}
                          href={`/stock/${encodeURIComponent(stock.ticker)}`}
                          className="inline-flex items-center px-3 py-1.5 bg-gray-200 hover:bg-gray-300 text-gray-700 text-xs font-medium rounded-md transition-colors"
                        >
                          Preview
                        </Link>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
        {rows.length === 0 && <NoStocks view={view} />}
      </div>

      <Pager view={view} />
    </div>
  )
}
