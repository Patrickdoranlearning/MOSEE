'use client'

import { useEffect, useMemo, useState, type FormEvent } from 'react'
import Link from 'next/link'
import { VerdictBadge } from '@/components/VerdictBadge'
import type { Quote } from '@/lib/holdings'
import { searchStocks } from '@/lib/search'
import { useMarketSearch } from '@/lib/use-market-search'
import { useStockList } from '@/lib/use-stock-list'
import { readAmount } from '@/lib/read-amount'
import { formatMoney, formatPercent, oldPriceNote, type MyMoney, type MyShares } from '@/types/wealth-tree'
import { ImportShares } from './ImportShares'
import { addButton, AmountInput, Field, inputStyle, Problem, Row, Section, useSending, type Send } from './parts'

export interface Choice {
  ticker: string
  name: string
}

export function SharesSection({ data, send }: { data: MyMoney; send: Send }) {
  return (
    <Section title="Stocks" total={formatMoney(data.totals.shares, data.currency, 0)}>
      {data.shares.length > 0 && (
        <ul className="divide-y divide-gray-100 border-b border-gray-100">
          {data.shares.map(shares => <SharesRow key={shares.id} shares={shares} currency={data.currency} send={send} />)}
        </ul>
      )}
      <AddShares send={send} />
      <ImportShares data={data} send={send} />
    </Section>
  )
}

/** London prices are often shown in pence, a hundred times too high for this box. */
const priceLabel = (currency: string) => `Price paid per share, in ${currency}${currency === 'GBP' ? ' (pounds, not pence)' : ''}`

function SharesRow({ shares, currency, send }: { shares: MyShares; currency: string; send: Send }) {
  const { quote, gain } = shares
  return (
    <Row
      title={<Link href={`/stock/${encodeURIComponent(shares.ticker)}`} prefetch={false} className="hover:underline">{shares.name}</Link>}
      detail={<>
        {shares.quantity?.toLocaleString('en-IE', { maximumFractionDigits: 6 })} × {quote ? formatMoney(quote.price, quote.currency) : 'no price right now'}
        {quote && <span className="text-amber-700">{oldPriceNote(quote)}</span>}
      </>}
      amount={shares.value === null ? 'No value' : formatMoney(shares.value, currency)}
      below={(
        <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
          {shares.verdict ? <VerdictBadge verdict={shares.verdict} size="sm" /> : <span className="text-gray-400">Not rated by MOSEE</span>}
          {shares.buy_below !== null && quote && <span className="text-gray-600">Buy price {formatMoney(shares.buy_below, quote.currency)}</span>}
          {gain !== null && (
            <span className={gain >= 0 ? 'text-green-700' : 'text-red-700'}>{gain >= 0 ? '+' : ''}{formatPercent(gain)} since you bought</span>
          )}
        </div>
      )}
      edit={close => <EditShares shares={shares} send={send} close={close} />}
      removeQuestion={`Remove ${shares.name}?`}
      onRemove={() => send('DELETE', `investments?id=${shares.id}`)}
    />
  )
}

function EditShares({ shares, send, close }: { shares: MyShares; send: Send; close: () => void }) {
  const [quantity, setQuantity] = useState(String(shares.quantity ?? ''))
  const [paid, setPaid] = useState(String(shares.paid ?? ''))
  const { busy, problem, setProblem, run } = useSending()

  async function save(event: FormEvent) {
    event.preventDefault()
    const read = readShares(quantity, paid)
    if (typeof read === 'string') return setProblem(read)
    if (await run(() => send('PATCH', 'shares', { id: shares.id, ...read }))) close()
  }
  return (
    <form onSubmit={save} className="space-y-3">
      <SharesFields quantity={quantity} setQuantity={setQuantity} paid={paid} setPaid={setPaid} currency={shares.paid_in} />
      <Problem>{problem}</Problem>
      <button type="submit" disabled={busy} className={addButton}>{busy ? 'Saving…' : 'Save'}</button>
    </form>
  )
}

function readShares(quantity: string, paid: string): { quantity: number; paid: number | null } | string {
  const count = readAmount(quantity)
  if (!count) return 'Type the number of shares, for example 25 or 3.5.'
  const price = paid.trim() ? readAmount(paid) : null
  if (paid.trim() && price === null) return 'Type the price as a number, for example 12.50, or leave it empty.'
  return { quantity: count, paid: price }
}

