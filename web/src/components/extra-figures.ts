import { extraFields, type Filters } from '@/lib/stock-filters'
import type { SortField } from '@/lib/stock-sort'
import { DOUBLER_RETURN, formatPercent, type ListStock } from '@/types/mosee'

export interface ExtraFigure {
  field: SortField
  label: string
  text: (stock: ListStock) => string
  className?: (stock: ListStock) => string | undefined
}

const FIGURES: ExtraFigure[] = [
  {
    field: 'implied_return',
    label: 'Return/yr',
    text: s => (s.implied_annual_return != null ? formatPercent(s.implied_annual_return) : '—'),
    className: s => (s.implied_annual_return != null && s.implied_annual_return >= DOUBLER_RETURN ? 'font-medium text-green-600' : undefined),
  },
  {
    field: 'qc_low',
    label: 'QC',
    // Out of 100 only once a person has added the last 10 points.
    text: s => (s.qc_total != null ? `${s.qc_total.toFixed(0)}/100` : s.qc_low != null ? `${s.qc_low.toFixed(0)}/90` : '—'),
  },
  {
    field: 'qc_drawdown',
    label: 'Drawdown',
    text: s => (s.qc_drawdown != null ? `−${(s.qc_drawdown * 100).toFixed(0)}%` : '—'),
  },
  {
    field: 'confidence',
    label: 'Confidence',
    text: s => (s.confidence_score != null ? s.confidence_score.toFixed(0) : '—'),
  },
]

/** Columns for the figures the filters in use depend on. */
export function extraFigures(filters: Filters): ExtraFigure[] {
  const fields = extraFields(filters)
  return FIGURES.filter(figure => fields.includes(figure.field))
}
