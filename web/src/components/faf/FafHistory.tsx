import { useCallback, useEffect, useRef, useState } from 'react'
import type { FafChatListing } from '@/lib/db'
import { Icon } from './icons'

type Row = Omit<FafChatListing, 'started_at'> & { started_at: string }

const day = (date: string) => new Date(date).toLocaleDateString('en-IE', { day: 'numeric', month: 'short', year: 'numeric' })

/** Earlier chats, over the top of the one on show. */
export function FafHistory({ current, onPick, onNew, onClose }: {
  current: string | null
  onPick: (id: string) => void
  onNew: () => void
  onClose: () => void
}) {
  const [rows, setRows] = useState<Row[] | null>(null)
  const [failed, setFailed] = useState(false)
  const back = useRef<HTMLButtonElement>(null)

  const load = useCallback(async () => {
    try {
      const response = await fetch('/api/faf-chat?list=1')
      if (!response.ok) throw new Error(String(response.status))
      setRows((await response.json()).chats)
      setFailed(false)
    } catch {
      setFailed(true)
    }
  }, [])
  useEffect(() => {
    back.current?.focus()
    const first = setTimeout(load, 0)
    return () => clearTimeout(first)
  }, [load])

  return (
    <div
      role="group"
      aria-label="Recent chats"
      onKeyDown={event => {
        // Back to the chat, and not out of FAF.
        if (event.key !== 'Escape') return
        event.preventDefault()
        onClose()
      }}
      className="absolute inset-0 z-10 flex flex-col bg-white"
    >
      <div className="flex items-center gap-1 border-b border-gray-200 px-2 py-2">
        <button ref={back} type="button" onClick={onClose} aria-label="Back to chat" className="flex h-11 w-11 cursor-pointer items-center justify-center rounded-lg text-gray-500 hover:bg-gray-100 hover:text-gray-900">
          <Icon name="back" />
        </button>
        <h2 className="min-w-0 flex-1 truncate text-sm font-semibold">Recent chats</h2>
        <button type="button" onClick={onNew} className="flex h-11 cursor-pointer items-center gap-1.5 rounded-lg px-3 text-xs text-gray-700 hover:bg-gray-100">
          <Icon name="fresh" className="h-3.5 w-3.5" />New
        </button>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-2 py-2" aria-live="polite">
        {failed ? (
          <div className="px-2 py-6 text-sm text-gray-600">
            <p>Your recent chats could not be loaded.</p>
            <button type="button" onClick={load} className="mt-3 h-11 cursor-pointer rounded-lg border border-gray-300 px-4 text-gray-800 hover:bg-gray-50">Try again</button>
          </div>
        ) : !rows ? <p className="px-2 py-6 text-sm text-gray-600">Loading your chats…</p>
          : rows.length === 0 ? <p className="px-4 py-10 text-center text-sm text-gray-600">Nothing here yet. Ask FAF something and it will be kept.</p> : (
            <ul className="space-y-0.5">
              {rows.map(row => (
                <li key={row.id}>
                  <button
                    type="button"
                    onClick={() => onPick(row.id)}
                    aria-current={row.id === current || undefined}
                    className="w-full cursor-pointer rounded-xl px-3 py-3 text-left hover:bg-gray-50 aria-[current]:bg-gray-100"
                  >
                    <span className="block truncate text-[15px] leading-tight">{row.title ?? `Chat about ${row.ticker}`}</span>
                    <span className="mt-1 block text-xs text-gray-500">{row.ticker ? `${row.ticker} · ` : ''}{day(row.started_at)}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
      </div>
    </div>
  )
}
