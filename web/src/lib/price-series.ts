/** Daily closes as they are stored (one row a year), turned into the points of a price chart. */

export interface PriceYear {
  year: number
  /** Days of the year, 1 is 1 January. */
  days: number[]
  closes: number[]
}

export interface PricePoint {
  /** YYYY-MM-DD, or YYYY-MM for a month. */
  date: string
  price: number
}

export const RANGES = [
  { label: '1M', months: 1, past: 'Past month' }, { label: '6M', months: 6, past: 'Past 6 months' },
  { label: '1Y', months: 12, past: 'Past year' }, { label: '5Y', months: 60, past: 'Past 5 years' },
  { label: 'Max', months: null, past: 'All prices' },
] as const
export type Range = (typeof RANGES)[number]

export function toPoints(years: PriceYear[]): PricePoint[] {
  return [...years].sort((a, b) => a.year - b.year).flatMap(({ year, days, closes }) =>
    days.map((day, i) => ({ date: new Date(Date.UTC(year, 0, day)).toISOString().slice(0, 10), price: closes[i] })))
    .filter(point => Number.isFinite(point.price) && point.price > 0)
}

/** The points of the last `months`, counted back from the newest price. */
export function lastMonths(points: PricePoint[], months: number | null): PricePoint[] {
  const newest = points.at(-1)
  if (months === null || !newest) return points
  const from = new Date(newest.date)
  const day = from.getUTCDate()
  from.setUTCMonth(from.getUTCMonth() - months)
  // One month before 31 March is the end of February, not 3 March.
  if (from.getUTCDate() !== day) from.setUTCDate(0)
  const start = from.toISOString().slice(0, newest.date.length)
  return points.filter(point => point.date >= start)
}

/**
 * At most about `most` points: a phone cannot show more. Keeps the first, the newest, and the
 * lowest and highest of each stretch, so no peak disappears from the line.
 */
export function thin(points: PricePoint[], most = 300): PricePoint[] {
  if (points.length <= most) return points
  const size = Math.ceil(points.length / (most / 2))
  const keep = new Set([0, points.length - 1])
  for (let start = 0; start < points.length; start += size) {
    let [low, high] = [start, start]
    for (let i = start; i < Math.min(start + size, points.length); i++) {
      if (points[i].price < points[low].price) low = i
      if (points[i].price > points[high].price) high = i
    }
    keep.add(low).add(high)
  }
  return points.filter((_, i) => keep.has(i))
}
