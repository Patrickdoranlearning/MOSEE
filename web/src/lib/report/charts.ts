/** The report's charts, drawn straight onto the page. */

import { money, num, type YearValue } from './facts.ts'
import { GOOD, GREY, INK, LINE, SERIES, WASH, type Colour, type Page } from './page.ts'

interface Box { x: number; y: number; width: number; height: number }
export interface Series { name: string; points: YearValue[] }

/** Round axis steps that cover the figures, always including zero unless told otherwise. */
export function axisTicks(low: number, high: number, aim = 4): number[] {
  if (!(high > low)) return [low, low + 1]
  const rough = (high - low) / aim
  const power = 10 ** Math.floor(Math.log10(rough))
  const step = [1, 2, 2.5, 5, 10].map(m => m * power).find(s => s >= rough)!
  const first = Math.floor(low / step + 1e-9)
  const last = Math.ceil(high / step - 1e-9)
  return Array.from({ length: last - first + 1 }, (_, i) => (first + i) * step)
}

/** Put labels on the first row where they do not touch another. Returns the row for each. */
export function labelRows(labels: { x: number; width: number }[], gap = 2): number[] {
  const rows: { from: number; to: number }[][] = []
  return labels.map(({ x, width }) => {
    const from = x - width / 2 - gap / 2
    const to = x + width / 2 + gap / 2
    let row = rows.findIndex(taken => taken.every(t => to <= t.from || from >= t.to))
    if (row === -1) row = rows.push([]) - 1
    rows[row].push({ from, to })
    return row
  })
}

/** Price, buy price and the three values on one line. */
export function valueLine(page: Page, stock: {
  price: number; buy: number | null; cautious: number; middle: number; optimistic: number
}) {
  const { pdf, left, width } = page
  const { price, buy, cautious, middle, optimistic } = stock
  const max = Math.max(price, optimistic, buy ?? 0) * 1.08
  const at = (value: number) => left + (value / max) * width
  const top = page.y + 11
  const thick = 7

  page.fill(WASH)
  pdf.rect(left, top, width, thick, 'F')
  if (buy !== null && buy > 0) {
    page.fill([205, 235, 210])
    pdf.rect(left, top, at(buy) - left, thick, 'F')
  }
  page.fill([157, 200, 247])
  pdf.rect(at(cautious), top + 1.5, Math.max(at(optimistic) - at(cautious), 0.6), thick - 3, 'F')
  page.fill(SERIES[0])
  pdf.rect(at(middle) - 0.6, top + 0.5, 1.2, thick - 1, 'F')

  // The price: a dark line through the bar, named above it.
  page.rule(at(price), top - 2, at(price), top + thick + 1, INK, 0.7)
  page.fill(INK)
  pdf.triangle(at(price) - 1.6, top - 4, at(price) + 1.6, top - 4, at(price), top - 1.6, 'F')
  page.font(9.5, INK, 'bold')
  const name = `Price ${money(price)}`
  const half = page.textWidth(name) / 2
  page.put(name, Math.min(Math.max(at(price), left + half), left + width - half), top - 5.5, 'center')

  const marks = [
    ...(buy !== null && buy > 0 ? [{ value: buy, text: `Buy below ${money(buy)}`, colour: GOOD }] : []),
    { value: middle, text: `Middle ${money(middle)}`, colour: INK },
    { value: cautious, text: `Cautious ${money(cautious)}`, colour: GREY },
    { value: optimistic, text: `Optimistic ${money(optimistic)}`, colour: GREY },
  ]
  page.font(8.2, INK, 'bold')
  const placed = marks.map(mark => {
    const size = page.textWidth(mark.text)
    return { ...mark, width: size, x: Math.min(Math.max(at(mark.value), left + size / 2), left + width - size / 2) }
  })
  const rows = labelRows(placed)
  // Leader lines first, so no line crosses a label.
  placed.forEach((mark, i) => page.rule(at(mark.value), top + thick, at(mark.value), top + thick + 1.6 + rows[i] * 4.2, mark.colour, 0.25))
  placed.forEach((mark, i) => {
    const y = top + thick + 4.6 + rows[i] * 4.2
    page.fill([255, 255, 255])
    pdf.rect(mark.x - mark.width / 2 - 0.4, y - 2.8, mark.width + 0.8, 3.7, 'F')
    page.font(8.2, mark.colour, 'bold')
    page.put(mark.text, mark.x, y, 'center')
  })
  page.y = top + thick + 8 + Math.max(...rows) * 4.2
}

