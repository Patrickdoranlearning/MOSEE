'use client'

import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, ReferenceLine, ResponsiveContainer, XAxis, YAxis } from 'recharts'

export interface YearValue {
  year: number
  value: number
}
export interface YearSeries {
  name: string
  values: YearValue[]
}

const COLOURS = ['#2f55d4', '#0d9f8f', '#d97706', '#a855f7']
const AXIS = 54
/** More labels than this under the bars run into each other on a phone. */
const MOST_LABELS = 10

/** 'money' is in dollars, 'share' is a fraction shown as %, 'count' has no unit. */
type Unit = 'money' | 'share' | 'count' | { currency: string | null }

interface YearChartProps {
  title: string
  /** Up to four. They keep their colours and order. */
  series: YearSeries[]
  unit?: Unit
  /** One figure for the picked year, above the bars: a series, or the second as a share of the first. */
  note?: { label: string; of: number | 'share' }
  /** A line of plain text above the bars. */
  text?: string
  empty?: string
}

/** Figures side by side for each year. Tapping a year shows its amounts below. */
export function YearChart({ title, series, unit = 'money', note, text, empty = 'No figures for this company.' }: YearChartProps) {
  const [picked, setPicked] = useState<number | null>(null)
  const years = [...new Set(series.flatMap(({ values }) => values.map(({ year }) => year)))].sort((a, b) => a - b)
  const year = picked !== null && years.includes(picked) ? picked : years[years.length - 1]
  const amount = (i: number, of: number) => series[i].values.find(value => value.year === of)?.value ?? null
  const data = years.map(each => ({ year: each, ...Object.fromEntries(series.map((_, i) => [`s${i}`, amount(i, each)])) }))

  // The picked year is always named, and the labels too close to it step aside.
  const step = Math.ceil(years.length / MOST_LABELS)
  const at = years.indexOf(year)
  const named = (i: number) => i === at || ((years.length - 1 - i) % step === 0 && Math.abs(i - at) >= step)

  const figure = () => {
    if (note?.of !== 'share') return show(amount(note?.of ?? 0, year), unit)
    const [whole, part] = [amount(0, year), amount(1, year)]
    return whole !== null && whole > 0 && part !== null ? show(part / whole, 'share') : '—'
  }

  return (
    <section className="min-w-0 rounded-2xl bg-white p-4 shadow-sm sm:p-6">
      <h2 className="text-lg font-bold text-gray-900">{title}</h2>
      {text && <p className="mt-1 text-sm text-gray-500">{text}</p>}
      {years.length === 0 ? <p className="py-10 text-center text-sm text-gray-500">{empty}</p> : (<>
        {note && <p className="mt-1 text-sm text-gray-500">{note.label} <span className="font-medium text-gray-900">{figure()}</span></p>}
        <div className="mt-3 h-44 sm:h-52" aria-hidden>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data} margin={{ top: 6, right: 0, bottom: 0, left: 0 }} barGap={2} barCategoryGap="24%" accessibilityLayer={false}
              onClick={state => state?.activeLabel != null && setPicked(Number(state.activeLabel))}>
              <CartesianGrid vertical={false} stroke="#f3f4f6" />
              <XAxis dataKey="year" hide />
              <YAxis orientation="right" width={AXIS} tickCount={4} axisLine={false} tickLine={false} tick={{ fontSize: 12, fill: '#6b7280' }}
                tickFormatter={(value: number) => tick(value, unit)} />
              <ReferenceLine y={0} stroke="#d1d5db" />
              {series.map(({ name }, i) => (
                <Bar key={name} dataKey={`s${i}`} fill={COLOURS[i]} radius={[4, 4, 0, 0]} maxBarSize={22} isAnimationActive={false} />
              ))}
            </BarChart>
          </ResponsiveContainer>
        </div>
        <div role="group" aria-label="Year" className="flex" style={{ marginRight: AXIS }}>
          {years.map((each, i) => (
            <button key={each} type="button" aria-label={String(each)} aria-pressed={each === year} onClick={() => setPicked(each)} className={`group flex min-w-0 flex-1 justify-center py-2 ${years.length > 7 ? 'text-[0.65rem]' : 'text-sm'}`}>
              {/* Wider than its button when there are many years, so a tap must go through to the button below. */}
              <span className={`pointer-events-none shrink-0 rounded-md py-1 ${named(i) ? '' : 'invisible group-focus-visible:visible group-focus-visible:relative group-focus-visible:z-10 group-focus-visible:bg-white'} ${years.length > 7 ? 'px-0.5' : 'px-1'} ${each === year ? 'bg-blue-100 font-medium text-gray-900' : 'text-gray-500'}`}>
                {years.length > 5 ? `’${String(each).slice(2)}` : each}
              </span>
            </button>
          ))}
        </div>
        <dl className="mt-3 flex flex-wrap gap-x-8 gap-y-3 text-sm">
          {series.map(({ name }, i) => (
            <div key={name}>
              <dt className="flex items-center gap-1.5 text-gray-700">
                <span aria-hidden className="h-2 w-2 rounded-sm" style={{ backgroundColor: COLOURS[i] }} />{name}
              </dt>
              <dd className="font-medium text-gray-900">{show(amount(i, year), unit)}</dd>
              {series.length <= 2 && unit !== 'share' && <dd className="text-xs text-gray-500">{change(amount(i, year), amount(i, year - 1), year - 1)}</dd>}
            </div>
          ))}
        </dl>
      </>)}
    </section>
  )
}

/** "+5.2% on 2024". Not said when either is below zero: a percentage means nothing then. */
function change(now: number | null, before: number | null, year: number): string | null {
  if (now === null || before === null || now < 0 || before <= 0) return null
  const share = (now / before - 1) * 100
  return `${share < 0 ? '−' : '+'}${Math.abs(share).toFixed(1)}% on ${year}`
}

function scaled(size: number): [number, string] {
  if (size >= 1e12) return [size / 1e12, 'T']
  if (size >= 1e9) return [size / 1e9, 'B']
  if (size >= 1e6) return [size / 1e6, 'M']
  return size >= 1e3 ? [size / 1e3, 'K'] : [size, '']
}

function tick(value: number, unit: Unit): string {
  const sign = value < 0 ? '−' : ''
  if (unit === 'share') return `${sign}${Math.round(Math.abs(value) * 100)}%`
  const [size, letter] = scaled(Math.abs(value))
  return `${sign}${Number(size.toFixed(size >= 100 ? 0 : size >= 1 ? 1 : 2))}${letter}`
}

function show(value: number | null, unit: Unit): string {
  if (value === null || !Number.isFinite(value)) return '—'
  const sign = value < 0 ? '−' : ''
  if (unit === 'share') return `${sign}${(Math.abs(value) * 100).toFixed(1)}%`
  const [size, letter] = scaled(Math.abs(value))
  // A dividend of a fraction of a cent still shows.
  const digits = typeof unit === 'object' && size > 0 && size < 1 ? 4 : 2
  const before = unit === 'money' ? '$' : typeof unit === 'object' && unit.currency ? `${unit.currency} ` : ''
  return `${sign}${before}${size.toFixed(digits)}${letter}`
}
