'use client'

import Link from 'next/link'
import type { SortField } from '@/lib/stock-sort'
import { useStockList } from '@/lib/use-stock-list'
import { useStockView } from '@/lib/use-stock-view'
import { FilterBar } from '@/components/FilterBar'
import { MobileSort, NoStocks, Pager, pageRows, SortHeader, WithQuery } from '@/components/ListControls'
import { PickButton } from '@/components/PickButton'
import { StockRowCard, type RowFigure } from '@/components/StockRowCard'
import { VerdictBadge } from '@/components/VerdictBadge'
import { QualityBadge } from '@/components/QualityBadge'
import { DOUBLER_RETURN, formatCurrency, formatMosee, formatMoS, formatPercent, moseeColor, type StockRow } from '@/types/mosee'

const STALE_DAYS = 45
const OWN_COLUMNS: SortField[] = ['implied_return', 'confidence']

function daysSince(iso: string | null): number | null {
  if (!iso) return null
  const ms = Date.now() - new Date(iso).getTime()
  if (!Number.isFinite(ms)) return null
  return Math.floor(ms / 86_400_000)
}

interface ScreenerClientProps {
  /** Shown until the full list arrives. */
  firstStocks: StockRow[]
  total: number
}

// The stored value is a plain date, so read it as one: local time would show the day before in the US.
function formatAnalysisDate(date: string): string {
  return new Date(date).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC' })
}

function mobileFigures(stock: StockRow, fallen: boolean): RowFigure[] {
  const age = daysSince(stock.analysis_date)
  const analysed: RowFigure = age != null && age > STALE_DAYS
    ? { label: 'Analysed', value: `${formatAnalysisDate(stock.analysis_date)} (stale)`, className: 'font-medium text-amber-700' }
    : { label: 'Analysed', value: stock.analysis_date ? formatAnalysisDate(stock.analysis_date) : '—' }
  if (fallen) {
    return [
      stock.qc_total != null
        ? { label: 'QC', value: `${stock.qc_total.toFixed(0)}/100` }
        : { label: 'QC', value: stock.qc_low != null ? `${stock.qc_low.toFixed(0)}/90` : '—' },
      { label: 'Drawdown', value: stock.qc_drawdown != null ? `−${(stock.qc_drawdown * 100).toFixed(0)}%` : '—' },
      analysed,
    ]
  }
  const doubles = stock.implied_annual_return != null && stock.implied_annual_return >= DOUBLER_RETURN
  const cheap = stock.margin_of_safety != null && stock.margin_of_safety <= 1
  return [
    { label: 'MOSEE', value: formatMosee(stock.mosee_score), className: moseeColor(stock.mosee_score, stock.verdict, stock.quality_grade) },
    { label: 'Return/yr', value: stock.implied_annual_return != null ? formatPercent(stock.implied_annual_return) : '—', className: doubles ? 'font-medium text-green-600' : undefined },
    { label: 'MoS', value: formatMoS(stock.margin_of_safety), className: cheap ? 'font-medium text-green-600' : 'text-orange-500' },
    { label: 'Fair value', value: stock.valuation_base != null ? formatCurrency(stock.valuation_base) : '—' },
    { label: 'Confidence', value: stock.confidence_score != null ? stock.confidence_score.toFixed(0) : '—' },
    analysed,
  ]
}

export function ScreenerClient(props: ScreenerClientProps) {
  return <WithQuery>{query => <Screener {...props} query={query} />}</WithQuery>
}

