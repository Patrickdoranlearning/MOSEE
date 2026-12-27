'use client'

import { useState, useMemo } from 'react'
import Link from 'next/link'
import { PickRow, compareValuation, formatCurrency, formatMoS, VERDICT_PRIORITY } from '@/types/mosee'
import { VerdictBadge } from './VerdictBadge'
import { QualityBadge } from './QualityBadge'
import { MobileSort } from './ListControls'
import { StockRowCard } from './StockRowCard'

interface StockTableProps {
  stocks: PickRow[]
  limit?: number
  compact?: boolean
  /** Off while only the first rows are here: ranking those alone would mislead. */
  sortable?: boolean
}

type SortField = 'ticker' | 'verdict' | 'quality' | 'price' | 'mosee' | 'mos' | 'industry' | 'country' | 'cap_size'
type SortDirection = 'asc' | 'desc'

// Grade to numeric value for sorting
const GRADE_ORDER: Record<string, number> = {
  'A+': 1,
  'A': 2,
  'B': 3,
  'C': 4,
  'D': 5,
  'F': 6,
}

const CAP_ORDER: Record<string, number> = {
  'Mega': 1,
  'Large': 2,
  'Mid': 3,
  'Small': 4,
  'Micro': 5,
  'Nano': 6,
}

function formatMOSEE(value: number | null | undefined): string {
  if (value == null || !isFinite(value)) return 'N/A'
  return value.toFixed(3)
}

function getMOSEEColor(value: number | null | undefined): string {
  if (value == null || !isFinite(value)) return 'text-gray-400'
  if (value >= 0.15) return 'text-green-600 font-medium'
  if (value >= 0.10) return 'text-emerald-600'
  if (value >= 0.05) return 'text-yellow-600'
  return 'text-orange-500'
}

