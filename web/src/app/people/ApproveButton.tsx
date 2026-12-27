'use client'

import { useState, useTransition } from 'react'
import { useRouter } from 'next/navigation'

export function ApproveButton({ id, who, approved }: { id: string; who: string; approved: boolean }) {
  const router = useRouter()
  const [sending, setSending] = useState(false)
  // The button follows the list, which may also have been changed on another screen.
  const [refreshing, startRefresh] = useTransition()
  const saving = sending || refreshing
  const [failed, setFailed] = useState(false)

  const change = async () => {
    setSending(true)
    setFailed(false)
    try {
      const response = await fetch('/api/people', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id, approved: !approved }),
      })
      if (!response.ok) throw new Error(String(response.status))
      startRefresh(() => router.refresh())
    } catch {
      setFailed(true)
    } finally {
      setSending(false)
    }
  }

  return (
    <div className="shrink-0 sm:text-right">
      <div className="flex items-center gap-3 sm:justify-end">
        {approved && <span className="text-sm font-medium text-green-700">Approved</span>}
        <button
          type="button"
          onClick={change}
          disabled={saving}
          aria-label={`${approved ? 'Remove approval from' : 'Approve'} ${who}`}
          className={`min-h-11 cursor-pointer rounded-lg px-5 text-sm font-medium disabled:opacity-50 ${
            approved ? 'border border-gray-300 text-gray-700 hover:bg-gray-50' : 'bg-indigo-600 text-white hover:bg-indigo-700'
          }`}
        >
          {saving ? 'Saving...' : approved ? 'Remove' : 'Approve'}
        </button>
      </div>
      {failed && <p role="alert" className="mt-1 text-sm text-red-700">That was not saved. Please try again.</p>}
    </div>
  )
}
