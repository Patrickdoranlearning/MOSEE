'use client'

import { useRef, useState } from 'react'
import { canRead, decodeFile, findDecimal, openBrokerFile, readStocks, type BrokerFile, type BrokerStock, type BrokerStocks, type Columns } from '@/lib/broker-file'
import type { FoundListing, ListingAnswer } from '@/lib/find-listing'
import type { MyMoney } from '@/types/wealth-tree'
import { ImportReview } from './ImportReview'
import { addButton, Field, inputStyle, Problem, type Send } from './parts'

const MOST_BYTES = 5_000_000
const MOST_STOCKS = 500
const AT_ONCE = 25

export interface ReadStock extends BrokerStock {
  listing: FoundListing | null
  noAnswer: boolean
}

/** A CSV from any broker: read here in the browser, checked by the person, then saved. */
export function ImportShares({ data, send }: { data: MyMoney; send: Send }) {
  const input = useRef<HTMLInputElement>(null)
  // Goes up with every new file or cancel, so an answer about an earlier file is dropped.
  const turn = useRef(0)
  const [files, setFiles] = useState<BrokerFile[]>([])
  const [asking, setAsking] = useState<number | null>(null)
  const [read, setRead] = useState<(Omit<BrokerStocks, 'stocks'> & { stocks: ReadStock[] }) | null>(null)
  const [progress, setProgress] = useState<string | null>(null)
  const [problem, setProblem] = useState<string | null>(null)
  const [saved, setSaved] = useState<number | null>(null)

  function reset() {
    turn.current++
    setFiles([])
    setAsking(null)
    setRead(null)
    setProgress(null)
    setProblem(null)
    setSaved(null)
    if (input.current) input.current.value = ''
  }

  async function open(chosen: File[]) {
    reset()
    if (chosen.length === 0) return
    const mine = turn.current
    setProgress('Reading the file')
    const stop = (wrong: string) => {
      setProgress(null)
      setProblem(wrong)
    }
    const opened: BrokerFile[] = []
    for (const file of chosen) {
      if (file.size > MOST_BYTES) return stop(`${file.name} is too big to be a list of shares.`)
      const bytes = await file.arrayBuffer().catch(() => null)
      if (turn.current !== mine) return
      if (!bytes) return stop(`${file.name} could not be read. Choose it again.`)
      const text = decodeFile(new Uint8Array(bytes))
      if (text === null) return stop(`${file.name} is not a CSV file. If it is an Excel file, open it and save it as CSV first.`)
      const broker = openBrokerFile(text)
      if (!broker) return stop(`${file.name} has no table in it.`)
      opened.push(broker)
    }
    setProgress(null)
    setFiles(opened)
    await next(opened)
  }

  /** Asks about the first file that is not clear, or else shows what they all say. */
  async function next(opened: BrokerFile[]) {
    const unclear = opened.findIndex(file => !canRead(file.columns) || file.decimal === null)
    if (unclear >= 0) return setAsking(unclear)
    setAsking(null)
    const result = readStocks(opened)
    if (opened.length > 1 && opened.some(({ columns }) => columns.action === null && columns.date === null)) {
      return setProblem('Several files at once only works for lists of trades. Upload a list of what you hold on its own.')
    }
    if (result.stocks.length === 0 && result.unread.length === 0) return setProblem('No shares found in this file. Check that it is the list of your holdings or your trades.')
    if (result.stocks.length > MOST_STOCKS) return setProblem(`That is more than ${MOST_STOCKS} stocks. Split the file in two.`)
    await lookUp(result, result.stocks.map(stock => ({ ...stock, listing: null, noAnswer: true })))
  }

  async function lookUp(result: Omit<BrokerStocks, 'stocks'>, stocks: ReadStock[]) {
    const mine = turn.current
    const done = [...stocks]
    const wanted = stocks.flatMap((stock, at) => (stock.noAnswer ? [at] : []))
    for (let from = 0; from < wanted.length; from += AT_ONCE) {
      setProgress(`Looking up the stocks: ${from} of ${wanted.length}`)
      const part = wanted.slice(from, from + AT_ONCE)
      try {
        const response = await fetch('/api/wealth-tree/shares/find', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ stocks: part.map(at => ({ isin: done[at].isin, ticker: done[at].ticker, name: done[at].name, currency: done[at].currency })) }),
          signal: AbortSignal.timeout(60_000),
        })
        if (turn.current !== mine) return
        if (response.redirected || response.status === 401) {
          setProgress(null)
          return setProblem('Please sign in again, then choose the file once more.')
        }
        if (!response.ok) continue
        const { listings } = await response.json() as { listings: ListingAnswer[] }
        part.forEach((at, i) => {
          const answer = listings[i]
          done[at] = { ...done[at], listing: typeof answer === 'object' ? answer : null, noAnswer: answer === 'no answer' }
        })
      } catch {
        // These keep noAnswer, and the list offers to try again.
      }
    }
    if (turn.current !== mine) return
    setProgress(null)
    setRead({ ...result, stocks: done })
  }

  const busy = progress !== null
  return (
    <div className="border-t border-gray-100 p-4">
      {!read && asking === null && (
        <>
          <label className={`inline-block cursor-pointer rounded-lg border border-gray-300 px-4 py-2.5 text-sm font-medium text-gray-700 focus-within:ring-2 focus-within:ring-green-500 hover:bg-gray-50 ${busy ? 'pointer-events-none opacity-50' : ''}`}>
            Upload a CSV from your broker
            <input ref={input} type="file" multiple accept=".csv,.txt,text/csv,text/plain" disabled={busy} className="sr-only"
              onChange={event => void open([...(event.target.files ?? [])])} />
          </label>
          <p className="mt-2 text-sm text-gray-500">
            Your holdings or your list of trades, from any broker. You see everything before it is saved.
          </p>
        </>
      )}
      {progress && <p role="status" className="mt-3 text-sm text-gray-600">{progress}</p>}
      {saved !== null && <p role="status" className="mt-3 rounded-lg bg-green-50 px-3 py-2 text-sm text-green-800">Saved {saved} {saved === 1 ? 'stock' : 'stocks'}.</p>}
      {asking !== null && (
        <ChooseColumns key={asking} file={files[asking]} which={files.length > 1 ? `File ${asking + 1} of ${files.length}. ` : ''} cancel={reset}
          done={file => {
            const changed = files.map((other, at) => (at === asking ? file : other))
            setFiles(changed)
            void next(changed)
          }} />
      )}
      {read && (
        <ImportReview {...read} data={data} send={send} cancel={reset}
          waiting={busy}
          tryAgain={!busy && read.stocks.some(stock => stock.noAnswer) ? () => void lookUp(read, read.stocks) : null}
          chooseColumns={files.length === 1 ? () => {
            turn.current++
            setProgress(null)
            setRead(null)
            setAsking(0)
          } : null}
          done={count => {
            reset()
            setSaved(count)
          }} />
      )}
      {problem && <div className="mt-3"><Problem>{problem}</Problem></div>}
    </div>
  )
}

