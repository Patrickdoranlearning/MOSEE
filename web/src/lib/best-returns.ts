/** The home page's "Best 5-year return" list. */

import { returnDoubts, VERDICT_PRIORITY, type QualityGrade, type StockRow } from '../types/mosee.ts'
import { GRADES } from './stock-sort.ts'

/** Patrick's minimum, a year. */
export const MINIMUM_RETURN = 0.2
/** The poorest grade allowed among the proven stocks (Patrick, 2026-12-27). */
export const MINIMUM_GRADE: QualityGrade = 'C'
const EACH = 6

export interface BestReturn {
  stock: StockRow & { implied_annual_return: number }
  /** What is not proven yet. Empty when the stock passed every check. */
  doubts: string[]
}

/**
 * Stocks at or above the minimum return, highest first. The ones that passed every check are
 * kept apart from the ones that did not: wrong or missing data is what makes a return look
 * highest, so those are ordered by how little is left to prove, and only then by return.
 * A stock rated REDUCE or worse, or not rated under today's rules, is in neither. Nor is one
 * that passed every check but is graded below the minimum: it is not "unproven", only poor.
 */
export function bestReturns(stocks: StockRow[], limit = EACH): { proven: BestReturn[]; unproven: BestReturn[] } {
  const found = stocks
    .filter((s): s is BestReturn['stock'] =>
      s.implied_annual_return != null && s.implied_annual_return >= MINIMUM_RETURN &&
      VERDICT_PRIORITY[s.verdict] <= VERDICT_PRIORITY.HOLD)
    .map(stock => ({ stock, doubts: returnDoubts(stock) }))
    .sort((a, b) =>
      a.doubts.length - b.doubts.length ||
      b.stock.implied_annual_return - a.stock.implied_annual_return ||
      a.stock.ticker.localeCompare(b.stock.ticker))
  return {
    proven: found.filter(s => s.doubts.length === 0 && goodEnough(s.stock.quality_grade)).slice(0, limit),
    unproven: found.filter(s => s.doubts.length > 0).slice(0, limit),
  }
}

const goodEnough = (grade: QualityGrade | null) =>
  grade !== null && GRADES.indexOf(grade) <= GRADES.indexOf(MINIMUM_GRADE)

/** What 100 becomes in 5 years at this return, dividends reinvested. */
export const hundredBecomes = (annualReturn: number) => Math.round(100 * (1 + annualReturn) ** 5)
