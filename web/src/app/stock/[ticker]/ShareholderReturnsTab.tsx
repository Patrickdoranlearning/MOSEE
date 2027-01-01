'use client'

import { YearChart, type YearValue } from '@/components/YearChart'
import { dividendPoints, dividendYieldNow, leftOut, noYield, perShare, type Tone } from '@/lib/dividends'
import type { Dividends } from '@/types/mosee'

export interface ShareholderReturnsData {
  /** Null for ratings saved before the dividend check. */
  dividends: Dividends | null
  currentPrice: number | null
  buyBelowPrice: number | null
  dividendYield: number | null
  buybackYield: number | null
  historicalDividends: YearValue[]
  historicalNetBuybacks: YearValue[]
  historicalSharesOutstanding: YearValue[]
}

export function ShareholderReturnsTab({ data }: { data: ShareholderReturnsData }) {
  const { dividends } = data
  // The saved average counts old years, so it is only used where there is no yield of today.
  const dividendYield = dividendYieldNow(dividends, data.dividendYield)
  const totalYield = dividendYield == null || data.buybackYield == null ? null : dividendYield + data.buybackYield

  return (
    <div className="space-y-6">
      {dividends && <DividendCard dividends={dividends} price={data.currentPrice} buyPrice={data.buyBelowPrice} />}

      <div className="bg-white rounded-2xl shadow-sm p-6">
        <h2 className="text-xl font-bold text-gray-900 mb-4">Paid back to owners each year</h2>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-6">
          <Tile
            label={dividends ? 'Dividends' : 'Dividends, average year'}
            value={formatPct(dividendYield)}
          />
          <Tile
            label="Buybacks, average year"
            value={formatPct(data.buybackYield)}
            sublabel={data.buybackYield != null && data.buybackYield < 0 ? 'Sells more shares than it buys' : undefined}
            color={data.buybackYield != null && data.buybackYield < 0 ? 'text-red-600' : undefined}
          />
          <Tile label="Together" value={formatPct(totalYield)} color={totalYield != null && totalYield < 0 ? 'text-red-600' : undefined} />
        </div>
        <p className="mt-4 text-xs text-gray-600">
          As a share of today&apos;s price.
          {data.buybackYield == null && ' This rating was saved without the company\'s market value, so MOSEE cannot work it out. The next refresh adds it.'}
          {!dividends && dividendYield != null && ' The dividend figure is an average of past years, so a company that raised its dividend pays more than this. The next refresh of this stock replaces it.'}
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {dividends?.by_year?.length
          ? <PerShareChart dividends={dividends} />
          : <YearChart title="Dividends paid" series={[{ name: 'Dividends', values: data.historicalDividends }]} />}
        <YearChart title="Buybacks" text="Shares bought back, less new shares sold. Below zero means it sold more."
          series={[{ name: 'Net buybacks', values: data.historicalNetBuybacks }]} />
        <YearChart title="Number of shares" text={sharesText(data.historicalSharesOutstanding)} unit="count"
          series={[{ name: 'Shares', values: data.historicalSharesOutstanding }]} />
      </div>
    </div>
  )
}

/** Fewer shares means each one owns more of the company. */
function sharesText(shares: YearValue[]): string | undefined {
  const sorted = [...shares].sort((a, b) => a.year - b.year)
  const [first, last] = [sorted[0], sorted[sorted.length - 1]]
  if (sorted.length < 2 || !(first.value > 0)) return undefined
  const change = (last.value / first.value - 1) * 100
  if (Math.abs(change) < 1) return `About the same since ${first.year}.`
  return `${Math.abs(change).toFixed(1)}% ${change < 0 ? 'fewer' : 'more'} since ${first.year}, so each share owns ${change < 0 ? 'more' : 'less'} of the company.`
}

const TONES: Record<Tone, string> = {
  good: 'text-green-700', watch: 'text-amber-700', bad: 'text-red-700', plain: 'text-gray-900',
}

function DividendCard({ dividends, price, buyPrice }: { dividends: Dividends; price: number | null; buyPrice: number | null }) {
  const points = dividendPoints(dividends, price, buyPrice)
  const none = noYield(dividends)
  const left = leftOut(dividends)
  return (
    <section className="bg-white rounded-2xl shadow-sm p-4 sm:p-6">
      <h2 className="text-xl font-bold text-gray-900">The dividend</h2>
      {none && <p className="mt-2 text-gray-700">{none}</p>}
      {points.length > 0 && (
        <dl className="mt-4 grid grid-cols-1 gap-x-8 gap-y-5 sm:grid-cols-2 lg:grid-cols-3">
          {points.map(point => (
            <div key={point.label}>
              <dt className="text-sm text-gray-600">{point.label}</dt>
              <dd>
                <span className={`block text-lg font-bold ${TONES[point.tone]}`}>{point.value}</span>
                <span className="block break-words text-sm text-gray-600">{point.detail}</span>
              </dd>
            </div>
          ))}
        </dl>
      )}
      {left && <p className="mt-4 text-sm text-gray-600">{left}</p>}
      {points.length > 0 && (
        <p className="mt-4 text-xs text-gray-600">
          Before tax. This shows what was paid, not what will be paid, and it does not change the rating.
          &quot;Only just&quot; means more than three quarters of profit or cash was paid out.
        </p>
      )}
    </section>
  )
}

function PerShareChart({ dividends }: { dividends: Dividends }) {
  const years = dividends.by_year ?? []
  const paid = (kind: 'ordinary' | 'one_off') => years.map(each => ({ year: each.year, value: each[kind] }))
  return (
    <YearChart title="Dividends per share" unit={{ currency: dividends.currency }}
      text={`By calendar year. ${years[years.length - 1].year} is the year so far.`}
      series={[{ name: 'Ordinary', values: paid('ordinary') }, ...(years.some(y => y.one_off > 0) ? [{ name: 'One-off', values: paid('one_off') }] : [])]} />
  )
}

function Tile({ label, value, sublabel, color }: {
  label: string; value: string; sublabel?: string; color?: string
}) {
  return (
    <div className="text-center">
      <div className="text-sm text-gray-500 mb-1">{label}</div>
      <div className={`text-2xl font-bold ${color || 'text-gray-900'}`}>{value}</div>
      {sublabel && <div className="text-xs text-gray-400 mt-0.5">{sublabel}</div>}
    </div>
  )
}

// --- Helpers ---

function formatPct(val: number | null | undefined): string {
  if (val == null || !isFinite(val)) return 'N/A'
  return `${(val * 100).toFixed(1)}%`
}
