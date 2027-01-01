import { formatMosee } from '@/types/mosee'

export interface SnapshotData {
  // Metric tiles
  moseeScore: number | null
  marketCap: number | null
  currentPrice: number | null
  /** Per share. */
  valuationConservative: number | null
  valuationBase: number | null
  valuationOptimistic: number | null
  /** What is paid for each 1 of value, ready to show. */
  cost: { text: string; color: string }
  buyPrice: number | null
  caveat: string | null
  earningsEquity: number | null
  ownerEarningsYield: number | null
  qualityGrade: string | null
  qualityScore: number | null
  // 52-week range
  fiftyTwoWeekHigh: number | null
  fiftyTwoWeekLow: number | null
}

export function SnapshotSection({ data }: { data: SnapshotData }) {
  const yearsToPayback = data.earningsEquity && data.earningsEquity > 0
    ? Math.min(1 / data.earningsEquity, 999)
    : null

  return (
    <div className="bg-white rounded-2xl shadow-sm p-4 sm:p-6 mb-6">
      <h2 className="text-xl font-bold text-gray-900 mb-5">Snapshot</h2>

      {/* Row 1: Metric tiles */}
      <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-4 mb-6">
        <MetricTile
          label="MOSEE"
          value={formatMosee(data.moseeScore)}
          sublabel={data.moseeScore != null ? '1 = priced correctly' : 'No score'}
        />
        <MetricTile
          label="Market Cap"
          value={formatCompact(data.marketCap)}
        />
        <MetricTile
          label="Worth a share"
          value={data.valuationBase != null ? formatPrice(data.valuationBase) : '—'}
          sublabel={data.valuationConservative != null && data.valuationOptimistic != null
            ? `${formatPrice(data.valuationConservative)} to ${formatPrice(data.valuationOptimistic)}` : undefined}
        />
        <MetricTile
          label="Per €1 of value"
          value={data.cost.text}
          sublabel={data.buyPrice ? `Buy up to ${formatPrice(data.buyPrice)}` : undefined}
          color={data.cost.color}
        />
        <MetricTile
          label="Years to Payback"
          value={yearsToPayback != null ? `${yearsToPayback.toFixed(1)}` : 'N/A'}
          sublabel="years"
          color={
            yearsToPayback != null && yearsToPayback <= 15 ? 'text-green-600'
              : yearsToPayback != null && yearsToPayback <= 25 ? 'text-yellow-600'
                : yearsToPayback != null ? 'text-red-500' : undefined
          }
        />
        <MetricTile
          label="Earnings Yield"
          value={data.ownerEarningsYield != null ? `${(data.ownerEarningsYield * 100).toFixed(1)}%` : 'N/A'}
          color={
            data.ownerEarningsYield != null && data.ownerEarningsYield >= 0.08 ? 'text-green-600'
              : data.ownerEarningsYield != null && data.ownerEarningsYield >= 0.04 ? 'text-yellow-600'
                : data.ownerEarningsYield != null ? 'text-red-500' : undefined
          }
        />
        <MetricTile
          label="Quality"
          value={data.qualityGrade || 'N/A'}
          sublabel={data.qualityScore != null ? `${Math.floor(data.qualityScore)}/100` : undefined}
          color={
            data.qualityGrade === 'A' || data.qualityGrade === 'B' ? 'text-green-600'
              : data.qualityGrade === 'C' ? 'text-yellow-600'
                : data.qualityGrade === 'D' || data.qualityGrade === 'F' ? 'text-red-500' : undefined
          }
        />
      </div>

      {data.caveat && <p className="text-sm text-orange-700 bg-orange-50 rounded-lg px-3 py-2 mb-6">{data.caveat}</p>}

      <FiftyTwoWeekRange low={data.fiftyTwoWeekLow} high={data.fiftyTwoWeekHigh} current={data.currentPrice} />
    </div>
  )
}

// --- Metric Tile ---

function MetricTile({
  label,
  value,
  sublabel,
  color,
}: {
  label: string
  value: string
  sublabel?: string
  color?: string
}) {
  return (
    <div className="text-center px-2">
      <div className="text-sm text-gray-500 mb-1">{label}</div>
      <div className={`text-2xl font-bold ${color || 'text-gray-900'} leading-tight`}>
        {value}
      </div>
      {sublabel && (
        <div className="text-xs text-gray-400 mt-0.5">{sublabel}</div>
      )}
    </div>
  )
}

// --- 52-Week Range ---

function FiftyTwoWeekRange({
  low,
  high,
  current,
}: {
  low: number | null
  high: number | null
  current: number | null
}) {
  if (low == null || high == null || current == null || high <= low) return null
  const share = Math.max(0, Math.min(1, (current - low) / (high - low))) * 100

  return (
    <div>
      <p className="mb-3 text-sm text-gray-500">Price over the past year</p>
      <div className="relative mx-2 h-1.5 rounded-full bg-gray-200">
        <div className="absolute top-1/2 h-4 w-4 -translate-x-1/2 -translate-y-1/2 rounded-full bg-gray-900 ring-4 ring-white" style={{ left: `${share}%` }} />
      </div>
      <div className="mt-3 flex justify-between text-sm text-gray-500">
        <span>Low <span className="font-medium text-gray-900">{formatPrice(low)}</span></span>
        <span>Now <span className="font-medium text-gray-900">{formatPrice(current)}</span></span>
        <span>High <span className="font-medium text-gray-900">{formatPrice(high)}</span></span>
      </div>
    </div>
  )
}

// --- Helpers ---

function formatCompact(val: number | null | undefined): string {
  if (val == null || !isFinite(val)) return 'N/A'
  const abs = Math.abs(val)
  if (abs >= 1e12) return `$${(val / 1e12).toFixed(1)}T`
  if (abs >= 1e9) return `$${(val / 1e9).toFixed(1)}B`
  if (abs >= 1e6) return `$${(val / 1e6).toFixed(0)}M`
  if (abs >= 1e3) return `$${(val / 1e3).toFixed(0)}K`
  return `$${val.toFixed(0)}`
}

function formatPrice(val: number | null | undefined): string {
  if (val == null || !isFinite(val)) return 'N/A'
  if (Math.abs(val) >= 1000) return `$${val.toLocaleString('en-US', { maximumFractionDigits: 0 })}`
  return `$${val.toFixed(2)}`
}
