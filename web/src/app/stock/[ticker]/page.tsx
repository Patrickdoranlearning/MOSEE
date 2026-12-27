import Link from 'next/link'
import { getStockAnalysis, getIndustryPeers, getQCAssessment } from '@/lib/db'
import { buyPriceBasis, type Deterioration, type Dividends, FAIR_MULTIPLE, formatCurrency, formatMosee, formatValuation, formatMoS, insurerCaveat, moseeColor, moseeMeaning, moseeParts, OLD_RULES, usesHalfValue, VERDICT_COLORS, Perspective, VerdictRationale, QualityBreakdown, BusinessQualityBreakdown as BusinessQualityBreakdownData, ConfidenceBreakdownData } from '@/types/mosee'
import { canAnalyse } from '@/lib/python'
import { customersMoneyNote } from '@/lib/report/facts'
import { BackLink } from '@/components/BackLink'
import { VerdictBadge } from '@/components/VerdictBadge'
import { QualityBadge } from '@/components/QualityBadge'
import { PickButton } from '@/components/PickButton'
import { DownloadReportButton } from '@/components/DownloadReportButton'
import { ReAnalyseButton } from '@/components/ReAnalyseButton'
import { EarningsSection } from './EarningsSection'
import { ValuationBasisSection } from './ValuationBasisSection'
import { ValuationMethodsCard } from './ValuationMethodsCard'
import { OwnPastCard } from './OwnPastCard'
import { VerdictExplanation } from './VerdictExplanation'
import { QualityScoreBreakdown } from './QualityScoreBreakdown'
import { BusinessQualityBreakdown } from './BusinessQualityBreakdown'
import { ConfidenceBreakdown } from './ConfidenceBreakdown'
import { RunAnalysisPage } from './RunAnalysisPage'
import { AnnualReportAnalysis } from './AnnualReportAnalysis'
import { FafButton, FafPanel, FafProvider } from './FafPanel'
import { AskFafButton } from '@/components/faf/AskFafButton'
import { fafReady } from '@/lib/faf'
import { StockPageTabs } from './StockPageTabs'
import { CompetitorAnalysis } from './CompetitorAnalysis'
import { SnapshotSection as SnapshotSectionClient } from './SnapshotSection'
import { ShareholderReturnsTab } from './ShareholderReturnsTab'
import { CapitulationCard, type CapitulationBlock } from './CapitulationCard'

// Revalidate every hour (data updates weekly)
export const revalidate = 3600

interface PageProps {
  params: Promise<{ ticker: string }>
}