export function StockTable({ stocks, limit, compact = false, sortable = true }: StockTableProps) {
  const [sortField, setSortField] = useState<SortField>('verdict')
  const [sortDirection, setSortDirection] = useState<SortDirection>('asc')

  const sortedStocks = useMemo(() => {
    return [...stocks].sort((a, b) => {
      let comparison = 0

      switch (sortField) {
        case 'ticker':
          comparison = a.ticker.localeCompare(b.ticker)
          break
        case 'verdict':
          comparison = (VERDICT_PRIORITY[a.verdict] || 99) - (VERDICT_PRIORITY[b.verdict] || 99)
          break
        case 'quality': {
          const gradeA = GRADE_ORDER[a.quality_grade || 'F'] || 99
          const gradeB = GRADE_ORDER[b.quality_grade || 'F'] || 99
          comparison = gradeA - gradeB
          break
        }
        case 'price':
          comparison = (a.current_price || 0) - (b.current_price || 0)
          break
        case 'mosee': {
          const moseeA = a.pad_mosee ?? a.dcf_mosee ?? a.book_mosee ?? 0
          const moseeB = b.pad_mosee ?? b.dcf_mosee ?? b.book_mosee ?? 0
          comparison = moseeA - moseeB
          break
        }
        case 'mos':
          return compareValuation(a.margin_of_safety, b.margin_of_safety, sortDirection)
        case 'industry':
          comparison = (a.industry || '').localeCompare(b.industry || '')
          break
        case 'country':
          comparison = (a.country || '').localeCompare(b.country || '')
          break
        case 'cap_size': {
          const capA = CAP_ORDER[a.cap_size || ''] || 99
          const capB = CAP_ORDER[b.cap_size || ''] || 99
          comparison = capA - capB
          break
        }
      }

      return sortDirection === 'asc' ? comparison : -comparison
    })
  }, [stocks, sortField, sortDirection])

  const handleSort = (field: SortField) => {
    if (!sortable) return
    if (field === sortField) {
      setSortDirection(sortDirection === 'asc' ? 'desc' : 'asc')
    } else {
      setSortField(field)
      const descByDefault = ['mosee', 'quality', 'price']
      setSortDirection(descByDefault.includes(field) ? 'desc' : 'asc')
    }
  }

  const cellPad = compact ? 'px-3 py-2.5' : 'px-4 py-4'
  const headerPad = compact ? 'px-3 py-2' : 'px-4 py-3'

  const renderSortHeader = (field: SortField, label: string) => (
    <th
      key={field}
      className={`${headerPad} text-left text-xs font-medium text-gray-500 uppercase tracking-wider cursor-pointer hover:bg-gray-100 select-none`}
      onClick={() => handleSort(field)}
    >
      <div className="flex items-center gap-1">
        {label}
        <span className="text-gray-400">
          {sortField === field ? (
            sortDirection === 'asc' ? '↑' : '↓'
          ) : (
            '↕'
          )}
        </span>
      </div>
    </th>
  )

  if (stocks.length === 0) {
    return (
      <div className="text-center py-12 text-gray-500">
        No stock analyses found. Run the analysis script to populate data.
      </div>
    )
  }

  return (
    <>
    <MobileSort
      options={[['verdict', 'Verdict'], ['quality', 'Quality'], ['mos', 'Margin of safety'], ['mosee', 'MOSEE score'], ['price', 'Price'], ['ticker', 'Ticker']]}
      field={sortField}
      direction={sortDirection}
      onSort={handleSort}
      disabled={!sortable}
    />
    <div className="md:hidden divide-y divide-gray-200">
      {sortedStocks.slice(0, limit).map(stock => (
        <StockRowCard
          key={stock.ticker}
          stock={stock}
          figures={[
            { label: 'Buy below', value: stock.buy_below_price ? formatCurrency(stock.buy_below_price) : '—', className: 'font-medium text-green-600' },
            { label: 'MoS', value: formatMoS(stock.margin_of_safety), className: stock.has_margin_of_safety ? 'font-medium text-green-600' : 'text-orange-500' },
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
            {renderSortHeader('industry', 'Industry')}
            {renderSortHeader('cap_size', 'Cap Size')}
            <th className={`${headerPad} text-left text-xs font-medium text-gray-500 uppercase tracking-wider`}>
              Report
            </th>
          </tr>
        </thead>
        <tbody className="bg-white divide-y divide-gray-200">
          {sortedStocks.slice(0, limit).map((stock) => {
            const moseeScore = stock.pad_mosee ?? stock.dcf_mosee ?? stock.book_mosee
            return (
              <tr key={stock.ticker} className="hover:bg-gray-50 cursor-pointer">
                <td className={`${cellPad} whitespace-nowrap`}>
                  <Link prefetch={false} href={`/stock/${encodeURIComponent(stock.ticker)}`} className="block">
                    <div className="font-medium text-gray-900">{stock.ticker}</div>
                    <div className="text-sm text-gray-500 max-w-[150px] truncate">
                      {stock.company_name}
                    </div>
                  </Link>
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
                    <span className={getMOSEEColor(moseeScore)}>
                      {formatMOSEE(moseeScore)}
                    </span>
                  </Link>
                </td>
                <td className={`${cellPad} whitespace-nowrap text-sm`}>
                  <Link prefetch={false} href={`/stock/${encodeURIComponent(stock.ticker)}`} className="block">
                    <span className={stock.has_margin_of_safety ? 'text-green-600 font-medium' : 'text-orange-500'}>
                      {formatMoS(stock.margin_of_safety)}
                    </span>
                  </Link>
                </td>
                <td className={`${cellPad} whitespace-nowrap text-sm text-gray-500`}>
                  <Link prefetch={false} href={`/stock/${encodeURIComponent(stock.ticker)}`} className="block max-w-[120px] truncate">
                    {stock.industry || 'N/A'}
                  </Link>
                </td>
                <td className={`${cellPad} whitespace-nowrap text-sm text-gray-500`}>
                  <Link prefetch={false} href={`/stock/${encodeURIComponent(stock.ticker)}`} className="block">
                    {stock.cap_size || 'N/A'}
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
