'use client'

import { useState, type FormEvent } from 'react'
import { readAmount } from '@/lib/read-amount'
import { accountLabel, formatMoney, showDay, type MyMoney, type SavingsAccount } from '@/types/wealth-tree'
import { addButton, AmountInput, Field, inputStyle, Problem, Row, Section, useSending, type Send } from './parts'

const NOT_AN_AMOUNT = 'Type the balance as a number, for example 2500.'

export function SavingsSection({ data, send }: { data: MyMoney; send: Send }) {
  return (
    <Section title="Savings" total={formatMoney(data.totals.savings, data.currency, 0)}>
      {data.savings.length > 0 && (
        <ul className="divide-y divide-gray-100 border-b border-gray-100">
          {data.savings.map(account => (
            <Row
              key={account.name}
              title={accountLabel(account.name)}
              detail={`Balance on ${showDay(account.day)}`}
              amount={formatMoney(account.balance, data.currency)}
              edit={close => <EditBalance account={account} currency={data.currency} send={send} close={close} />}
              removeQuestion={`Remove ${accountLabel(account.name)} and its past balances?`}
              onRemove={() => send('DELETE', `savings-accounts?name=${encodeURIComponent(account.name)}`)}
            />
          ))}
        </ul>
      )}
      <AddAccount data={data} send={send} />
    </Section>
  )
}

function EditBalance({ account, currency, send, close }: { account: SavingsAccount; currency: string; send: Send; close: () => void }) {
  const [written, setWritten] = useState(String(account.balance))
  const { busy, problem, setProblem, run } = useSending()

  async function save(event: FormEvent) {
    event.preventDefault()
    const balance = readAmount(written)
    if (balance === null) return setProblem(NOT_AN_AMOUNT)
    if (await run(() => send('PUT', 'savings-accounts', { name: account.name, balance }))) close()
  }
  return (
    <form onSubmit={save} className="space-y-3">
      <Field label={`Balance now, in ${currency}`}><AmountInput value={written} onChange={setWritten} /></Field>
      <Problem>{problem}</Problem>
      <button type="submit" disabled={busy} className={addButton}>{busy ? 'Saving…' : 'Save'}</button>
    </form>
  )
}

function AddAccount({ data, send }: { data: MyMoney; send: Send }) {
  const [name, setName] = useState('')
  const [written, setWritten] = useState('')
  const { busy, problem, setProblem, run } = useSending()

  async function add(event: FormEvent) {
    event.preventDefault()
    const wanted = name.trim()
    const balance = readAmount(written)
    if (balance === null) return setProblem(NOT_AN_AMOUNT)
    // Saving under a name that is there would replace that account's balance.
    const same = (account: SavingsAccount) => [account.name, accountLabel(account.name)].some(known => known.toLowerCase() === wanted.toLowerCase())
    if (data.savings.some(same)) return setProblem(`${wanted} is already in the list. Use Change to update its balance.`)
    if (await run(() => send('PUT', 'savings-accounts', { name: wanted, balance }))) {
      setName('')
      setWritten('')
    }
  }
  return (
    <form onSubmit={add} className="space-y-3 p-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
        <Field label="Add an account">
          <input type="text" required maxLength={80} value={name} placeholder="Credit union" autoComplete="off"
            onChange={event => setName(event.target.value)} className={inputStyle} />
        </Field>
        <Field label={`Balance now, in ${data.currency}`}><AmountInput value={written} onChange={setWritten} /></Field>
        <button type="submit" disabled={busy} className={addButton}>{busy ? 'Adding…' : 'Add'}</button>
      </div>
      <Problem>{problem}</Problem>
    </form>
  )
}