function SharesFields({ quantity, setQuantity, paid, setPaid, currency }: {
  quantity: string; setQuantity: (value: string) => void
  paid: string; setPaid: (value: string) => void
  currency: string
}) {
  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
      <Field label="Number of shares"><AmountInput value={quantity} onChange={setQuantity} placeholder="0" /></Field>
      <Field label={`${priceLabel(currency)}, if you know it`}>
        <input type="text" inputMode="decimal" autoComplete="off" value={paid} placeholder="0.00"
          onChange={event => setPaid(event.target.value)} className={inputStyle} />
      </Field>
    </div>
  )
}

function AddShares({ send }: { send: Send }) {
  const [choice, setChoice] = useState<Choice | null>(null)
  return (
    <div className="p-4">
      {choice
        ? <ChosenStock key={choice.ticker} choice={choice} send={send} done={() => setChoice(null)} />
        : <StockSearch onChoose={setChoice} />}
    </div>
  )
}

export function StockSearch({ onChoose, label = 'Add a stock or fund' }: { onChoose: (choice: Choice) => void; label?: string }) {
  const [query, setQuery] = useState('')
  const [used, setUsed] = useState(false)
  const { list, failed } = useStockList(used)
  const known = useMemo(
    () => (query.trim() && list ? searchStocks(list.analysed, query).slice(0, 6) : []),
    [query, list],
  )
  const { market, searching } = useMarketSearch(query, known.map(stock => stock.ticker), true)
  const choices: (Choice & { place?: string })[] = [
    ...known.map(stock => ({ ticker: stock.ticker, name: stock.company_name || stock.ticker })),
    ...market.map(found => ({ ticker: found.symbol, name: found.name, place: found.exchange })),
  ]
  return (
    <div>
      <Field label={label}>
        <input type="search" value={query} placeholder="Company name or ticker" autoComplete="off" autoCapitalize="off" autoCorrect="off"
          onFocus={() => setUsed(true)} onChange={event => setQuery(event.target.value)} className={inputStyle} />
      </Field>
      {choices.length > 0 && (
        <ul className="mt-2 divide-y divide-gray-100 rounded-lg border border-gray-200">
          {choices.map(({ ticker, name, place }) => (
            <li key={ticker}>
              <button type="button" onClick={() => onChoose({ ticker, name })}
                className="flex w-full items-center justify-between gap-3 px-3 py-3 text-left hover:bg-gray-50 active:bg-gray-100">
                <span className="min-w-0 truncate text-gray-900">{name}</span>
                <span className="shrink-0 text-sm text-gray-500">{ticker}{place && ` · ${place}`}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {query.trim().length > 1 && choices.length === 0 && (
        <p className="mt-2 text-sm text-gray-500">{(list || failed) && !searching ? 'Nothing found yet. Try the ticker from your broker.' : 'Searching…'}</p>
      )}
    </div>
  )
}

function ChosenStock({ choice, send, done }: { choice: Choice; send: Send; done: () => void }) {
  const [quote, setQuote] = useState<Quote | null>(null)
  const [quantity, setQuantity] = useState('')
  const [paid, setPaid] = useState('')
  const { busy, problem, setProblem, run } = useSending()

  useEffect(() => {
    let left = false
    fetch(`/api/wealth-tree/quote?ticker=${encodeURIComponent(choice.ticker)}`, { signal: AbortSignal.timeout(20_000) })
      .then(async response => {
        const answer = await response.json()
        if (left) return
        if (response.ok) setQuote(answer)
        else setProblem(answer.error)
      })
      .catch(() => {
        if (!left) setProblem('The price did not load. Check your connection and pick the stock again.')
      })
    return () => {
      left = true
    }
  }, [choice.ticker, setProblem])

  async function add(event: FormEvent) {
    event.preventDefault()
    const read = readShares(quantity, paid)
    if (typeof read === 'string') return setProblem(read)
    if (await run(() => send('POST', 'shares', { ...choice, ...read }))) done()
  }
  return (
    <form onSubmit={add} className="space-y-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="font-medium text-gray-900">{choice.name}</p>
          <p className="text-sm text-gray-500">{choice.ticker}{quote && ` · ${formatMoney(quote.price, quote.currency)} a share${oldPriceNote(quote)}`}</p>
        </div>
        <button type="button" onClick={done} className="shrink-0 px-2 py-1 text-sm font-medium text-gray-600">Cancel</button>
      </div>
      {quote && <SharesFields quantity={quantity} setQuantity={setQuantity} paid={paid} setPaid={setPaid} currency={quote.currency} />}
      {!quote && !problem && <p role="status" className="text-sm text-gray-500">Getting the price…</p>}
      <Problem>{problem}</Problem>
      {quote && <button type="submit" disabled={busy} className={addButton}>{busy ? 'Adding…' : 'Add stock'}</button>}
    </form>
  )
}