const QUESTIONS: [keyof Columns, string][] = [
  ['name', 'Company name'],
  ['isin', 'ISIN (a code like US0378331005)'],
  ['ticker', 'Ticker'],
  ['quantity', 'Number of shares'],
  ['paid', 'Price you paid per share'],
  ['currency', 'Currency of that price'],
  ['action', 'Buy or sell, if it is a list of trades'],
]

function ChooseColumns({ file, which, done, cancel }: { file: BrokerFile; which: string; done: (file: BrokerFile) => void; cancel: () => void }) {
  const [columns, setColumns] = useState(file.columns)
  const [decimal, setDecimal] = useState(file.decimal)
  const [first, ...lines] = file.table
  const found = findDecimal(file.table, columns)
  const sample = (at: number) => lines.find(line => line[at])?.[at]
  return (
    <form className="space-y-3" onSubmit={event => {
      event.preventDefault()
      done({ ...file, columns, decimal: found ?? decimal })
    }}>
      <p className="text-sm text-gray-700">{which}Which column is which? Leave out what the file does not have.</p>
      <div className="grid gap-3 sm:grid-cols-2">
        {QUESTIONS.map(([column, question]) => (
          <Field key={column} label={question}>
            <select className={inputStyle} value={columns[column] ?? ''}
              onChange={event => setColumns({ ...columns, [column]: event.target.value === '' ? null : Number(event.target.value), ...(column === 'paid' && { cost: null }) })}>
              <option value="">Not in the file</option>
              {first.map((name, at) => <option key={at} value={at}>{name || `Column ${at + 1}`}{sample(at) ? ` (${sample(at)!.slice(0, 24)})` : ''}</option>)}
            </select>
          </Field>
        ))}
        {found === null && (
          <Field label="How does this file write one and a half?">
            <select className={inputStyle} required value={decimal ?? ''} onChange={event => setDecimal(event.target.value as '.' | ',')}>
              <option value="" disabled>Choose</option>
              <option value=".">1.5 (and 1,000 is a thousand)</option>
              <option value=",">1,5 (and 1.000 is a thousand)</option>
            </select>
          </Field>
        )}
      </div>
      {!canRead(columns) && <p className="text-sm text-gray-600">MOSEE needs the number of shares, and a name, ISIN or ticker.</p>}
      <div className="flex items-center gap-3">
        <button type="submit" disabled={!canRead(columns)} className={addButton}>Continue</button>
        <button type="button" onClick={cancel} className="px-2 py-2 text-sm font-medium text-gray-600">Cancel</button>
      </div>
    </form>
  )
}
