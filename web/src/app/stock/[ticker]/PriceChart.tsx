'use client'

import { useEffect, useId, useMemo, useState, type KeyboardEvent, type PointerEvent } from 'react'
import { lastMonths, RANGES, thin, toPoints, type PricePoint, type Range } from '@/lib/price-series'

const GREEN = '#059669'
const RED = '#be123c'
// The drawing is stretched to the width of the screen, so these are shares, not pixels.
const WIDE = 1000
const HIGH = 200
const ROOM = 18

/**
 * The price over time. Sliding a finger along the line shows that day's price in the heading.
 * Daily prices, with the stored monthly ones as a stand-in when those do not load.
 */
export function PriceChart({ ticker, monthly, currency }: { ticker: string; monthly: PricePoint[]; currency: string | null }) {
  const [daily, setDaily] = useState<{ points: PricePoint[]; currency: string | null } | null>(null)
  const [loading, setLoading] = useState(true)
  const [range, setRange] = useState<Range>(RANGES[2])
  const [picked, setPicked] = useState<number | null>(null)
  const fade = useId()

  useEffect(() => {
    let left = false
    fetch(`/api/price-history/${encodeURIComponent(ticker)}`, { signal: AbortSignal.timeout(20_000) })
      .then(async response => {
        if (!response.ok) throw new Error(`Prices failed (${response.status})`)
        const answer = await response.json()
        const points = toPoints(answer.years)
        if (!left && points.length > 1) setDaily({ points, currency: answer.currency })
      })
      .catch(() => {})
      .finally(() => {
        if (!left) setLoading(false)
      })
    return () => {
      left = true
    }
  }, [ticker])

  const all = daily?.points ?? monthly
  const unit = daily ? daily.currency : currency
  const { shown, low, high } = useMemo(() => {
    const inRange = lastMonths(all, range.months)
    const prices = inRange.map(point => point.price)
    return { shown: thin(inRange, 400), low: Math.min(...prices), high: Math.max(...prices) }
  }, [all, range])

  if (loading || shown.length < 2) {
    return (
      <Card>
        <p role={loading ? 'status' : undefined} className="flex h-80 items-center justify-center px-6 text-center text-sm text-gray-500">
          {loading ? 'Loading prices…' : 'No daily prices for this period. Try a longer one.'}
        </p>
        <Periods range={range} choose={setRange} />
      </Card>
    )
  }

  const first = shown[0]
  const at = Math.min(picked ?? shown.length - 1, shown.length - 1)
  const point = shown[at]
  const change = point.price - first.price
  const colour = shown[shown.length - 1].price >= first.price ? GREEN : RED
  const times = shown.map(each => Date.parse(each.date))
  const [start, length] = [times[0], times[times.length - 1] - times[0]]
  const x = (i: number) => ((times[i] - start) / length) * WIDE
  const y = (price: number) => (high === low ? HIGH / 2 : ROOM + ((high - price) / (high - low)) * (HIGH - 2 * ROOM))
  const top = (price: number) => `${(y(price) / HIGH) * 100}%`
  const line = shown.map((each, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)} ${y(each.price).toFixed(1)}`).join('')

  function follow(event: PointerEvent<HTMLDivElement>) {
    const box = event.currentTarget.getBoundingClientRect()
    const share = Math.min(1, Math.max(0, (event.clientX - box.left) / box.width))
    const time = start + share * length
    const next = Math.max(1, times.findIndex(each => each >= time))
    setPicked(time - times[next - 1] < times[next] - time ? next - 1 : next)
  }
  function step(event: KeyboardEvent) {
    const by = { ArrowLeft: -1, ArrowRight: 1 }[event.key]
    if (!by) return
    event.preventDefault()
    setPicked(Math.min(shown.length - 1, Math.max(0, at + by)))
  }

  return (
    <Card>
      <div className="px-4 sm:px-6">
        <BigPrice price={point.price} currency={unit} />
        <p className="mt-1 text-sm text-gray-500">
          {change < 0 ? '−' : '+'}{formatTradedPrice(Math.abs(change), unit)}{' '}
          <span style={{ color: change < 0 ? RED : GREEN }}>
            <span aria-hidden className="text-[0.65rem]">{change < 0 ? '▼' : '▲'}</span> {Math.abs((change / first.price) * 100).toFixed(2)}%
          </span>
          {' · '}{picked === null
            ? (first === all[0] ? `Since ${formatDay(first.date.slice(0, 7))}` : range.past)
            : formatDay(point.date)}
        </p>
      </div>

      {/* Sliding sideways reads the prices; up and down still scrolls the page. */}
      <div role="slider" tabIndex={0} aria-label="Price on each day" aria-valuemin={0} aria-valuemax={shown.length - 1} aria-valuenow={at}
        aria-valuetext={`${formatTradedPrice(point.price, unit)} on ${formatDay(point.date)}`}
        onPointerDown={follow} onPointerMove={follow} onPointerUp={event => event.pointerType !== 'mouse' && setPicked(null)}
        onPointerLeave={() => setPicked(null)} onPointerCancel={() => setPicked(null)} onKeyDown={step} onBlur={() => setPicked(null)}
        className="relative mt-4 h-56 cursor-crosshair touch-pan-y select-none overflow-hidden outline-offset-2 sm:h-72">
        <svg viewBox={`0 0 ${WIDE} ${HIGH}`} preserveAspectRatio="none" className="absolute inset-0 h-full w-full" aria-hidden>
          <defs>
            <linearGradient id={fade} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={colour} stopOpacity={0.22} />
              <stop offset="100%" stopColor={colour} stopOpacity={0} />
            </linearGradient>
          </defs>
          {[1, 2, 3, 4, 5, 6, 7].map(i => (
            <path key={i} d={`M${(i * WIDE) / 8} 0V${HIGH}`} stroke="#f3f4f6" strokeWidth={1} vectorEffect="non-scaling-stroke" />
          ))}
          {[1, 2, 3, 4].map(i => (
            <path key={i} d={`M0 ${(i * HIGH) / 5}H${WIDE}`} stroke="#f3f4f6" strokeWidth={1} vectorEffect="non-scaling-stroke" />
          ))}
          <path d={`${line}L${WIDE} ${HIGH}L0 ${HIGH}Z`} fill={`url(#${fade})`} />
          <path d={`M0 ${y(first.price)}H${WIDE}`} stroke="#9ca3af" strokeWidth={1} strokeDasharray="1 4" vectorEffect="non-scaling-stroke" />
          <path d={line} fill="none" stroke={colour} strokeWidth={1.75} strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
        </svg>
        {picked === null ? (<>
          <Label className="left-1" top={top(first.price)}>{formatPlain(first.price)}</Label>
          <Label className="right-1" top={top(high)}>{formatPlain(high)}</Label>
          <Label className="right-1" top={top(low)}>{formatPlain(low)}</Label>
        </>) : (<>
          <div className="absolute inset-y-0 w-px" style={{ left: `${(x(at) / WIDE) * 100}%`, backgroundColor: colour, opacity: 0.5 }} />
          <div className="absolute h-2.5 w-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full ring-2 ring-white"
            style={{ left: `${(x(at) / WIDE) * 100}%`, top: top(point.price), backgroundColor: colour }} />
        </>)}
      </div>
      <Periods range={range} choose={next => { setRange(next); setPicked(null) }} />
    </Card>
  )
}

