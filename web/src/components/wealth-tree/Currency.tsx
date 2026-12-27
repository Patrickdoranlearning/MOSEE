'use client'

import { createContext, useCallback, useContext, type ReactNode } from 'react'
import { formatWealthCurrency } from '@/types/wealth-tree'

const Currency = createContext('EUR')

/** Gives every Wealth Tree page the currency of the person's profile. */
export function CurrencyProvider({ currency, children }: { currency: string; children: ReactNode }) {
  return <Currency value={currency}>{children}</Currency>
}

/** Writes an amount in the person's own currency, shortened: €12.3K. */
export function useMoney(): (amount: number) => string {
  const currency = useContext(Currency)
  return useCallback(amount => formatWealthCurrency(amount, currency), [currency])
}
