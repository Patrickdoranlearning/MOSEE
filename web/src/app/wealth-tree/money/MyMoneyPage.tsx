'use client'

import { useCallback, useEffect, useState } from 'react'
import Link from 'next/link'
import { formatMoney, type MyMoney } from '@/types/wealth-tree'
import { RegularSection } from './RegularSection'
import { SavingsSection } from './SavingsSection'
import { SharesSection } from './SharesSection'
import type { Send } from './parts'

const LOAD_FAILED = 'Your figures did not load.'

async function ask(path: string, options?: RequestInit): Promise<Response> {
  return fetch(`/api/wealth-tree/${path}`, { ...options, signal: AbortSignal.timeout(30_000) })
}

export function MyMoneyPage() {
  const [data, setData] = useState<MyMoney | null>(null)
  const [failed, setFailed] = useState(false)

  const load = useCallback(async () => {
    try {
      const response = await ask('money')
      // Signed out: the answer is the login page, not figures.
      if (!response.ok || response.redirected) throw new Error(LOAD_FAILED)
      setData(await response.json())
      setFailed(false)
    } catch {
      setFailed(true)
    }
  }, [])

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- state changes only after the answer
    void load()
  }, [load])

  const send: Send = useCallback(async (method, path, body) => {
    try {
      const response = await ask(path, {
        method,
        ...(body !== undefined && { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
      })
      if (response.redirected) return 'Please sign in again.'
      if (!response.ok) return (await response.json().catch(() => null))?.error ?? 'That was not saved. Please try again.'
    } catch {
      return 'No answer. Check your connection, then look whether it was saved before trying again.'
    } finally {
      await load()
    }
    return null
  }, [load])

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <h1 className="text-2xl font-bold text-gray-900">My Money</h1>
      {failed && (
        <p role="alert" className="rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-900">
          {LOAD_FAILED} {data && 'What you see may be out of date. '}
          <button type="button" onClick={() => void load()} className="font-semibold underline">Try again</button>
        </p>
      )}
      {!data && !failed && <p role="status" className="py-16 text-center text-sm text-gray-500">Getting your figures and today&apos;s prices…</p>}
      {data && (
        <>
          <Totals data={data} />
          <SharesSection data={data} send={send} />
          <SavingsSection data={data} send={send} />
          <RegularSection kind="income" entries={data.income} total={data.totals.income} currency={data.currency} send={send} />
          <RegularSection kind="spending" entries={data.spending} total={data.totals.spending} currency={data.currency} send={send} />
        </>
      )}
    </div>
  )
}

function Totals({ data: { currency, totals, income, spending } }: { data: MyMoney }) {
  const whole = (amount: number) => formatMoney(amount, currency, 0)
  const left = totals.shares_without_value
  return (
    <div className="rounded-xl bg-gray-900 p-5 text-white">
      <p className="text-sm text-gray-300">Stocks and savings</p>
      <p className="text-3xl font-bold tabular-nums">{whole(totals.shares + totals.savings)}</p>
      {left > 0 && (
        <p className="mt-1 text-sm text-amber-300">
          Without {left} {left === 1 ? 'stock that has' : 'stocks that have'} no price right now.
        </p>
      )}
      {totals.other > 0 && (
        <p className="mt-1 text-sm text-gray-300">
          Plus {whole(totals.other)} in <Link href="/wealth-tree/investments" className="underline">other investments</Link>
        </p>
      )}
      <p className="mt-4 border-t border-white/15 pt-3 text-sm text-gray-300">
        {income.length === 0 ? 'Add your income below to see what is left each month.'
          : spending.length === 0 ? <>{whole(totals.income)} comes in each month. Add your spending to see what is left.</>
          : <>
              Left each month: <strong className={totals.income >= totals.spending ? 'text-green-400' : 'text-red-300'}>{whole(totals.income - totals.spending)}</strong>
              {' '}({whole(totals.income)} in, {whole(totals.spending)} out)
            </>}
      </p>
    </div>
  )
}