/** Each valuation method's low-to-high range, with the price running through all of them. */
export function methodRanges(page: Page, methods: { name: string; low: number; middle: number; high: number }[], price: number) {
  const { pdf, left, width } = page
  const labelWidth = 48
  const start = left + labelWidth
  const span = width - labelWidth - 4
  const ticks = axisTicks(0, Math.max(price, ...methods.map(m => m.high)))
  const max = ticks[ticks.length - 1]
  const at = (value: number) => start + (Math.max(0, value) / max) * span
  const row = 7
  const top = page.y + 6
  const bottom = top + methods.length * row

  for (const tick of ticks) {
    page.rule(at(tick), top, at(tick), bottom, LINE, 0.15)
    page.font(7, GREY)
    page.put(axisMoney(tick), at(tick), bottom + 3.5, 'center')
  }
  methods.forEach((method, i) => {
    const y = top + i * row + row / 2
    page.font(8.5)
    page.put(page.fit(method.name, labelWidth - 3), left, y + 1)
    page.fill([157, 200, 247])
    pdf.roundedRect(at(method.low), y - 1.6, Math.max(at(method.high) - at(method.low), 1.2), 3.2, 0.8, 0.8, 'F')
    page.fill(SERIES[0])
    pdf.rect(at(method.middle) - 0.5, y - 2.2, 1, 4.4, 'F')
  })
  page.rule(at(price), top - 1, at(price), bottom, INK, 0.6)
  page.font(8, INK, 'bold')
  const name = `Price ${money(price)}`
  const half = page.textWidth(name) / 2
  page.put(name, Math.min(Math.max(at(price), start + half), left + width - half), top - 2.2, 'center')
  page.y = bottom + 9
}

/** Score bars out of 100, with the reason beside each. */
export function scoreBars(page: Page, rows: { name: string; score: number; detail: string; hasData: boolean }[]) {
  const { pdf, left, width } = page
  const barAt = left + 50
  const barWidth = 45
  const noteAt = barAt + barWidth + 14
  for (const row of rows) {
    page.font(8)
    const notes = page.wrap(row.hasData ? row.detail : 'No data, so counted as neutral', left + width - noteAt)
    const height = Math.max(6, notes.length * 3.4 + 2)
    page.need(height)
    const y = page.y + height / 2
    page.font(8.8, INK)
    page.put(page.fit(row.name, 48), left, y + 1)
    const score = Math.min(100, Math.max(0, row.score))
    page.fill([232, 236, 241])
    pdf.roundedRect(barAt, y - 1.4, barWidth, 2.8, 1, 1, 'F')
    page.fill(row.hasData ? SERIES[0] : [170, 176, 184])
    if (score >= 3) pdf.roundedRect(barAt, y - 1.4, (score / 100) * barWidth, 2.8, 1, 1, 'F')
    page.font(8.8, INK, 'bold')
    page.put(row.score.toFixed(0), barAt + barWidth + 9, y + 1, 'right')
    page.font(8, GREY)
    pdf.text(notes, noteAt, y + 1 - (notes.length - 1) * 1.7, { lineHeightFactor: 1.2 })
    page.y += height
  }
}

/** An axis figure without empty decimals: $400m, $2.5bn, $0. */
export const axisMoney = (value: number) => money(value).replace(/(\.\d*?)0+(?=[a-z]*$)/, '$1').replace(/\.(?=[a-z]*$)/, '')
const axisPercent = (value: number) => `${Math.round(value * 100)}%`

