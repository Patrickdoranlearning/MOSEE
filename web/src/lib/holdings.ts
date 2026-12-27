/**
 * What a holding is worth. A missing price or exchange rate gives null, never a guess.
 */

export interface Quote {
  price: number
  /** Major units: pounds, never pence. */
  currency: string
  /** The day of the price, 'YYYY-MM-DD'. */
  day: string
}

/** Dollars for one unit of each currency. A currency without a known rate is absent. */
export type UsdRates = ReadonlyMap<string, number>

// Same list as MINOR_TO_MAJOR in MOSEE/data_retrieval/market_data.py.
const MINOR_UNITS: Record<string, [string, number]> = {
  GBp: ['GBP', 100],
  ILA: ['ILS', 100],
  ZAc: ['ZAR', 100],
  ZAr: ['ZAR', 1],
  KWF: ['KWD', 1000],
}

/** Yahoo quotes London in pence: 127.05 GBp is 1.2705 GBP. */
export function toMajorUnits(price: number, currency: string): { price: number; currency: string } {
  const [major, divisor] = MINOR_UNITS[currency] ?? [currency.toUpperCase(), 1]
  return { price: price / divisor, currency: major }
}

export function convert(amount: number, from: string, to: string, rates: UsdRates): number | null {
  if (from === to) return amount
  const fromRate = rates.get(from)
  const toRate = rates.get(to)
  if (!fromRate || !toRate) return null
  return (amount * fromRate) / toRate
}

export interface HoldingInput {
  ticker: string | null
  quantity: number | null
  purchase_price: number | null
  current_value: number | null
  currency: string | null
}

export interface Valuation {
  /** Worth now, in the person's own currency. */
  value: number | null
  /** What it cost, at today's exchange rate, in the person's own currency. */
  cost: number | null
  /** Gain in the currency it was bought in, as a fraction. */
  gain: number | null
}

export function valueHolding(
  holding: HoldingInput,
  quote: Quote | undefined,
  rates: UsdRates,
  home: string,
): Valuation {
  const { quantity, purchase_price: paid } = holding
  const paidIn = holding.currency ?? home
  const cost = paid && quantity ? convert(paid * quantity, paidIn, home, rates) : null

  if (holding.ticker) {
    if (!quote || !quantity) return { value: null, cost, gain: null }
    const priceAsPaid = convert(quote.price, quote.currency, paidIn, rates)
    return {
      value: convert(quote.price * quantity, quote.currency, home, rates),
      cost,
      gain: paid && priceAsPaid !== null ? priceAsPaid / paid - 1 : null,
    }
  }

  // Property, a pension, cash: the person types what it is worth.
  const typed = holding.current_value
  return {
    value: typed === null ? null : convert(typed, paidIn, home, rates),
    cost,
    gain: typed !== null && paid && quantity ? typed / (paid * quantity) - 1 : null,
  }
}

/** Brokers write London pence as GBX, GBp or GBPp. */
const PENCE = new Set(['GBX', 'GBp', 'GBPp'])

/** The major currency of what a broker's file calls it: 'GBX' is GBP. */
export const brokerCurrency = (written: string) => toMajorUnits(1, PENCE.has(written) ? 'GBp' : written).currency

export function brokerPrice(price: number, written: string): { price: number; currency: string } {
  return toMajorUnits(price, PENCE.has(written) ? 'GBp' : written)
}

export interface Position {
  quantity: number
  paid: number | null
  /** Of `paid`, in major units. */
  currency: string
}

/** What is saved for a stock from a file, given what was there already. */
export function mergePosition(fromFile: Position, there: Position | null, how: 'replace' | 'add'): Position {
  if (!there) return fromFile
  // A list of holdings may not say what was paid. What the person typed then stays.
  if (how === 'replace') return fromFile.paid === null ? { ...there, quantity: fromFile.quantity } : fromFile
  const quantity = Number((there.quantity + fromFile.quantity).toFixed(8))
  const known = there.paid !== null && fromFile.paid !== null && there.currency === fromFile.currency
  return {
    quantity,
    paid: known ? Number(((there.paid! * there.quantity + fromFile.paid! * fromFile.quantity) / quantity).toFixed(8)) : null,
    currency: there.currency,
  }
}

/** Pence read as pounds, or the other way round, is a hundred times off. */
export function paidLooksWrong({ paid, currency }: Position, quote: Quote | null): boolean {
  if (paid === null || !quote || quote.currency !== currency) return false
  return paid / quote.price > 50 || quote.price / paid > 50
}
