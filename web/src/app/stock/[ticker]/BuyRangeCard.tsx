import { buyRange, costColor, costPerOne, fallNeeded, formatCost, TOO_SMALL } from '@/lib/buy-range'
import {
  buyPriceBasis, formatCurrency, insurerCaveat, OLD_RULES, usesHalfValue, type StockAnalysis, type VerdictRationale,
} from '@/types/mosee'
import { PriceScale } from './PriceScale'

const BUYS = ['STRONG BUY', 'BUY', 'ACCUMULATE']

/** What you pay for each €1 of value, and the prices at which MOSEE would buy. */
export function BuyRangeCard({ stock, rationale }: { stock: StockAnalysis; rationale: VerdictRationale | undefined }) {
  const cost = costPerOne(stock)
  const range = buyRange(stock, rationale)
  const fall = fallNeeded(stock.current_price, range?.top ?? null)
  const caveat = insurerCaveat(stock.all_metrics)
  const qualityNeeded = rationale?.thresholds.min_buy_quality
  const tooWeak = qualityNeeded != null && stock.quality_score !== null && stock.quality_score < qualityNeeded

  if (cost === null) {
    return (
      <Card>
        <p className="text-sm text-gray-700">
          {stock.verdict === OLD_RULES ? 'No buy range until this rating is refreshed.'
            : caveat ?? (stock.valuation_base !== null && stock.valuation_base > 0 && stock.valuation_base < TOO_SMALL
              ? 'This share is worth less than 50c by MOSEE\'s figures. They are saved to the cent, which is too rough for a buy range.' : null) ?? rationale?.summary ?? 'MOSEE cannot value this stock reliably, so it has no buy range.'}
        </p>
      </Card>
    )
  }

  return (
    <Card>
      <div className="mb-5 grid gap-4 sm:grid-cols-2">
        <div className="rounded-lg bg-gray-50 p-4">
          <p className="text-sm text-gray-600">You pay</p>
          <p className={`text-3xl font-bold ${costColor(stock)}`}>{formatCost(cost)}</p>
          <p className="text-sm text-gray-600">for each €1 the company is worth</p>
        </div>
        <div className="rounded-lg bg-gray-50 p-4">
          <p className="text-sm text-gray-600">Buy range</p>
          {range ? (<>
            <p className="text-3xl font-bold text-gray-900">{formatCurrency(range.strong)} – {formatCurrency(range.top)}</p>
            <p className="text-sm text-gray-600">
              {fall === null ? null
                : fall > 0 ? `The price must fall ${fall}% to get there`
                : BUYS.includes(stock.verdict) ? (stock.current_price! < range.strong ? 'The price is even lower than this now' : 'The price is in the range now')
                : 'The price is low enough, but another check says no. See below.'}
            </p>
          </>) : <p className="text-sm text-gray-700">This rating has no buy price.</p>}
        </div>
      </div>
      <PriceScale price={stock.current_price} cautious={stock.valuation_conservative} middle={stock.valuation_base}
        optimistic={stock.valuation_optimistic} range={range} />
      {range && tooWeak && (
        <p className="mt-4 rounded-lg bg-orange-50 px-3 py-2 text-sm text-orange-800">
          A lower price alone is not enough. Quality is {Math.floor(stock.quality_score!)} out of 100, and a buy needs {qualityNeeded}.
        </p>
      )}
      {range && (
        <p className="mt-4 text-sm text-gray-600">
          {usesHalfValue(rationale)
            ? `The top of the range is ${buyPriceBasis(stock, rationale).replace(/^Half/, 'half')}. At ${formatCurrency(range.strong)} or less it can be a strong buy${rationale?.thresholds.quality_min ? `, if quality is ${rationale.thresholds.quality_min} or more` : ''}.`
            : 'This rating is from before your 50c rule, so its buy range uses the older, cautious value. The next nightly updates will rate it again.'}
        </p>
      )}
    </Card>
  )
}

function Card({ children }: { children: React.ReactNode }) {
  return (
    <section className="mb-6 rounded-2xl bg-white p-4 shadow-sm sm:p-6">
      <h2 className="mb-4 text-xl font-bold text-gray-900">Price against value</h2>
      {children}
    </section>
  )
}