function Card({ children }: { children: React.ReactNode }) {
  return (
    <section aria-label="Price" className="mb-6 overflow-hidden rounded-2xl bg-white pt-5 pb-3 shadow-sm">{children}</section>
  )
}

function Periods({ range, choose }: { range: Range; choose: (range: Range) => void }) {
  return (
    <div role="group" aria-label="Period" className="mt-2 flex justify-between gap-1 px-3 sm:justify-start sm:px-5">
      {RANGES.map(option => (
        <button key={option.label} type="button" aria-pressed={option === range} onClick={() => choose(option)}
          className={`min-w-14 rounded-full px-4 py-2.5 text-sm ${option === range ? 'bg-gray-100 font-semibold text-gray-900' : 'text-gray-500 hover:text-gray-900'}`}>
          {option.label}
        </button>
      ))}
    </div>
  )
}

function Label({ top, className, children }: { top: string; className: string; children: React.ReactNode }) {
  return (
    <span className={`absolute -translate-y-1/2 rounded-md bg-gray-100/85 px-2 py-0.5 text-xs text-gray-600 ${className}`} style={{ top }}>{children}</span>
  )
}

/** The cents are smaller, so the figure that matters is read first. */
function BigPrice({ price, currency }: { price: number; currency: string | null }) {
  return (
    <p className="font-bold tracking-tight text-gray-900">
      {priceFormat(price, currency).formatToParts(price).map(({ type, value }, i) => (
        <span key={i} className={type === 'decimal' || type === 'fraction' ? 'text-xl' : 'text-3xl'}>{value}</span>
      ))}
    </p>
  )
}

const formatDay = (date: string) => new Date(date).toLocaleDateString('en-GB', {
  // A month has no day to show.
  timeZone: 'UTC', ...(date.length > 7 && { day: 'numeric' }), month: 'long', year: 'numeric',
})

// The prices are in the currency the stock trades in, not dollars.
function priceFormat(price: number, currency: string | null): Intl.NumberFormat {
  const digits = Math.abs(price) >= 1000 ? 0 : 2
  return new Intl.NumberFormat('en-US', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
    ...(currency ? { style: 'currency' as const, currency } : {}),
  })
}
const formatTradedPrice = (price: number, currency: string | null) => priceFormat(price, currency).format(price)
const formatPlain = (price: number) => priceFormat(price, null).format(price)
