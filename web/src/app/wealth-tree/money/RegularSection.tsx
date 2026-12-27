'use client'

import { useState, type FormEvent } from 'react'
import { readAmount } from '@/lib/read-amount'
import { formatMoney, type RecurrenceFrequency, type RegularEntry, type RegularKind } from '@/types/wealth-tree'
import { addButton, AmountInput, Field, inputStyle, Problem, Row, Section, useSending, type Send } from './parts'

// The stored words are those of the Income and Expenses pages.
const KINDS: Record<RegularKind, { title: string; add: string; types: Record<string, string> }> = {
  income: {
    title: 'Income',
    add: 'Add regular income',
    types: { salary: 'Take-home pay', business: 'Business', rental: 'Rent received', dividends: 'Dividends', freelance: 'Freelance', other: 'Other income' },
  },
  spending: {
    title: 'Spending',
    add: 'Add regular spending',
    types: {
      other: 'Everything together', housing: 'Mortgage or rent', food: 'Food', utilities: 'Bills', transport: 'Transport', insurance: 'Insurance',
      healthcare: 'Health', education: 'Education', entertainment: 'Going out', clothing: 'Clothes', personal: 'Personal', giving: 'Giving',
    },
  },
}

const FREQUENCIES: Record<RecurrenceFrequency, string> = { monthly: 'Every month', biweekly: 'Every 2 weeks', weekly: 'Every week' }
const NOT_AN_AMOUNT = 'Type the amount as a number, for example 3200.'

interface RegularProps {
  kind: RegularKind
  entries: RegularEntry[]
  total: number
  currency: string
  send: Send
}

export function RegularSection({ kind, entries, total, currency, send }: RegularProps) {
  const { title, types } = KINDS[kind]
  return (
    <Section title={title} total={entries.length > 0 ? `${formatMoney(total, currency, 0)} a month` : undefined}>
      {entries.length > 0 && (
        <ul className="divide-y divide-gray-100 border-b border-gray-100">
          {entries.map(entry => (
            <Row
              key={entry.id}
              title={types[entry.label] ?? entry.label}
              detail={FREQUENCIES[entry.frequency]}
              amount={formatMoney(entry.amount, currency)}
              edit={close => <EditRegular kind={kind} entry={entry} currency={currency} send={send} close={close} />}
              removeQuestion="Stop counting this from now on?"
              onRemove={() => send('DELETE', `regular?kind=${kind}&id=${entry.id}`)}
            />
          ))}
        </ul>
      )}
      <AddRegular kind={kind} currency={currency} send={send} />
    </Section>
  )
}

function EditRegular({ kind, entry, currency, send, close }: { kind: RegularKind; entry: RegularEntry; currency: string; send: Send; close: () => void }) {
  const [written, setWritten] = useState(String(entry.amount))
  const { busy, problem, setProblem, run } = useSending()

  async function save(event: FormEvent) {
    event.preventDefault()
    const amount = readAmount(written)
    if (amount === null) return setProblem(NOT_AN_AMOUNT)
    if (await run(() => send('PATCH', 'regular', { kind, id: entry.id, amount }))) close()
  }
  return (
    <form onSubmit={save} className="space-y-3">
      <Field label={`${FREQUENCIES[entry.frequency]} from now on, in ${currency}`}><AmountInput value={written} onChange={setWritten} /></Field>
      <Problem>{problem}</Problem>
      <button type="submit" disabled={busy} className={addButton}>{busy ? 'Saving…' : 'Save'}</button>
    </form>
  )
}

function AddRegular({ kind, currency, send }: { kind: RegularKind; currency: string; send: Send }) {
  const { add: title, types } = KINDS[kind]
  const [label, setLabel] = useState(Object.keys(types)[0])
  const [written, setWritten] = useState('')
  const [frequency, setFrequency] = useState<RecurrenceFrequency>('monthly')
  const { busy, problem, setProblem, run } = useSending()

  async function add(event: FormEvent) {
    event.preventDefault()
    const amount = readAmount(written)
    if (!amount) return setProblem(NOT_AN_AMOUNT)
    if (await run(() => send('POST', 'regular', { kind, label, amount, frequency }))) setWritten('')
  }
  return (
    <form onSubmit={add} className="space-y-3 p-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
        <Field label={title}>
          <select value={label} onChange={event => setLabel(event.target.value)} className={inputStyle}>
            {Object.entries(types).map(([value, name]) => <option key={value} value={value}>{name}</option>)}
          </select>
        </Field>
        <Field label={`Amount, in ${currency}`}><AmountInput value={written} onChange={setWritten} /></Field>
        <Field label="How often">
          <select value={frequency} onChange={event => setFrequency(event.target.value as RecurrenceFrequency)} className={inputStyle}>
            {Object.entries(FREQUENCIES).map(([value, name]) => <option key={value} value={value}>{name}</option>)}
          </select>
        </Field>
        <button type="submit" disabled={busy} className={addButton}>{busy ? 'Adding…' : 'Add'}</button>
      </div>
      <Problem>{problem}</Problem>
    </form>
  )
}
