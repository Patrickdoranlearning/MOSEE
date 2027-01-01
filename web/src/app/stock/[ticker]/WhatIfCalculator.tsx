'use client'

import { useState } from 'react'
import { FAIR_MULTIPLE, formatCurrency } from '@/types/mosee'
import { MINIMUM_RETURN } from '@/lib/best-returns'
import { money, percent } from '@/lib/report/facts'
import { profitNeeded, readDollars, whatIf } from '@/lib/quick-answers'

const MILLION = 1e6
/** A cautious start: at the fair multiple, a company losing ground would look like a bargain. */
const CAUTIOUS_MULTIPLE = 10
/** Three figures are enough to start from. */
const start = (profit: number | null) => (profit ? String(Number((profit / MILLION).toPrecision(3))) : '')

function Field({ label, value, onChange }: { label: string; value: string; onChange: (value: string) => void }) {
  return (
    <label className="block min-w-0 text-xs text-gray-600">
      {label}
      <input
        type="text"
        inputMode="decimal"
        value={value}
        onChange={event => onChange(event.target.value)}
        className="mt-1 h-11 w-full rounded-lg border border-gray-300 px-3 text-base text-gray-900 lg:h-10 lg:text-sm"
      />
    </label>
  )
}

/** "If it only earns 20 million, is it still worth the price?" and "could it double?" */
export function WhatIfCalculator({ cap, price, profit }: { cap: number; price: number; profit: number | null }) {
  const [earns, setEarns] = useState(start(profit))
  const [multiple, setMultiple] = useState(String(CAUTIOUS_MULTIPLE))
  const [years, setYears] = useState('5')
  const number = (text: string) => readDollars(text) ?? NaN
  const result = whatIf(cap, price, number(earns) * MILLION, number(multiple), number(years))
  const need = (yearly: number) => money(profitNeeded(cap, number(multiple), number(years), yearly))

  return (
    <div>
      <h3 className="text-sm font-semibold text-gray-900">What would it have to earn?</h3>
      <div className="mt-2 grid grid-cols-3 items-end gap-2">
        <Field label="Profit a year, $ million" value={earns} onChange={setEarns} />
        <Field label="Worth how many times profit" value={multiple} onChange={setMultiple} />
        <Field label="Reached in how many years" value={years} onChange={setYears} />
      </div>
      <div aria-live="polite" className="mt-3 space-y-1 text-sm text-gray-600">
        {result ? (
          <>
            <p>At today&apos;s price of {money(cap)} you pay {result.pays.toFixed(1)} times that profit. It earns {percent(result.earns)} a year on what you pay.</p>
            <p>
              The company would be worth <strong className="text-gray-900">{money(result.worth)}</strong>, or {formatCurrency(result.perShare)} a share.
              {' '}That is {percent(Math.abs(result.upside), 0)} {result.upside < 0 ? 'below' : 'above'} today&apos;s price, or {percent(result.yearly)} a year.
            </p>
            <p>To double in that time it would need to earn {need(2 ** (1 / number(years)) - 1)} a year. For your {percent(MINIMUM_RETURN, 0)} a year, {need(MINIMUM_RETURN)}.</p>
          </>
        ) : <p>Enter three numbers above zero, in dollars, with a point for decimals, like 12.5.</p>}
        <p className="text-xs text-gray-500">Before dividends, and with the same number of shares. {CAUTIOUS_MULTIPLE} times is a cautious start. MOSEE calls {FAIR_MULTIPLE} fair for a steady company, and a shrinking one is worth less.</p>
      </div>
    </div>
  )
}