function Screener({ firstStocks, total, query }: ScreenerClientProps & { query: string }) {
  const { list, failed } = useStockList()
  const stocks = list?.analysed ?? firstStocks
  const view = useStockView({ stocks, ready: list !== null, query, defaultSort: 'implied_return', ownColumns: OWN_COLUMNS })
  const fallen = view.filters.screen === 'capitulation'
  const rows = pageRows(view)
  const renderSortHeader = (field: SortField, label: string) => <SortHeader key={field} field={field} label={label} view={view} />

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
      <div className="mb-4">
        <FilterBar view={view} stocks={stocks} total={total} failed={failed} />
      </div>

      {/* Table */}
      <div className="bg-white rounded-xl shadow-sm border border-gray-100 overflow-hidden">
        <MobileSort
          options={fallen
            ? [['qc_low', 'QC score'], ['qc_drawdown', 'Drawdown'], ['confidence', 'Confidence'], ['quality', 'Quality']]
            : [['mosee', 'MOSEE score'], ['implied_return', 'Return per year'], ['mos', 'Margin of safety'], ['confidence', 'Confidence'], ['verdict', 'Verdict'], ['quality', 'Quality'], ['ticker', 'Ticker'], ['analysis_date', 'Date analysed']]}
          view={view}
        />
        <div className="md:hidden divide-y divide-gray-200">
          {rows.map(stock => (
            <StockRowCard key={stock.ticker} stock={stock} figures={mobileFigures(stock, fallen)} />
          ))}
        </div>
        <div className="hidden md:block overflow-x-auto">
          <table className="min-w-full divide-y divide-gray-200">
            <thead className="bg-gray-50">
              <tr>
                {renderSortHeader('ticker', 'Ticker')}
                {renderSortHeader('price', 'Price')}
                {fallen ? (
                  <>
                    {renderSortHeader('qc_low', 'QC (of 90)')}
                    {renderSortHeader('qc_drawdown', 'Drawdown')}
                  </>
                ) : (
                  <>
                    {renderSortHeader('mosee', 'MOSEE')}
                    {renderSortHeader('fair_value', 'Fair Value')}
                    {renderSortHeader('implied_return', 'Implied Return/yr')}
                    {renderSortHeader('mos', 'MoS')}
                  </>
                )}
                {renderSortHeader('confidence', 'Confidence')}
                {renderSortHeader('verdict', 'Verdict')}
                {renderSortHeader('quality', 'Quality')}
                {renderSortHeader('analysis_date', 'Analyzed')}
              </tr>
            </thead>
            <tbody className="bg-white divide-y divide-gray-200">
              {rows.map(stock => {
                const age = daysSince(stock.analysis_date)
                const stale = age != null && age > STALE_DAYS
                return (
                  <tr key={stock.ticker} className="hover:bg-gray-50">
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      <div className="flex items-center gap-2">
                        <PickButton ticker={stock.ticker} />
                        <Link prefetch={false} href={`/stock/${encodeURIComponent(stock.ticker)}`} className="block">
                          <div className="font-medium text-blue-600 hover:text-blue-700">{stock.ticker}</div>
                          {stock.company_name && (
                            <div className="text-sm text-gray-500 max-w-[160px] truncate">{stock.company_name}</div>
                          )}
                        </Link>
                      </div>
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap text-sm text-gray-700">
                      {stock.current_price != null ? formatCurrency(stock.current_price) : <span className="text-gray-300">—</span>}
                    </td>
                    {fallen ? (
                      <>
                        <td className="px-3 py-2.5 whitespace-nowrap text-sm">
                          {stock.qc_total != null ? (
                            // Assessed: the narrative points are in, so this is a
                            // complete score out of 100.
                            <span>
                              <span className="font-medium text-gray-900">{stock.qc_total.toFixed(0)}</span>
                              <span className="text-gray-400 text-xs ml-1">/100</span>
                              {stock.qc_band && (
                                <span className="text-emerald-700 text-xs ml-1">{stock.qc_band}</span>
                              )}
                            </span>
                          ) : stock.qc_low != null ? (
                            <span>
                              <span className="font-medium text-gray-900">{stock.qc_low.toFixed(0)}</span>
                              {stock.qc_mechanical != null && stock.qc_mechanical > stock.qc_low && (
                                <span className="text-gray-400 text-xs ml-1">
                                  –{stock.qc_mechanical.toFixed(0)}
                                </span>
                              )}
                              {stock.qc_band && (
                                <span className="text-gray-400 text-xs ml-1">{stock.qc_band}</span>
                              )}
                              {/* qc_total is null until a person does the narrative work. */}
                              <span
                                className="text-amber-600 text-xs ml-1"
                                title="Temporary vs permanent impairment has not been assessed — the final 10 points are never scored mechanically. Open the stock's Capitulation tab to write it."
                              >
                                ·/90
                              </span>
                            </span>
                          ) : <span className="text-gray-300">—</span>}
                        </td>
                        <td className="px-3 py-2.5 whitespace-nowrap text-sm">
                          {stock.qc_drawdown != null ? (
                            <span className="text-gray-700">
                              −{(stock.qc_drawdown * 100).toFixed(0)}%
                              {stock.qc_statement_years != null && (
                                <span className="text-gray-400 text-xs ml-1">
                                  {stock.qc_statement_years}y data
                                </span>
                              )}
                            </span>
                          ) : <span className="text-gray-300">—</span>}
                        </td>
                      </>
                    ) : (
                      <>
                        <td className="px-3 py-2.5 whitespace-nowrap text-sm">
                          <span className={moseeColor(stock.mosee_score, stock.verdict, stock.quality_grade)}>
                            {formatMosee(stock.mosee_score)}
                          </span>
                        </td>
                        <td className="px-3 py-2.5 whitespace-nowrap text-sm text-gray-700">
                          {stock.valuation_base != null ? formatCurrency(stock.valuation_base) : <span className="text-gray-300">—</span>}
                        </td>
                        <td className="px-3 py-2.5 whitespace-nowrap text-sm">
                          {stock.implied_annual_return != null ? (
                            <span className={stock.implied_annual_return >= DOUBLER_RETURN ? 'text-green-600 font-medium' : 'text-gray-700'}>
                              {formatPercent(stock.implied_annual_return)}
                            </span>
                          ) : (
                            <span className="text-gray-300">—</span>
                          )}
                        </td>
                        <td className="px-3 py-2.5 whitespace-nowrap text-sm">
                          <span className={stock.margin_of_safety != null && stock.margin_of_safety <= 1 ? 'text-green-600 font-medium' : 'text-orange-500'}>
                            {formatMoS(stock.margin_of_safety)}
                          </span>
                        </td>
                      </>
                    )}
                    <td className="px-3 py-2.5 whitespace-nowrap text-sm text-gray-700">
                      {stock.confidence_score != null ? (
                        <span>
                          {stock.confidence_score.toFixed(0)}
                          {stock.confidence_level && (
                            <span className="text-gray-400 text-xs ml-1">{stock.confidence_level}</span>
                          )}
                        </span>
                      ) : <span className="text-gray-300">—</span>}
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      {stock.verdict ? <VerdictBadge verdict={stock.verdict} size="sm" /> : <span className="text-gray-300">—</span>}
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      {stock.quality_grade ? <QualityBadge grade={stock.quality_grade} /> : <span className="text-gray-300">—</span>}
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap text-sm text-gray-500">
                      {stock.analysis_date ? (
                        <span className="inline-flex items-center gap-1.5">
                          {formatAnalysisDate(stock.analysis_date)}
                          {stale && (
                            <span
                              className="inline-flex items-center px-1.5 py-0.5 rounded-full text-[10px] font-medium bg-amber-100 text-amber-700"
                              title={`Analyzed ${age} days ago`}
                            >
                              stale
                            </span>
                          )}
                        </span>
                      ) : <span className="text-gray-300">—</span>}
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