export default async function StockDetailPage({ params }: PageProps) {
  const { ticker: rawTicker } = await params
  const ticker = decodeURIComponent(rawTicker)

  let stock: Awaited<ReturnType<typeof getStockAnalysis>> = null
  let dbFailed = false
  try {
    stock = await getStockAnalysis(ticker)
  } catch (e) {
    console.error(`Stock page ${ticker} failed:`, e)
    dbFailed = true
  }

  if (dbFailed) {
    return (
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-16 text-center">
        <h1 className="text-2xl font-bold text-gray-900 mb-4">Unable to load stock data</h1>
        <p className="text-gray-600 mb-4">Please try again in a few minutes.</p>
        <Link href="/picks" className="text-blue-600 hover:text-blue-700">&larr; Back to picks</Link>
      </div>
    )
  }

  if (!stock) {
    return <RunAnalysisPage ticker={ticker.toUpperCase()} />
  }

  // Fetch industry peers for competitor analysis
  let peers: Awaited<ReturnType<typeof getIndustryPeers>> = []
  if (stock.industry) {
    try {
      peers = await getIndustryPeers(stock.industry, stock.ticker)
    } catch {
      // Non-critical — competitor tab will show empty state
    }
  }

  // The narrative assessment lives on its own table, not in all_metrics, so it
  // survives re-analysis: a judgement written last month should not be erased by
  // this week's run.
  let qcAssessment: Awaited<ReturnType<typeof getQCAssessment>> = null
  try {
    qcAssessment = await getQCAssessment(stock.ticker)
  } catch {
    // Non-critical — the card renders the empty form.
  }

  const perspectives = stock.perspectives || []
  const strengths = stock.strengths || []
  const concerns = stock.concerns || []
  const actionItems = stock.action_items || []
  const allMetrics = (stock.all_metrics || {}) as Record<string, unknown>
  const verdictRationale = allMetrics.verdict_rationale as VerdictRationale | undefined
  const qualityBreakdown = allMetrics.quality_breakdown as QualityBreakdown | undefined
  // Present only on post-overhaul rows; undefined on legacy rows → the Business
  // Quality card renders nothing and the Composite card carries the legacy signal.
  const businessQualityBreakdown = allMetrics.business_quality_breakdown as BusinessQualityBreakdownData | undefined
  const confidenceBreakdown = allMetrics.confidence_breakdown as ConfidenceBreakdownData | undefined
  const recommendationText = allMetrics.recommendation_text as string | undefined

  return (
    <FafProvider key={stock.ticker} ticker={stock.ticker}>
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
      {/* Breadcrumb */}
      <nav className="mb-4">
        <BackLink href="/picks" className="inline-block py-1 text-blue-600 hover:text-blue-700" />
      </nav>

      {/* Header */}
      <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-4 sm:p-6 mb-6">
        <div className="flex flex-col md:flex-row md:items-start md:justify-between gap-4">
          <div>
            <div className="flex items-center gap-4 mb-2">
              <h1 className="text-3xl font-bold text-gray-900">{stock.ticker}</h1>
              <QualityBadge grade={stock.quality_grade} score={stock.quality_score} showScore />
            </div>
            <p className="text-lg text-gray-600">{stock.company_name || stock.ticker}</p>
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 mt-2 text-sm text-gray-500">
              <span>{stock.industry || 'N/A'}</span>
              <span>•</span>
              <span>{stock.country || 'N/A'}</span>
              <span>•</span>
              <span>{stock.cap_size || 'N/A'} cap</span>
            </div>
          </div>
          <div className="flex flex-col items-start md:items-end gap-2">
            <VerdictBadge verdict={stock.verdict} size="lg" />
            {recommendationText && (
              <p className="text-sm text-gray-600 md:text-right md:max-w-xs">{recommendationText}</p>
            )}
            <div className="md:text-right mt-2">
              <div className="text-3xl font-bold text-gray-900">{formatCurrency(stock.current_price)}</div>
              <div className="text-sm text-gray-500">Current Price</div>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <PickButton ticker={stock.ticker} labelled />
              {fafReady() && <AskFafButton />}
              {fafReady() && <FafButton />}
              {/* Live analysis spawns Python, which Vercel can't run (the API
                  returns 503 there) — so only offer the button where it works. */}
              {canAnalyse() && <ReAnalyseButton ticker={stock.ticker} />}
              <DownloadReportButton ticker={stock.ticker} />
            </div>
          </div>
        </div>
      </div>

      {stock.verdict === OLD_RULES && (
        <div className="bg-amber-50 border border-amber-200 rounded-lg px-4 py-3 mb-6 text-sm text-amber-900">
          <strong>Old rules, awaiting refresh.</strong> The figures below were worked out under old rules.
          Do not act on them. The nightly update will replace them.
        </div>
      )}

      {/* Investment Horizon Note */}
      <div className="bg-blue-50 border border-blue-100 rounded-lg px-4 py-2 mb-6 text-sm text-blue-700">
        MOSEE analyses companies as <strong>5-10 year investments</strong>. Reports reflect long-term fundamentals, not short-term price movements.
      </div>

      <FafPanel />

      {/* Tabbed Content */}
      <StockPageTabs
        ticker={stock.ticker}
        tabs={[
          {
            id: 'summary',
            label: 'Summary',
            content: (
              <SummaryTab
                stock={stock}
                perspectives={perspectives}
                strengths={strengths}
                concerns={concerns}
                actionItems={actionItems}
                verdictRationale={verdictRationale}
                confidenceBreakdown={confidenceBreakdown}
                recommendationText={recommendationText}
              />
            ),
          },
          {
            id: 'capitulation',
            label: 'Capitulation',
            content: (
              <CapitulationCard
                qc={(allMetrics.quality_capitulation as CapitulationBlock | null) ?? null}
                ticker={stock.ticker}
                assessment={qcAssessment}
              />
            ),
          },
          {
            id: 'valuation',
            label: 'Valuation',
            content: <ValuationTab stock={stock} qualityBreakdown={qualityBreakdown} businessQualityBreakdown={businessQualityBreakdown} />,
          },
          {
            id: 'competitors',
            label: `Competitors${peers.length > 0 ? ` (${peers.length})` : ''}`,
            content: <CompetitorAnalysis stock={stock} peers={peers} />,
          },
          {
            id: 'shareholder-returns',
            label: 'Shareholder Returns',
            content: (() => {
              const m = (stock.all_metrics || {}) as Record<string, unknown>
              return (
                <ShareholderReturnsTab data={{
                  dividends: (m.dividends as Dividends | null | undefined) ?? null,
                  currentPrice: stock.current_price,
                  buyBelowPrice: stock.buy_below_price,
                  dividendYield: typeof m.dividend_yield === 'number' ? m.dividend_yield : null,
                  buybackYield: typeof m.buyback_yield === 'number' ? m.buyback_yield : null,
                  historicalDividends: Array.isArray(m.historical_dividends) ? m.historical_dividends as { year: number; value: number }[] : [],
                  historicalNetBuybacks: Array.isArray(m.historical_net_buybacks) ? m.historical_net_buybacks as { year: number; value: number }[] : [],
                  historicalSharesOutstanding: Array.isArray(m.historical_shares_outstanding) ? m.historical_shares_outstanding as { year: number; value: number }[] : [],
                }} />
              )
            })(),
          },
          { id: 'data', label: 'View Data', href: `/stock/${stock.ticker}/data` },
          { id: 'plots', label: 'View Plots', href: `/stock/${stock.ticker}/plots` },
        ]}
      />
    </div>
    </FafProvider>
  )
}

// =============================================================================
// Summary Tab
// =============================================================================

