import { YearChart } from '@/components/YearChart'
import { buyRange } from '@/lib/buy-range'
import {
  insurerCaveat, type FinancialStatements, type QualityBreakdown, type StockAnalysis, type VerdictRationale, type YearlyDataPoint,
} from '@/types/mosee'
import { PriceScale } from '../PriceScale'

const yearly = (name: string, values: YearlyDataPoint[] | undefined) =>
  ({ name, values: Array.isArray(values) ? values.filter(({ value }) => Number.isFinite(value)) : [] })

export function PlotsClient({ stock }: { stock: StockAnalysis }) {
  const metrics = (stock.all_metrics || {}) as Record<string, unknown>
  const financials = metrics.financial_statements as Partial<FinancialStatements> | undefined
  const lenses = (metrics.quality_breakdown as QualityBreakdown | undefined)?.components ?? []
  const caveat = insurerCaveat(stock.all_metrics)
  const { income_statement: income, cash_flow: cash, balance_sheet: balance, owner_earnings: owner } = financials ?? {}

  if (!financials && lenses.length === 0) {
    return (
      <div className="bg-yellow-50 border border-yellow-100 rounded-lg px-4 py-3 text-sm text-yellow-800">
        No financial data available for charts. Re-run the analysis to generate chart data.
      </div>
    )
  }

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      {income && (
        <YearChart title="Income" series={[yearly('Revenue', income.revenue), yearly('Gross profit', income.gross_profit), yearly('Profit', income.net_income)]} />
      )}
      {income && (
        <YearChart title="Margins" text="What is kept from each €1 of sales." unit="share"
          series={[yearly('Gross', income.gross_margin), yearly('Operating', income.operating_margin), yearly('Profit', income.net_margin)]} />
      )}
      {cash && (
        <YearChart title="Cash flow"
          series={[yearly('Cash from the business', cash.operating_cash_flow), yearly('Free cash', cash.free_cash_flow), yearly('Investment', cash.capex)]} />
      )}
      {balance && (
        <YearChart title="Balance sheet"
          series={[yearly('Owns', balance.total_assets), yearly('Left for owners', balance.stockholders_equity), yearly('Owes', balance.total_liabilities)]} />
      )}
      {owner && (
        <YearChart title="Owner earnings (Buffett)" text="Profit plus depreciation, minus investment: the cash an owner could take out."
          series={[yearly('Owner earnings', owner.owners_earnings), yearly('Profit', owner.net_income), yearly('Investment', owner.capex), yearly('Depreciation', owner.depreciation)]} />
      )}
      {lenses.length > 0 && (
        <section className="rounded-2xl bg-white p-4 shadow-sm sm:p-6">
          <h2 className="text-lg font-bold text-gray-900">How each investor would score it</h2>
          <p className="mt-1 mb-5 text-sm text-gray-500">Together these make the Composite Score (value + quality blend). Each is out of 100.</p>
          <dl className="space-y-4">
            {lenses.map(({ name, score }) => (
              <div key={name}>
                <div className="mb-1.5 flex justify-between gap-4 text-sm">
                  <dt className="text-gray-700">{name}</dt>
                  <dd className="font-medium text-gray-900">{Number.isFinite(score) ? Math.floor(score) : '—'}</dd>
                </div>
                <div aria-hidden className="h-1.5 rounded-full bg-gray-100">
                  <div className="h-full rounded-full bg-[#2f55d4]" style={{ width: `${Math.min(100, Math.max(0, score || 0))}%` }} />
                </div>
              </div>
            ))}
          </dl>
        </section>
      )}
      <section className="rounded-2xl bg-white p-4 shadow-sm sm:p-6 lg:col-span-2">
        <h2 className="mb-2 text-lg font-bold text-gray-900">Price against value</h2>
        {caveat ? <p className="rounded-lg bg-orange-50 px-3 py-2 text-sm text-orange-700">{caveat}</p>
          : stock.current_price && stock.valuation_base ? (
            <PriceScale price={stock.current_price} cautious={stock.valuation_conservative} middle={stock.valuation_base}
              optimistic={stock.valuation_optimistic} range={buyRange(stock, metrics.verdict_rationale as VerdictRationale | undefined)} />
          ) : <p className="text-sm text-gray-500">MOSEE has no value for this stock.</p>}
      </section>
    </div>
  )
}
