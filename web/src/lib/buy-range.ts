/**
 * The price against what MOSEE says a stock is worth, for every screen that shows it.
 * All of it comes from the rating's own figures and the limits that rating was made with.
 */

import { isInsurer, isMoseeWarned, OLD_RULES, usesHalfValue, type QualityGrade, type Verdict, type VerdictRationale } from '../types/mosee.ts'

interface Priced {
  industry?: string | null
  verdict: Verdict | null
  current_price: number | null
  valuation_base: number | null
}

const positive = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value) && value > 0

/**
 * Values are saved to the cent, which is too coarse for a share worth a few cents: $0.016 is saved
 * as $0.02, and would look a fifth cheaper than it is. Below this, no sum is done on a saved value.
 */
export const TOO_SMALL = 0.5

/**
 * What is paid for each 1 of middle value: 0.5 is 50 cents. Null where MOSEE has no value it
 * stands behind, the same stocks that get no MOSEE score.
 */
export function costPerOne({ industry, verdict, current_price: price, valuation_base: worth }: Priced): number | null {
  if (isInsurer(industry) || verdict === OLD_RULES || verdict === 'INSUFFICIENT DATA') return null
  return positive(price) && positive(worth) && worth >= TOO_SMALL ? price / worth : null
}

/**
 * "33.1c", or "€4.38" once it is over €1. Rounded up like the engine's own (`_cost`), so a
 * price just over a limit never reads as meeting it. The PDF report uses this too.
 */
export function formatCost(cost: number | null): string {
  if (cost === null) return '—'
  const cents = Math.ceil(Number((cost * 1000).toFixed(6))) / 10
  return cents < 100 ? `${cents.toFixed(1)}c` : `€${(Math.ceil(Number((cost * 100).toFixed(6))) / 100).toFixed(2)}`
}

/**
 * Green only at or below the rating's own buy price, and never on a stock that MOSEE warns
 * about: the cheapest of all are mostly companies that collapsed. Orange above the middle value.
 */
export function costColor(stock: Priced & { buy_below_price: number | null; quality_grade: QualityGrade | null }): string {
  const cost = costPerOne(stock)
  if (cost === null) return 'text-gray-400'
  const cheap = positive(stock.buy_below_price) && stock.current_price! <= stock.buy_below_price
  if (cheap && !isMoseeWarned(stock.verdict, stock.quality_grade)) return 'font-medium text-green-600'
  return cost <= 1 ? 'text-gray-900' : 'text-orange-500'
}

export interface BuyRange {
  /** At or below this, the price is low enough for a STRONG BUY. */
  strong: number
  /** The most to pay: the rating's own buy price. */
  top: number
}

interface Valued {
  buy_below_price: number | null
  valuation_base: number | null
  valuation_conservative: number | null
}

/** Null when the rating has no buy price, or does not say where a strong buy starts. */
export function buyRange(stock: Valued, rationale: VerdictRationale | null | undefined): BuyRange | null {
  const top = stock.buy_below_price
  const limits = rationale?.thresholds
  if (!positive(top) || !limits || (stock.valuation_base ?? 0) < TOO_SMALL) return null
  const [worth, share] = usesHalfValue(rationale)
    ? [stock.valuation_base, limits.deep_discount_fraction]
    : [stock.valuation_conservative, limits.strong_buy_mos]
  if (!positive(worth) || !positive(share)) return null
  return { strong: Math.min(worth * share, top), top }
}

/** How far the price must fall to reach the top of the range, in whole % rounded up. 0 when it is there. */
export function fallNeeded(price: number | null, top: number | null): number | null {
  if (!positive(price) || !positive(top)) return null
  return price <= top ? 0 : Math.ceil(Number(((1 - top / price) * 100).toFixed(6)))
}
