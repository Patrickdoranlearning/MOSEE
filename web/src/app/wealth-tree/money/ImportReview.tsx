'use client'

import { useState } from 'react'
import type { BrokerStocks } from '@/lib/broker-file'
import { brokerPrice, mergePosition, paidLooksWrong, type Position, type Quote } from '@/lib/holdings'
import { formatMoney, type MyMoney, type MyShares } from '@/types/wealth-tree'
import type { ReadStock } from './ImportShares'
import { StockSearch, type Choice } from './SharesSection'
import { addButton, Field, inputStyle, Problem, useSending, type Send } from './parts'

type How = 'replace' | 'add'
interface Answer {
  ticked?: boolean
  how?: How
  /** Picked by the person instead of what was found. */
  listing?: { ticker: string; name: string; exchange: string; quote: Quote | null; sure: boolean }
}

interface Props extends Omit<BrokerStocks, 'stocks'> {
  stocks: ReadStock[]
  data: MyMoney
  send: Send
  cancel: () => void
  tryAgain: (() => void) | null
  /** Still looking stocks up. */
  waiting: boolean
  chooseColumns: (() => void) | null
  done: (count: number) => void
}

const count = (shares: number) => shares.toLocaleString('en-IE', { maximumFractionDigits: 6 })
const plainName = (name: string) => name.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim()
const base = (ticker: string) => ticker.split('.')[0]

export function ImportReview({ trades, stocks, unread, repeated, data, send, cancel, tryAgain, waiting, chooseColumns, done }: Props) {
  const [answers, setAnswers] = useState<Record<number, Answer>>({})
  const [paidIn, setPaidIn] = useState('')
  const { busy, problem, run } = useSending()
  const answer = (at: number, change: Answer) => setAnswers(before => ({ ...before, [at]: { ...before[at], ...change } }))

  const rows = stocks.map((stock, at) => {
    const { listing = stock.listing, how = 'replace', ticked } = answers[at] ?? {}
    const there = listing ? data.shares.filter(shares => shares.ticker === listing.ticker) : []
    const currency = stock.currency ?? (paidIn || null)
    const paid = stock.paid !== null && currency ? brokerPrice(stock.paid, currency) : null
    const position: Position | null = listing && {
      quantity: stock.quantity,
      paid: paid?.price ?? null,
      currency: paid?.currency ?? listing.quote?.currency ?? data.currency,
    }
    const result = position && mergePosition(position, there[0] ? { quantity: there[0].quantity ?? 0, paid: there[0].paid, currency: there[0].paid_in } : null, how)
    const blocked = !listing ? null
      : there.length > 1 ? `You have ${there.length} entries for ${listing.ticker}. Change them by hand, or remove all but one.`
      : there[0] && !there[0].quantity ? `Your entry for ${listing.ticker} has no number of shares. Fill it in by hand.` : null
    const lookalike = listing && there.length === 0
      ? data.shares.find(shares => base(shares.ticker) === base(listing.ticker) || plainName(shares.name) === plainName(listing.name)) : undefined
    const can = result !== null && blocked === null
    const priceWrong = position !== null && paidLooksWrong(position, listing?.quote ?? null)
    return {
      at, stock, listing, how, there: there[0] as MyShares | undefined, result, blocked, lookalike, can,
      ticked: can && (ticked ?? (stock.doubt === null && listing!.sure && !lookalike && !priceWrong)),
      priceWrong,
    }
  })
  const chosen = rows.filter(row => row.ticked)
  const twice = chosen.find((row, at) => chosen.findIndex(other => other.listing!.ticker === row.listing!.ticker) !== at)
  const notInFile = data.shares.filter(shares => !rows.some(row => row.listing?.ticker === shares.ticker))
  const noCurrency = stocks.some(stock => stock.paid !== null && stock.currency === null)

  async function save() {
    const saved = await run(() => send('POST', 'shares/import', {
      stocks: chosen.map(({ listing, there, result }) => ({ ticker: listing!.ticker, name: there?.name ?? listing!.name, ...result, had: there ? { quantity: there.quantity, paid: there.paid, currency: there.paid_in } : null })),
    }))
    if (saved) done(chosen.length)
  }

  return (
    <div className="space-y-4">
      <div>
        <h3 className="font-semibold text-gray-900">{stocks.length} {stocks.length === 1 ? 'stock' : 'stocks'} in the file</h3>
        <p className="mt-1 text-sm text-gray-600">Check them against your broker. Nothing is saved until you press Save.</p>
        {trades && (
          <p className="mt-2 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">
            This is a list of trades, so MOSEE added them up. If it does not go back to your first purchase, the numbers are wrong. Share splits are not in it either, unless a line says so.
          </p>
        )}
      </div>
      {repeated > 0 && (
        <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">
          {repeated === 1 ? '1 line was' : `${repeated} lines were`} in more than one file and counted once. If those were separate purchases, for example in two accounts, upload the files one at a time and choose &ldquo;add them&rdquo;.
        </p>
      )}
      {tryAgain && (
        <p role="alert" className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">
          Some stocks could not be looked up right now. <button type="button" onClick={tryAgain} className="font-semibold underline">Try those again</button>
        </p>
      )}
      {noCurrency && (
        <Field label="The file does not say which currency you paid in">
          <select className={inputStyle} value={paidIn} onChange={event => setPaidIn(event.target.value)}>
            <option value="">I am not sure, leave the prices out</option>
            <option value="EUR">Euro</option>
            <option value="USD">US dollars</option>
            <option value="GBP">British pounds</option>
            <option value="GBX">British pence</option>
          </select>
        </Field>
      )}
      <ul className="divide-y divide-gray-100 rounded-lg border border-gray-200">
        {rows.map(row => <ReviewRow key={row.at} {...row} answer={change => answer(row.at, change)} />)}
      </ul>
      {unread.length > 0 && (
        <details className="text-sm text-gray-600">
          <summary className="cursor-pointer font-medium text-amber-800">{unread.length} {unread.length === 1 ? 'line' : 'lines'} could not be used</summary>
          <ul className="mt-2 list-disc space-y-1 pl-5">{unread.map((line, at) => <li key={at}>{line}</li>)}</ul>
        </details>
      )}
      {notInFile.length > 0 && (
        <p className="text-sm text-gray-600">Not in this file, so left as they are: {notInFile.map(shares => shares.name).join(', ')}.</p>
      )}
      {twice && <Problem>{`${twice.listing!.name} is ticked twice. Untick one of them.`}</Problem>}
      <Problem>{problem}</Problem>
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" disabled={busy || waiting || chosen.length === 0 || twice !== undefined} onClick={() => void save()} className={addButton}>
          {busy ? 'Saving…' : `Save ${chosen.length} ${chosen.length === 1 ? 'stock' : 'stocks'}`}
        </button>
        <button type="button" disabled={busy} onClick={cancel} className="px-2 py-2 text-sm font-medium text-gray-600">Cancel</button>
        {chooseColumns && <button type="button" disabled={busy} onClick={chooseColumns} className="px-2 py-2 text-sm font-medium text-gray-600 underline">Looks wrong? Choose the columns</button>}
      </div>
    </div>
  )
}

