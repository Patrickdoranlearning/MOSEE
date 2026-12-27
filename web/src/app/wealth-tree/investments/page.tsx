'use client'

import { useState, useEffect } from 'react'
import { TeachingCard } from '@/components/wealth-tree/TeachingCard'
import { useMoney } from '@/components/wealth-tree/Currency'
import Link from 'next/link'
import { formatMoney, oldPriceNote, type ValuedInvestment } from '@/types/wealth-tree'

// Stocks and funds are added on My Money, where their price is looked up.
const ASSET_TYPES = [
  { value: 'bond', label: 'Bond' },
  { value: 'real_estate', label: 'Real Estate' },
  { value: 'crypto', label: 'Crypto' },
  { value: 'cash', label: 'Cash' },
  { value: 'other', label: 'Other' },
]

const ACCOUNT_TYPES = [
  { value: 'taxable', label: 'Taxable' },
  { value: 'ira', label: 'IRA' },
  { value: '401k', label: '401(k)' },
  { value: 'roth', label: 'Roth IRA' },
  { value: 'hsa', label: 'HSA' },
  { value: 'savings', label: 'Savings' },
  { value: 'other', label: 'Other' },
]

export default function InvestmentsPage() {
  const money = useMoney()
  const [investments, setInvestments] = useState<ValuedInvestment[]>([])
  const [failed, setFailed] = useState(false)
  const [loading, setLoading] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [showForm, setShowForm] = useState(false)
  const [form, setForm] = useState({
    asset_type: 'bond',
    name: '',
    purchase_date: '',
    purchase_price: '',
    quantity: '',
    current_value: '',
    account: 'taxable',
    notes: '',
  })

  useEffect(() => {
    fetchInvestments()
  }, [])

  async function fetchInvestments() {
    try {
      const res = await fetch('/api/wealth-tree/investments')
      if (res.ok) {
        const data = await res.json()
        setInvestments(data)
      }
    } catch (e) {
      console.error('Failed to fetch investments:', e)
    } finally {
      setLoading(false)
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setSubmitting(true)
    try {
      const res = await fetch('/api/wealth-tree/investments', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          ...form,
          purchase_price: form.purchase_price ? Number(form.purchase_price) : undefined,
          quantity: form.quantity ? Number(form.quantity) : undefined,
          current_value: form.current_value ? Number(form.current_value) : undefined,
          purchase_date: form.purchase_date || undefined,
          notes: form.notes || undefined,
        }),
      })
      setFailed(!res.ok)
      if (res.ok) {
        await fetchInvestments()
        setForm({ asset_type: 'bond', name: '', purchase_date: '', purchase_price: '', quantity: '', current_value: '', account: 'taxable', notes: '' })
        setShowForm(false)
      }
    } catch (e) {
      setFailed(true)
      console.error('Failed to add investment:', e)
    } finally {
      setSubmitting(false)
    }
  }

  async function handleDelete(id: string) {
    try {
      const res = await fetch(`/api/wealth-tree/investments?id=${id}`, { method: 'DELETE' })
      setFailed(!res.ok)
      if (res.ok) {
        setInvestments(investments.filter(i => i.id !== id))
      }
    } catch (e) {
      setFailed(true)
      console.error('Failed to delete:', e)
    }
  }

  const totalValue = investments.reduce((sum, i) => sum + (i.value ?? 0), 0)
  const withoutValue = investments.filter(i => i.value === null).length
  // Something without a known cost says nothing about the return.
  const compared = investments.filter(i => i.value !== null && i.cost !== null)
  const comparedCost = compared.reduce((sum, i) => sum + i.cost!, 0)
  const comparedValue = compared.reduce((sum, i) => sum + i.value!, 0)
  const totalCost = investments.reduce((sum, i) => sum + (i.cost ?? 0), 0)
  const withoutCost = investments.filter(i => i.cost === null).length
  const totalReturn = comparedCost > 0 ? ((comparedValue - comparedCost) / comparedCost) * 100 : null

  if (loading) {
    return (
      <div className="flex items-center justify-center py-20">
        <div className="animate-spin h-8 w-8 border-4 border-green-600 border-t-transparent rounded-full" />
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Investments</h1>
          <p className="text-gray-500 text-sm mt-1">Cure 3: Make thy gold multiply</p>
        </div>
        <button
          onClick={() => setShowForm(!showForm)}
          className="px-4 py-2 bg-green-600 text-white rounded-lg text-sm font-medium hover:bg-green-700 transition-colors"
        >
          {showForm ? 'Cancel' : '+ Add Other Investment'}
        </button>
      </div>

      <p className="rounded-lg bg-green-50 px-4 py-3 text-sm text-green-900">
        Stocks and funds are added on <Link href="/wealth-tree/money" className="font-semibold underline">My Money</Link>, where their price is looked up for you. Add anything else here.
      </p>
      {failed && <p role="alert" className="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">That was not saved. Please try again.</p>}

      <TeachingCard topics={['investing', 'risk']} />

      {/* Summary Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="bg-white rounded-xl border border-gray-200 p-4">
          <p className="text-sm text-gray-500">Portfolio Value</p>
          <p className="text-2xl font-bold text-gray-900">{money(totalValue)}</p>
          {withoutValue > 0 && <p className="text-xs text-amber-700">Without {withoutValue} that {withoutValue === 1 ? 'has' : 'have'} no price right now</p>}
        </div>
        <div className="bg-white rounded-xl border border-gray-200 p-4">
          <p className="text-sm text-gray-500">Paid (at today&apos;s exchange rates)</p>
          <p className="text-2xl font-bold text-gray-900">{withoutCost > 0 && withoutCost === investments.length ? 'Not known' : money(totalCost)}</p>
          {withoutCost > 0 && withoutCost < investments.length && <p className="text-xs text-amber-700">Without {withoutCost} whose cost is not known</p>}
        </div>
        <div className="bg-white rounded-xl border border-gray-200 p-4">
          <p className="text-sm text-gray-500">Total Return</p>
          <p className={`text-2xl font-bold ${totalReturn === null ? 'text-gray-400' : totalReturn >= 0 ? 'text-green-600' : 'text-red-600'}`}>
            {totalReturn === null ? 'Not known' : `${totalReturn >= 0 ? '+' : ''}${totalReturn.toFixed(1)}%`}
          </p>
        </div>
      </div>

      {/* Add Form */}
      {showForm && (
        <form onSubmit={handleSubmit} className="bg-white rounded-xl border border-gray-200 p-6 space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Asset Type</label>
              <select value={form.asset_type} onChange={e => setForm({ ...form, asset_type: e.target.value })}
                className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-green-500 focus:border-green-500 outline-none">
                {ASSET_TYPES.map(t => <option key={t.value} value={t.value}>{t.label}</option>)}
              </select>
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Name</label>
              <input type="text" value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} required
                placeholder="e.g. State savings bond"
                className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-green-500 focus:border-green-500 outline-none" />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Purchase Date</label>
              <input type="date" value={form.purchase_date} onChange={e => setForm({ ...form, purchase_date: e.target.value })}
                className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-green-500 focus:border-green-500 outline-none" />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Purchase Price</label>
              <input type="number" step="0.01" value={form.purchase_price} onChange={e => setForm({ ...form, purchase_price: e.target.value })}
                placeholder="0.00"
                className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-green-500 focus:border-green-500 outline-none" />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Quantity</label>
              <input type="number" step="0.0001" value={form.quantity} onChange={e => setForm({ ...form, quantity: e.target.value })}
                placeholder="0"
                className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-green-500 focus:border-green-500 outline-none" />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Current Value</label>
              <input type="number" step="0.01" value={form.current_value} onChange={e => setForm({ ...form, current_value: e.target.value })} required
                placeholder="0.00"
                className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-green-500 focus:border-green-500 outline-none" />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Account</label>
              <select value={form.account} onChange={e => setForm({ ...form, account: e.target.value })}
                className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-green-500 focus:border-green-500 outline-none">
                {ACCOUNT_TYPES.map(t => <option key={t.value} value={t.value}>{t.label}</option>)}
              </select>
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Notes</label>
              <input type="text" value={form.notes} onChange={e => setForm({ ...form, notes: e.target.value })}
                placeholder="Optional notes"
                className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-green-500 focus:border-green-500 outline-none" />
            </div>
          </div>
          <button type="submit" disabled={submitting}
            className="px-6 py-2 bg-green-600 text-white rounded-lg text-sm font-medium hover:bg-green-700 transition-colors disabled:opacity-50">
            {submitting ? 'Adding...' : 'Add Investment'}
          </button>
        </form>
      )}

      {/* Investments Table */}
      <div className="bg-white rounded-xl border border-gray-200 overflow-hidden">
        {investments.length === 0 ? (
          <div className="p-12 text-center">
            <p className="text-gray-500">No investments yet. Add your first investment to start tracking.</p>
            <p className="text-sm text-gray-400 mt-2 italic">&ldquo;Put each coin to laboring that it may reproduce its kind.&rdquo;</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead className="bg-gray-50 border-b border-gray-200">
                <tr>
                  <th className="text-left text-xs font-medium text-gray-500 uppercase px-4 py-3">Asset</th>
                  <th className="text-left text-xs font-medium text-gray-500 uppercase px-4 py-3">Type</th>
                  <th className="text-right text-xs font-medium text-gray-500 uppercase px-4 py-3">Qty</th>
                  <th className="text-right text-xs font-medium text-gray-500 uppercase px-4 py-3">Cost</th>
                  <th className="text-right text-xs font-medium text-gray-500 uppercase px-4 py-3">Value</th>
                  <th className="text-right text-xs font-medium text-gray-500 uppercase px-4 py-3">Return</th>
                  <th className="text-left text-xs font-medium text-gray-500 uppercase px-4 py-3">Account</th>
                  <th className="px-4 py-3"></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {investments.map(inv => {
                  const returnPct = inv.gain === null ? null : inv.gain * 100
                  return (
                    <tr key={inv.id} className="hover:bg-gray-50">
                      <td className="px-4 py-3">
                        <div className="font-medium text-gray-900 text-sm">{inv.name}</div>
                        {inv.ticker && <div className="text-xs text-gray-500">{inv.ticker}{inv.quote && ` · ${formatMoney(inv.quote.price, inv.quote.currency)}${oldPriceNote(inv.quote)}`}</div>}
                      </td>
                      <td className="px-4 py-3 text-sm text-gray-600 capitalize">{inv.asset_type.replace('_', ' ')}</td>
                      <td className="px-4 py-3 text-sm text-gray-600 text-right">{inv.quantity || '-'}</td>
                      <td className="px-4 py-3 text-sm text-gray-600 text-right">{inv.cost === null ? '-' : money(inv.cost)}</td>
                      <td className="px-4 py-3 text-sm font-medium text-gray-900 text-right">{inv.value === null ? 'No price' : money(inv.value)}</td>
                      <td className={`px-4 py-3 text-sm font-medium text-right ${(returnPct ?? 0) >= 0 ? 'text-green-600' : 'text-red-600'}`}>
                        {returnPct === null ? '-' : `${returnPct >= 0 ? '+' : ''}${returnPct.toFixed(1)}%`}
                      </td>
                      <td className="px-4 py-3 text-sm text-gray-500 capitalize">{inv.account}</td>
                      <td className="px-4 py-3">
                        <button onClick={() => handleDelete(inv.id)}
                          className="text-gray-400 hover:text-red-500 transition-colors text-sm">
                          Delete
                        </button>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}