/** A small chart of one to three series by year, bars or lines, in its own box. */
export function yearChart(page: Page, box: Box, title: string, all: Series[], { lines = false, share = false, format }: {
  lines?: boolean; share?: boolean; format?: (value: number) => string
} = {}) {
  const { pdf } = page
  const shown = all.map((s, i) => ({ ...s, colour: SERIES[i] })).filter(s => s.points.some(p => p.value !== 0))
  page.font(9, INK, 'bold')
  page.put(title, box.x, box.y + 3)
  const latest = Math.max(...shown.flatMap(s => s.points.map(p => p.year)))
  if (!shown.length) {
    page.font(8, GREY)
    page.put('No figures saved', box.x, box.y + 9)
    return
  }
  const first = Math.max(latest - 9, Math.min(...shown.flatMap(s => s.points.map(p => p.year))))
  const years = Array.from({ length: latest - first + 1 }, (_, i) => first + i)
  const show = format ?? (share ? axisPercent : axisMoney)

  let top = box.y + 7
  if (all.length > 1) {
    let x = box.x
    page.font(7.2, GREY)
    for (const s of shown) {
      page.fill(s.colour)
      pdf.rect(x, top - 1.4, 2.4, 2, 'F')
      page.put(s.name, x + 3.4, top + 0.4)
      x += page.textWidth(s.name) + 7
    }
    top += 3.5
  }
  const bottom = box.y + box.height - 5
  const values = shown.flatMap(s => s.points.filter(p => p.year >= first).map(p => p.value))
  // Margins can run off the scale in a year with almost no sales. Keep the rest readable.
  const floor = share ? Math.max(-1, Math.min(0, ...values)) : Math.min(0, ...values)
  const ceiling = share ? Math.min(1.5, Math.max(0, ...values)) : Math.max(0, ...values)
  if (values.some(value => value < floor || value > ceiling)) {
    page.font(7.2, GREY)
    page.put('Some years go off this scale', box.x + box.width, box.y + 3, 'right')
  }
  const ticks = axisTicks(floor, ceiling === floor ? floor + 1 : ceiling, 3)
  const low = ticks[0]
  const high = ticks[ticks.length - 1]
  const plotLeft = box.x + 13
  const plotWidth = box.width - 13
  const up = (value: number) => bottom - ((Math.min(high, Math.max(low, value)) - low) / (high - low)) * (bottom - top)

  for (const tick of ticks) {
    page.rule(plotLeft, up(tick), plotLeft + plotWidth, up(tick), Math.abs(tick) < 1e-9 ? [150, 156, 164] : LINE, 0.15)
    page.font(6.8, GREY)
    page.put(show(tick), plotLeft - 1.5, up(tick) + 0.9, 'right')
  }
  const slot = plotWidth / years.length
  const middle = (year: number) => plotLeft + (year - first + 0.5) * slot
  years.forEach(year => {
    page.font(6.8, GREY)
    page.put(years.length > 6 ? `'${String(year).slice(2)}` : String(year), middle(year), box.y + box.height - 1.2, 'center')
  })

  if (lines) {
    for (const s of shown) {
      const points = s.points.filter(p => p.year >= first)
      points.forEach((p, i) => {
        const next = points[i + 1]
        if (next && next.year === p.year + 1) page.rule(middle(p.year), up(p.value), middle(next.year), up(next.value), s.colour, 0.6)
        page.fill(s.colour)
        pdf.circle(middle(p.year), up(p.value), 0.7, 'F')
      })
    }
    return
  }
  const gap = 0.35
  const bar = Math.min(7, (slot * 0.72 - gap * (shown.length - 1)) / shown.length)
  const group = bar * shown.length + gap * (shown.length - 1)
  shown.forEach((s, i) => {
    page.fill(s.colour)
    for (const p of s.points) {
      if (p.year < first || p.value === 0) continue
      const y = Math.min(up(p.value), up(0))
      pdf.rect(middle(p.year) - group / 2 + i * (bar + gap), y, bar, Math.max(Math.abs(up(p.value) - up(0)), 0.2), 'F')
    }
  })
}

export interface MonthPrice { date: string; price: number }

export function monthPrices(value: unknown): MonthPrice[] {
  if (!Array.isArray(value)) return []
  return value.filter((p): p is MonthPrice =>
    typeof p?.date === 'string' && num(p?.price) !== null && p.price > 0).sort((a, b) => a.date.localeCompare(b.date))
}

/** The saved monthly prices, in the currency the stock trades in. */
export function priceChart(page: Page, box: Box, prices: MonthPrice[]) {
  const values = prices.map(p => p.price)
  const ticks = axisTicks(0, Math.max(...values), 4)
  const high = ticks[ticks.length - 1]
  const plotLeft = box.x + 13
  const plotWidth = box.width - 13
  const bottom = box.y + box.height - 5
  const up = (value: number) => bottom - (value / high) * (bottom - box.y - 2)
  const at = (i: number) => plotLeft + (i / (prices.length - 1)) * plotWidth

  for (const tick of ticks) {
    page.rule(plotLeft, up(tick), plotLeft + plotWidth, up(tick), LINE, 0.15)
    page.font(6.8, GREY)
    page.put(tick >= 1e6 ? axisMoney(tick).replace('$', '') : tick.toLocaleString('en-US', { maximumFractionDigits: 3 }), plotLeft - 1.5, up(tick) + 0.9, 'right')
  }
  const starts = prices.map((p, i) => ({ year: p.date.slice(0, 4), i })).filter(({ year, i }) => i > 0 && prices[i - 1].date.slice(0, 4) !== year)
  const every = Math.ceil(starts.length / 10)
  starts.filter((_, i) => i % every === 0).forEach(({ year, i }) => {
    page.font(6.8, GREY)
    page.put(year, Math.min(at(i), plotLeft + plotWidth - 3), box.y + box.height - 1.2, 'center')
  })
  page.pdf.setLineJoin('round')
  prices.slice(1).forEach((p, i) => page.rule(at(i), up(prices[i].price), at(i + 1), up(p.price), SERIES[0], 0.5))
}

export type { Colour }