interface SummaryTabProps {
  stock: NonNullable<Awaited<ReturnType<typeof getStockAnalysis>>>
  perspectives: Perspective[]
  strengths: string[]
  concerns: string[]
  actionItems: string[]
  verdictRationale?: VerdictRationale
  confidenceBreakdown?: ConfidenceBreakdownData
  recommendationText?: string
}

function SummaryTab({ stock, perspectives, strengths, concerns, actionItems, verdictRationale, confidenceBreakdown, recommendationText }: SummaryTabProps) {
  return (
    <>
      <SnapshotSectionClient data={(() => {
        const m = (stock.all_metrics || {}) as Record<string, unknown>
        const fs = (m.financial_statements || {}) as Record<string, Record<string, { year: number; value: number }[]>>
        const incomeStmt = fs.income_statement || {}
        return {
          moseeScore: stock.mosee_score,
          marketCap: stock.market_cap,
          currentPrice: stock.current_price,
          valuationConservative: stock.valuation_conservative,
          valuationOptimistic: stock.valuation_optimistic,
          marginOfSafety: stock.margin_of_safety,
          buyBelowPrice: stock.buy_below_price,
          caveat: insurerCaveat(stock.all_metrics),
          earningsEquity: typeof m.earnings_equity === 'number' ? m.earnings_equity : null,
          ownerEarningsYield: typeof m.owner_earnings_yield === 'number' ? m.owner_earnings_yield : null,
          qualityGrade: stock.quality_grade,
          qualityScore: stock.quality_score,
          revenueHistory: Array.isArray(incomeStmt.revenue) ? incomeStmt.revenue : [],
          earningsHistory: Array.isArray(incomeStmt.net_income) ? incomeStmt.net_income : [],
          fiftyTwoWeekHigh: typeof m.fifty_two_week_high === 'number' ? m.fifty_two_week_high : null,
          fiftyTwoWeekLow: typeof m.fifty_two_week_low === 'number' ? m.fifty_two_week_low : null,
          // The engine now stores the FULL fetched price window (~15y) so the
          // capitulation screen can see a pre-2020 high. The snapshot sparkline
          // is a recent-trend visual, not a history chart — slice the last 60
          // months so it looks exactly as it did before the window changed.
          // These prices are in the currency the stock trades in, not dollars.
          priceCurrency: typeof m.stock_currency === 'string' ? m.stock_currency : null,
          priceHistoryMonthly: Array.isArray(m.price_history_monthly)
            ? (m.price_history_monthly as { date: string; price: number }[]).slice(-60)
            : [],
        }
      })()} />
      <div className="mb-6">
        <VerdictExplanation rationale={verdictRationale} recommendationText={recommendationText} />
      </div>
      <OwnPastCard result={stock.all_metrics?.deterioration as Deterioration | undefined} />
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-6">
          {perspectives.length > 0 && (
            <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
              <h2 className="text-xl font-bold text-gray-900 mb-4">Investment Perspectives</h2>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {perspectives.map((perspective: Perspective, index: number) => (
                  <div key={index} className="border border-gray-200 rounded-lg p-4">
                    <div className="flex items-center justify-between mb-2">
                      <h3 className="font-semibold text-gray-900">{perspective.philosopher}</h3>
                      <span className="px-2 py-1 rounded text-xs font-medium" style={{ backgroundColor: `${VERDICT_COLORS[perspective.verdict as keyof typeof VERDICT_COLORS] || '#6b7280'}20`, color: VERDICT_COLORS[perspective.verdict as keyof typeof VERDICT_COLORS] || '#6b7280' }}>
                        {perspective.verdict}
                      </span>
                    </div>
                    <div className="text-sm text-gray-500 mb-2">
                      Grade: <span className="font-medium">{perspective.grade}</span>{' • '}Key: {perspective.key_metric}
                    </div>
                    <p className="text-sm text-gray-600">{perspective.insight}</p>
                  </div>
                ))}
              </div>
            </div>
          )}
          <AnnualReportAnalysis ticker={stock.ticker} />
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            {strengths.length > 0 && (
              <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
                <h2 className="text-xl font-bold text-gray-900 mb-4 flex items-center gap-2"><span className="text-green-500">✓</span>Strengths</h2>
                <ul className="space-y-2">
                  {strengths.map((s: string, i: number) => (
                    <li key={i} className="flex items-start gap-2 text-sm text-gray-600"><span className="text-green-500 mt-0.5">•</span>{s}</li>
                  ))}
                </ul>
              </div>
            )}
            {concerns.length > 0 && (
              <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
                <h2 className="text-xl font-bold text-gray-900 mb-4 flex items-center gap-2"><span className="text-red-500">⚠</span>Concerns</h2>
                <ul className="space-y-2">
                  {concerns.map((c: string, i: number) => (
                    <li key={i} className="flex items-start gap-2 text-sm text-gray-600"><span className="text-red-500 mt-0.5">•</span>{c}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
          {actionItems.length > 0 && (
            <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
              <h2 className="text-xl font-bold text-gray-900 mb-4">Action Items</h2>
              <ul className="space-y-3">
                {actionItems.map((item: string, i: number) => (
                  <li key={i} className="flex items-start gap-3">
                    <input type="checkbox" className="mt-1 h-4 w-4 rounded border-gray-300 text-blue-600" />
                    <span className="text-sm text-gray-600">{item}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
        <div className="space-y-6">
          <MOSEEScoreCard stock={stock} />
          <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
            <h2 className="text-lg font-bold text-gray-900 mb-4">Margin of Safety</h2>
            <div className={`text-center p-4 rounded-lg ${stock.has_margin_of_safety ? 'bg-green-50' : 'bg-orange-50'}`}>
              <div className={`text-3xl font-bold ${stock.has_margin_of_safety ? 'text-green-600' : 'text-orange-500'}`}>{formatMoS(stock.margin_of_safety)}</div>
              <div className={`text-sm ${stock.has_margin_of_safety ? 'text-green-700' : 'text-orange-600'}`}>{stock.verdict === OLD_RULES ? 'Old rules, awaiting refresh' : stock.margin_of_safety == null ? (verdictRationale?.summary || 'Not valued') : insurerCaveat(stock.all_metrics) ?? (stock.has_margin_of_safety ? 'At or below the buy price' : 'Above the buy price')}</div>
            </div>
            {stock.margin_of_safety != null && (
              <p className="mt-2 text-center text-xs text-gray-500">Price as a share of the cautious value ({formatCurrency(stock.valuation_conservative)}). Lower is better.</p>
            )}
            {stock.buy_below_price && (
              <div className="mt-4 text-center">
                <div className="text-sm text-gray-500">Buy Below Price</div>
                <div className="text-xl font-bold text-green-600">{formatCurrency(stock.buy_below_price)}</div>
                {usesHalfValue(verdictRationale) && <p className="mt-1 text-xs text-gray-500">{buyPriceBasis(stock, verdictRationale)}</p>}
              </div>
            )}
          </div>
          <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
            <h2 className="text-lg font-bold text-gray-900 mb-4">Key Metrics</h2>
            <div className="space-y-3">
              <MetricRow label="Market Cap" value={formatCurrency(stock.market_cap)} />
              <MetricRow label="PAD MoS" value={formatMoS(stock.pad_mos)} />
              <MetricRow label="DCF MoS" value={formatMoS(stock.dcf_mos)} />
              <MetricRow label="Book MoS" value={formatMoS(stock.book_mos)} />
            </div>
          </div>
          <ConfidenceBreakdown data={confidenceBreakdown} fallbackLevel={stock.confidence_level} fallbackScore={stock.confidence_score} />
          <div className="bg-gray-50 rounded-xl p-4 text-center text-sm text-gray-500">
            Analysis Date: {new Date(stock.analysis_date).toLocaleDateString('en-US', { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' })}
          </div>
        </div>
      </div>
    </>
  )
}

// =============================================================================
// Valuation Tab
// =============================================================================

function ValuationTab({ stock, qualityBreakdown, businessQualityBreakdown }: { stock: NonNullable<Awaited<ReturnType<typeof getStockAnalysis>>>; qualityBreakdown?: QualityBreakdown; businessQualityBreakdown?: BusinessQualityBreakdownData }) {
  return (
    <div className="space-y-6">
      <ValuationRangeCard stock={stock} />
      <ValuationMethodsCard stock={stock} />
      <EarningsSection stock={stock} />
      <ValuationBasisSection stock={stock} />
      <FinancialHealthCard stock={stock} />
      <GrowthValueCard stock={stock} />
      {/* Business Quality (price-free) — renders only on post-overhaul rows.
          Composite (value+quality blend) is always shown, labeled distinctly. */}
      <BusinessQualityBreakdown breakdown={businessQualityBreakdown} />
      <QualityScoreBreakdown breakdown={qualityBreakdown} />
    </div>
  )
}

// =============================================================================
// Shared Components
// =============================================================================

function MetricRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between items-center py-2 border-b border-gray-100 last:border-0">
      <span className="text-sm text-gray-500">{label}</span>
      <span className="font-medium text-gray-900">{value}</span>
    </div>
  )
}

function MOSEEScoreCard({ stock }: { stock: NonNullable<Awaited<ReturnType<typeof getStockAnalysis>>> }) {
  const earningsEquity = stock.all_metrics?.earnings_equity
  const parts = moseeParts(stock, earningsEquity)
  const known = typeof earningsEquity === 'number'
  const weak = stock.quality_grade === 'D' || stock.quality_grade === 'F'

  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
      <div className="flex items-center justify-between mb-3">
        <h2 className="text-lg font-bold text-gray-900">MOSEE Score</h2>
        <QualityBadge grade={stock.quality_grade} />
      </div>
      <div className="text-center p-4 rounded-lg bg-gray-50">
        <div className={`text-4xl font-bold ${moseeColor(parts?.score, stock.verdict, stock.quality_grade)}`}>{formatMosee(parts?.score)}</div>
        <div className="mt-1 text-sm text-gray-700">
          {parts ? moseeMeaning(parts.score)
            : stock.verdict === OLD_RULES ? 'No score until this rating is refreshed'
            : known && earningsEquity <= 0 ? 'No score: the company loses money on average'
            : 'No score: MOSEE cannot value this stock reliably'}
        </div>
      </div>
      {parts && parts.score >= 1 && weak && (
        <p className="mt-3 text-sm text-orange-700 bg-orange-50 rounded-lg px-3 py-2">
          Weak company (grade {stock.quality_grade}). A high score here is often a trap.
        </p>
      )}
      {parts && (
        <div className="mt-4 space-y-3 text-sm">
          <div>
            <div className="flex justify-between"><span className="text-gray-700">Margin of safety</span><span className="font-semibold text-gray-900">{formatMosee(parts.safety)}</span></div>
            <p className="text-xs text-gray-500">Worth about {formatCurrency(stock.valuation_base)}, costs {formatCurrency(stock.current_price)}</p>
          </div>
          <div>
            <div className="flex justify-between"><span className="text-gray-700">Earnings to equity</span><span className="font-semibold text-gray-900">{formatMosee(parts.earnings)}</span></div>
            <p className="text-xs text-gray-500">Earns {(parts.earnings / FAIR_MULTIPLE * 100).toFixed(1)}c in a normal year for each €1 you pay. {(100 / FAIR_MULTIPLE).toFixed(1)}c is fair.</p>
          </div>
          <div className="pt-3 border-t border-gray-100">
            <div className="flex justify-between"><span className="text-gray-700">Cautious MOSEE</span><span className="font-semibold text-gray-900">{formatMosee(parts.cautious)}</span></div>
            <p className="text-xs text-gray-500">The same score using MOSEE&apos;s cautious value.{!usesHalfValue(stock.all_metrics?.verdict_rationale as VerdictRationale | undefined) && ' The rating checks this one.'}</p>
          </div>
          <div className="flex justify-between"><span className="text-gray-700">Years to earn back the price</span><span className="font-semibold text-gray-900">{Math.min(FAIR_MULTIPLE / parts.earnings, 999).toFixed(1)}</span></div>
        </div>
      )}
      <p className="mt-4 text-xs text-gray-500 leading-relaxed">
        0 is the most overvalued. 1 is priced correctly. 2 is €2 for every €1 you pay. 10 is €10 for every €1.
      </p>
    </div>
  )
}

function ValuationRangeCard({ stock }: { stock: NonNullable<Awaited<ReturnType<typeof getStockAnalysis>>> }) {
  const sharesOutstanding = stock.market_cap && stock.current_price && stock.current_price > 0 ? stock.market_cap / stock.current_price : null
  const impliedMarketCaps = sharesOutstanding ? {
    conservative: stock.valuation_conservative ? stock.valuation_conservative * sharesOutstanding : null,
    base: stock.valuation_base ? stock.valuation_base * sharesOutstanding : null,
    optimistic: stock.valuation_optimistic ? stock.valuation_optimistic * sharesOutstanding : null,
  } : null
  const caveat = insurerCaveat(stock.all_metrics)
  const getUpsidePercent = (impliedMcap: number | null) => {
    if (!impliedMcap || !stock.market_cap) return null
    return ((impliedMcap - stock.market_cap) / stock.market_cap) * 100
  }

  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
      <h2 className="text-xl font-bold text-gray-900 mb-4">Valuation Range</h2>
      <div className="relative pt-8 pb-4">
        <div className="relative h-12 bg-gradient-to-r from-red-100 via-yellow-100 to-green-100 rounded-lg">
          {stock.current_price && stock.valuation_conservative && stock.valuation_optimistic && (
            <div className="absolute top-0 bottom-0 w-1 bg-gray-800 rounded" style={{ left: `${Math.min(100, Math.max(0, ((stock.current_price - stock.valuation_conservative) / (stock.valuation_optimistic - stock.valuation_conservative)) * 100))}%` }}>
              <div className="absolute -top-8 left-1/2 transform -translate-x-1/2 whitespace-nowrap">
                <span className="bg-gray-800 text-white text-xs px-2 py-1 rounded">Current: {formatCurrency(stock.current_price)}</span>
              </div>
            </div>
          )}
        </div>
        <div className="flex justify-between mt-3 text-sm">
          <div className="text-center"><div className="font-semibold text-red-600">{formatValuation(stock.valuation_conservative)}</div><div className="text-gray-500">Conservative</div></div>
          <div className="text-center"><div className="font-semibold text-yellow-600">{formatValuation(stock.valuation_base)}</div><div className="text-gray-500">Base</div></div>
          <div className="text-center"><div className="font-semibold text-green-600">{formatValuation(stock.valuation_optimistic)}</div><div className="text-gray-500">Optimistic</div></div>
        </div>
      </div>
      {stock.valuation_confidence && <p className="text-sm text-gray-500 mt-2 mb-4">Valuation confidence: {stock.valuation_confidence}</p>}
      {caveat && <p className="text-sm text-orange-700 bg-orange-50 rounded-lg px-3 py-2 mb-4">{caveat}</p>}
      {impliedMarketCaps && (
        <div className="mt-4 pt-4 border-t border-gray-100">
          <h3 className="text-sm font-semibold text-gray-700 mb-3">Implied Market Cap</h3>
          <div className="text-xs text-gray-500 mb-3">Current: {formatCurrency(stock.market_cap)}</div>
          <div className="space-y-2">
            <ImpliedMarketCapRow label="Conservative" value={impliedMarketCaps.conservative} upside={getUpsidePercent(impliedMarketCaps.conservative)} colorClass="text-red-600" />
            <ImpliedMarketCapRow label="Base" value={impliedMarketCaps.base} upside={getUpsidePercent(impliedMarketCaps.base)} colorClass="text-yellow-600" />
            <ImpliedMarketCapRow label="Optimistic" value={impliedMarketCaps.optimistic} upside={getUpsidePercent(impliedMarketCaps.optimistic)} colorClass="text-green-600" />
          </div>
        </div>
      )}
    </div>
  )
}

function ImpliedMarketCapRow({ label, value, upside, colorClass }: { label: string; value: number | null; upside: number | null; colorClass: string }) {
  if (value === null) return null
  const upsideColor = upside !== null ? (upside > 0 ? 'text-green-600' : upside < -10 ? 'text-red-600' : 'text-orange-500') : 'text-gray-400'
  return (
    <div className="flex justify-between items-center text-sm">
      <span className={`font-medium ${colorClass}`}>{label}</span>
      <div className="flex items-center gap-3">
        <span className="text-gray-700">{formatCurrency(value)}</span>
        {upside !== null && <span className={`text-xs font-medium ${upsideColor}`}>{upside > 0 ? '+' : ''}{upside.toFixed(0)}%</span>}
      </div>
    </div>
  )
}

// ============================================================================
// Financial Health Card
// ============================================================================

function FinancialHealthCard({ stock }: { stock: NonNullable<Awaited<ReturnType<typeof getStockAnalysis>>> }) {
  const metrics = stock.all_metrics || {}
  const cashNote = customersMoneyNote(metrics)
  const formatPct = (val: unknown) => { if (val == null || typeof val !== 'number' || !isFinite(val)) return 'N/A'; return `${(val * 100).toFixed(1)}%` }
  const formatRatio = (val: unknown) => { if (val == null || typeof val !== 'number' || !isFinite(val)) return 'N/A'; return val.toFixed(2) }
  const formatMultiple = (val: unknown) => { if (val == null || typeof val !== 'number' || !isFinite(val)) return 'N/A'; return `${val.toFixed(1)}x` }
  const getRoeColor = (val: unknown) => { if (val == null || typeof val !== 'number') return 'text-gray-900'; if (val >= 0.20) return 'text-green-600'; if (val >= 0.12) return 'text-emerald-600'; if (val >= 0.05) return 'text-yellow-600'; return 'text-red-600' }
  const getDebtColor = (val: unknown) => { if (val == null || typeof val !== 'number') return 'text-gray-900'; if (val <= 0.3) return 'text-green-600'; if (val <= 0.7) return 'text-emerald-600'; if (val <= 1.5) return 'text-yellow-600'; return 'text-red-600' }
  const getInterestColor = (val: unknown) => { if (val == null || typeof val !== 'number') return 'text-gray-900'; if (val >= 10) return 'text-green-600'; if (val >= 5) return 'text-emerald-600'; if (val >= 2) return 'text-yellow-600'; return 'text-red-600' }

  const hasData = metrics.roe != null || metrics.roic != null || metrics.debt_to_equity != null
  if (!hasData) return null

  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
      <h2 className="text-xl font-bold text-gray-900 mb-4">Financial Health</h2>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div>
          <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-3">Returns</h3>
          <div className="space-y-2">
            <div className="flex justify-between items-center py-1.5 border-b border-gray-50"><span className="text-sm text-gray-600">ROE</span><span className={`font-semibold text-sm ${getRoeColor(metrics.roe)}`}>{formatPct(metrics.roe)}</span></div>
            <div className="flex justify-between items-center py-1.5 border-b border-gray-50"><span className="text-sm text-gray-600">ROIC</span><span className={`font-semibold text-sm ${getRoeColor(metrics.roic)}`}>{formatPct(metrics.roic)}</span></div>
            <div className="flex justify-between items-center py-1.5 border-b border-gray-50"><span className="text-sm text-gray-600">Owner Earnings/Share</span><span className="font-semibold text-sm text-gray-900">{metrics.owner_earnings_per_share != null && typeof metrics.owner_earnings_per_share === 'number' ? formatCurrency(metrics.owner_earnings_per_share) : 'N/A'}</span></div>
          </div>
        </div>
        <div>
          <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-3">Debt & Liquidity</h3>
          <div className="space-y-2">
            <div className="flex justify-between items-center py-1.5 border-b border-gray-50"><span className="text-sm text-gray-600">Debt/Equity</span><span className={`font-semibold text-sm ${getDebtColor(metrics.debt_to_equity)}`}>{formatRatio(metrics.debt_to_equity)}</span></div>
            <div className="flex justify-between items-center py-1.5 border-b border-gray-50"><span className="text-sm text-gray-600">Interest Coverage</span><span className={`font-semibold text-sm ${getInterestColor(metrics.interest_coverage)}`}>{formatMultiple(metrics.interest_coverage)}</span></div>
            <div className="flex justify-between items-center py-1.5 border-b border-gray-50"><span className="text-sm text-gray-600">Current Ratio</span><span className="font-semibold text-sm text-gray-900">{formatRatio(metrics.current_ratio)}</span></div>
          </div>
        </div>
        <div>
          <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-3">Cash Generation</h3>
          <div className="space-y-2">
            <div className="flex justify-between items-center py-1.5 border-b border-gray-50"><span className="text-sm text-gray-600">Free Cash Flow</span><span className="font-semibold text-sm text-gray-900">{metrics.free_cash_flow != null && typeof metrics.free_cash_flow === 'number' ? formatCurrency(metrics.free_cash_flow) : 'N/A'}</span></div>
            <div className="flex justify-between items-center py-1.5 border-b border-gray-50"><span className="text-sm text-gray-600">Owner Earnings Yield</span><span className="font-semibold text-sm text-gray-900">{formatPct(metrics.owner_earnings_yield)}</span></div>
          </div>
        </div>
        <div>
          <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-3">Per Share</h3>
          <div className="space-y-2">
            <div className="flex justify-between items-center py-1.5 border-b border-gray-50"><span className="text-sm text-gray-600">Book Value/Share</span><span className="font-semibold text-sm text-gray-900">{metrics.book_value_per_share != null && typeof metrics.book_value_per_share === 'number' ? formatCurrency(metrics.book_value_per_share) : 'N/A'}</span></div>
            <div className="flex justify-between items-center py-1.5 border-b border-gray-50"><span className="text-sm text-gray-600">Net Cash/Share{cashNote && <span className="block text-xs text-gray-500">{cashNote}</span>}</span><span className="font-semibold text-sm text-gray-900">{metrics.net_cash_per_share != null && typeof metrics.net_cash_per_share === 'number' ? formatCurrency(metrics.net_cash_per_share) : 'N/A'}</span></div>
          </div>
        </div>
      </div>
    </div>
  )
}

// ============================================================================
// Growth & Value Metrics Card
// ============================================================================

function GrowthValueCard({ stock }: { stock: NonNullable<Awaited<ReturnType<typeof getStockAnalysis>>> }) {
  const metrics = stock.all_metrics || {}
  const formatPct = (val: unknown) => { if (val == null || typeof val !== 'number' || !isFinite(val)) return 'N/A'; return `${(val * 100).toFixed(1)}%` }
  const formatRatio2 = (val: unknown) => { if (val == null || typeof val !== 'number' || !isFinite(val)) return 'N/A'; return val.toFixed(2) }
  const formatScore = (val: unknown) => { if (val == null || typeof val !== 'number' || !isFinite(val)) return 'N/A'; return `${val.toFixed(0)}/100` }
  const getPegColor = (val: unknown) => { if (val == null || typeof val !== 'number') return 'text-gray-900'; if (val < 0.5) return 'text-green-600'; if (val <= 1.0) return 'text-emerald-600'; if (val <= 2.0) return 'text-yellow-600'; return 'text-red-600' }

  const hasData = metrics.pe_ratio != null || metrics.peg_ratio != null || metrics.earnings_yield != null || metrics.sales_cagr != null
  if (!hasData) return null

  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
      <h2 className="text-xl font-bold text-gray-900 mb-4">Growth & Value Metrics</h2>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div>
          <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-3">Value Ratios</h3>
          <div className="space-y-2">
            <div className="flex justify-between items-center py-1.5 border-b border-gray-50"><span className="text-sm text-gray-600">P/E Ratio</span><span className="font-semibold text-sm text-gray-900">{formatRatio2(metrics.pe_ratio)}</span></div>
            <div className="flex justify-between items-center py-1.5 border-b border-gray-50"><span className="text-sm text-gray-600">P/B Ratio</span><span className="font-semibold text-sm text-gray-900">{formatRatio2(metrics.pb_ratio)}</span></div>
            <div className="flex justify-between items-center py-1.5 border-b border-gray-50"><span className="text-sm text-gray-600">PEG Ratio</span><span className={`font-semibold text-sm ${getPegColor(metrics.peg_ratio)}`}>{formatRatio2(metrics.peg_ratio)}</span></div>
            <div className="flex justify-between items-center py-1.5 border-b border-gray-50"><span className="text-sm text-gray-600">Graham Score</span><span className="font-semibold text-sm text-gray-900">{metrics.graham_score != null && typeof metrics.graham_score === 'number' ? `${metrics.graham_score}/7` : 'N/A'}</span></div>
          </div>
        </div>
        <div>
          <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-3">Magic Formula</h3>
          <div className="space-y-2">
            <div className="flex justify-between items-center py-1.5 border-b border-gray-50"><span className="text-sm text-gray-600">Earnings Yield</span><span className="font-semibold text-sm text-gray-900">{formatPct(metrics.earnings_yield)}</span></div>
            <div className="flex justify-between items-center py-1.5 border-b border-gray-50"><span className="text-sm text-gray-600">Return on Capital</span><span className="font-semibold text-sm text-gray-900">{formatPct(metrics.return_on_capital)}</span></div>
            {metrics.lynch_category != null && (
              <div className="flex justify-between items-center py-1.5 border-b border-gray-50"><span className="text-sm text-gray-600">Lynch Category</span><span className="font-semibold text-sm text-gray-900">{String(metrics.lynch_category)}</span></div>
            )}
          </div>
        </div>
        <div>
          <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-3">Growth (Fisher)</h3>
          <div className="space-y-2">
            <div className="flex justify-between items-center py-1.5 border-b border-gray-50"><span className="text-sm text-gray-600">Sales CAGR</span><span className="font-semibold text-sm text-gray-900">{formatPct(metrics.sales_cagr)}</span></div>
            <div className="flex justify-between items-center py-1.5 border-b border-gray-50"><span className="text-sm text-gray-600">Margin Trend</span><span className="font-semibold text-sm text-gray-900">{metrics.margin_trend != null ? String(metrics.margin_trend) : 'N/A'}</span></div>
            <div className="flex justify-between items-center py-1.5 border-b border-gray-50"><span className="text-sm text-gray-600">Growth Quality</span><span className="font-semibold text-sm text-gray-900">{formatScore(metrics.growth_quality_score)}</span></div>
          </div>
        </div>
        <div>
          <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-3">Earnings</h3>
          <div className="space-y-2">
            <div className="flex justify-between items-center py-1.5 border-b border-gray-50"><span className="text-sm text-gray-600">EPS</span><span className="font-semibold text-sm text-gray-900">{metrics.eps != null && typeof metrics.eps === 'number' ? formatCurrency(metrics.eps) : 'N/A'}</span></div>
            <div className="flex justify-between items-center py-1.5 border-b border-gray-50"><span className="text-sm text-gray-600">Earnings Growth</span><span className={`font-semibold text-sm ${typeof metrics.earnings_growth === 'number' && metrics.earnings_growth < 0 ? 'text-red-600' : 'text-gray-900'}`}>{formatPct(metrics.earnings_growth)}</span></div>
            <div className="flex justify-between items-center py-1.5 border-b border-gray-50"><span className="text-sm text-gray-600">Earnings to Equity</span><span className="font-semibold text-sm text-gray-900">{formatPct(metrics.earnings_equity)}</span></div>
            {metrics.earnings_classification != null && (
              <div className="flex justify-between items-center py-1.5 border-b border-gray-50"><span className="text-sm text-gray-600">Earnings Pattern</span><span className={`font-semibold text-sm px-2 py-0.5 rounded ${metrics.earnings_classification === 'Steady Compounder' ? 'bg-green-100 text-green-700' : metrics.earnings_classification === 'Cyclical' ? 'bg-yellow-100 text-yellow-700' : metrics.earnings_classification === 'Turnaround' ? 'bg-blue-100 text-blue-700' : metrics.earnings_classification === 'Distressed' ? 'bg-red-100 text-red-700' : 'bg-gray-100 text-gray-700'}`}>{String(metrics.earnings_classification)}</span></div>
            )}
            {metrics.earnings_cv != null && typeof metrics.earnings_cv === 'number' && (
              <div className="flex justify-between items-center py-1.5 border-b border-gray-50"><span className="text-sm text-gray-600">Earnings Volatility (CV)</span><span className={`font-semibold text-sm ${metrics.earnings_cv < 0.3 ? 'text-green-600' : metrics.earnings_cv < 0.8 ? 'text-yellow-600' : 'text-red-600'}`}>{(metrics.earnings_cv as number).toFixed(2)}</span></div>
            )}
            {metrics.projection_method != null && (
              <div className="flex justify-between items-center py-1.5 border-b border-gray-50"><span className="text-sm text-gray-600">Projection Method</span><span className="font-semibold text-sm text-gray-700 capitalize">{String(metrics.projection_method)}</span></div>
            )}
            {metrics.projection_r_squared != null && typeof metrics.projection_r_squared === 'number' && (
              <div className="flex justify-between items-center py-1.5 border-b border-gray-50"><span className="text-sm text-gray-600">Projection Fit (R²)</span><span className={`font-semibold text-sm ${metrics.projection_r_squared >= 0.7 ? 'text-green-600' : metrics.projection_r_squared >= 0.3 ? 'text-yellow-600' : 'text-red-600'}`}>{(metrics.projection_r_squared as number).toFixed(2)}</span></div>
            )}
            {metrics.years_of_history != null && (
              <div className="flex justify-between items-center py-1.5 border-b border-gray-50"><span className="text-sm text-gray-600">History Depth</span><span className={`font-semibold text-sm ${(metrics.years_of_history as number) >= 10 ? 'text-green-600' : (metrics.years_of_history as number) >= 5 ? 'text-yellow-600' : 'text-red-600'}`}>{String(metrics.years_of_history)} years</span></div>
            )}
            {metrics.data_source != null && (
              <div className="flex justify-between items-center py-1.5 border-b border-gray-50"><span className="text-sm text-gray-600">Data Source</span><span className="font-semibold text-sm text-gray-700">{String(metrics.data_source)}</span></div>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
