import { VERDICT_PRIORITY, type ListStock } from '../types/mosee.ts'
import { costPerOne } from './buy-range.ts'
import { CAP_SIZES, capSizeLabel } from './cap-size.ts'

export const GRADES = ['A+', 'A', 'B', 'C', 'D', 'F'] as const

const place = (order: readonly string[], value: string | null) => {
  const index = value ? order.indexOf(value) : -1
  return index < 0 ? null : index
}

type SortValue = string | number | null

// What each heading sorts by, and which end is the better one: a first click shows that end.
const SORTS = {
  ticker: { best: 'asc', value: s => s.ticker },
  analyzed: { best: 'asc', value: s => (s.analyzed === false ? 1 : 0) },
  verdict: { best: 'asc', value: s => (s.verdict ? VERDICT_PRIORITY[s.verdict] ?? null : null) },
  quality: { best: 'asc', value: s => place(GRADES, s.quality_grade) },
  price: { best: 'desc', value: s => s.current_price },
  mosee: { best: 'desc', value: s => s.mosee_score },
  mos: { best: 'asc', value: s => costPerOne(s) },
  industry: { best: 'asc', value: s => s.industry },
  country: { best: 'asc', value: s => s.country },
  cap_size: { best: 'asc', value: s => place(CAP_SIZES, capSizeLabel(s.cap_size)) },
  fair_value: { best: 'desc', value: s => s.valuation_base },
  implied_return: { best: 'desc', value: s => s.implied_annual_return },
  confidence: { best: 'desc', value: s => s.confidence_score },
  analysis_date: { best: 'desc', value: s => s.analysis_date },
  qc_low: { best: 'desc', value: s => s.qc_low },
  qc_drawdown: { best: 'desc', value: s => s.qc_drawdown },
} satisfies Record<string, { best: 'asc' | 'desc'; value: (stock: ListStock) => SortValue }>

export type SortField = keyof typeof SORTS
export interface Sort {
  field: SortField
  direction: 'asc' | 'desc'
}

export const isSortField = (name: string): name is SortField => Object.hasOwn(SORTS, name)
export const bestFirst = (field: SortField): Sort => ({ field, direction: SORTS[field].best as Sort['direction'] })

/** Stocks without the figure go last in both directions. Ties keep the order they came in. */
export function sortStocks<T extends ListStock>(stocks: T[], { field, direction }: Sort): T[] {
  const value: (stock: ListStock) => SortValue = SORTS[field].value
  const sign = direction === 'asc' ? 1 : -1
  return stocks
    .map(stock => ({ stock, by: value(stock) }))
    .sort((a, b) => {
      if (a.by == null || b.by == null) return a.by == null ? (b.by == null ? 0 : 1) : -1
      if (typeof a.by === 'string' && typeof b.by === 'string') return sign * a.by.localeCompare(b.by)
      return sign * (Number(a.by) - Number(b.by))
    })
    .map(entry => entry.stock)
}