interface RowProps {
  stock: ReadStock
  listing: Answer['listing'] | null
  how: How
  there: MyShares | undefined
  result: Position | null
  blocked: string | null
  lookalike: MyShares | undefined
  can: boolean
  ticked: boolean
  priceWrong: boolean
  answer: (change: Answer) => void
}

function ReviewRow({ stock, listing, how, there, result, blocked, lookalike, can, ticked, priceWrong, answer }: RowProps) {
  const [searching, setSearching] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  const code = stock.isin ?? stock.ticker

  async function pick({ ticker, name }: Choice) {
    setProblem(null)
    try {
      const response = await fetch(`/api/wealth-tree/quote?ticker=${encodeURIComponent(ticker)}`, { signal: AbortSignal.timeout(20_000) })
      const quote = await response.json()
      if (!response.ok) return setProblem(quote.error)
      answer({ listing: { ticker, name, exchange: '', quote, sure: true }, ticked: true })
      setSearching(false)
    } catch {
      setProblem('The price did not load. Check your connection and pick it again.')
    }
  }

  const notes = [
    stock.doubt,
    listing && !listing.sure && `Found by its ${stock.ticker ? 'ticker' : 'name'} only. Tick it if this is the right one.`,
    listing && !listing.quote && 'No price right now, so it will not count in your total yet.',
    lookalike && `You already have ${lookalike.name} (${lookalike.ticker}). If it is the same one, leave this unticked.`,
    priceWrong && 'The price paid is very far from today’s price. Tick this only if it is right.',
    blocked,
    !listing && (stock.noAnswer ? 'Not looked up yet.' : 'Not found. Pick it yourself, or leave it out.'),
  ].filter(note => typeof note === 'string')

  return (
    <li className="p-3">
      <div className="flex items-start gap-3">
        <input type="checkbox" checked={ticked} disabled={!can} onChange={event => answer({ ticked: event.target.checked })}
          aria-label={`Save ${listing?.name ?? stock.name}`} className="mt-1 h-5 w-5 shrink-0 accent-green-600" />
        <div className="min-w-0 flex-1 text-sm">
          <p className="font-medium text-gray-900">{listing?.name ?? stock.name}</p>
          <p className="text-gray-500">
            {listing ? <>{listing.ticker}{listing.exchange && ` · ${listing.exchange}`}</> : code}
            {listing && stock.name !== listing.name && <> · in the file: {stock.name}</>}
          </p>
          <p className="mt-1 text-gray-700">
            {count(stock.quantity)} {stock.quantity === 1 ? 'share' : 'shares'}
            {result && result.paid !== null && <>, paid {formatMoney(result.paid, result.currency)} each{how === 'add' && there && ' on average'}</>}
            {result && result.paid === null && ', price paid not known'}
          </p>
          {there && !blocked && (
            <select aria-label={`What to do with your ${there.name}`} value={how} onChange={event => answer({ how: event.target.value as How })} className={`${inputStyle} mt-2`}>
              <option value="replace">You have {count(there.quantity!)} here: make it {count(stock.quantity)}</option>
              <option value="add">Held at another broker: add them, {count(there.quantity! + stock.quantity)} in all</option>
            </select>
          )}
          {notes.map(note => <p key={note} className="mt-1 text-amber-800">{note}</p>)}
          {searching && <div className="mt-2"><StockSearch label="Find the right stock or fund" onChoose={choice => void pick(choice)} /></div>}
          {problem && <div className="mt-2"><Problem>{problem}</Problem></div>}
          <button type="button" onClick={() => setSearching(!searching)} className="py-1 font-medium text-green-700">
            {searching ? 'Close' : listing ? 'Not the right one?' : 'Find it'}
          </button>
        </div>
      </div>
    </li>
  )
}
