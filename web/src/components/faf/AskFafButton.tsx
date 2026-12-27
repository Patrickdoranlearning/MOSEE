'use client'

import { usePathname } from 'next/navigation'
import { useSession } from 'next-auth/react'
import { FafOrb } from './FafOrb'
import { openFaf, tickerOn, useFafWindow } from './faf-window'

/** Opens FAF's window. The one in the header is only FAF's orb, and is on every page. */
export function AskFafButton({ inHeader = false }: { inHeader?: boolean }) {
  const { status } = useSession()
  const { busy } = useFafWindow()
  const ticker = tickerOn(usePathname())
  if (status !== 'authenticated') return null
  return (
    <button
      type="button"
      onClick={() => openFaf(ticker)}
      aria-label={busy ? 'FAF is still answering. Open the chat' : 'Ask FAF'}
      aria-haspopup="dialog"
      title={inHeader ? 'Ask FAF' : undefined}
      className={`flex cursor-pointer items-center justify-center gap-2 rounded-lg text-sm font-medium ${busy ? 'faf-glow-ring' : ''} ${
        inHeader
          ? 'h-11 w-11 shrink-0 hover:bg-gray-100'
          : 'border border-gray-300 bg-white px-4 py-2 text-gray-800 hover:bg-gray-50'
      }`}
    >
      <FafOrb state={busy ? 'thinking' : 'idle'} size={inHeader ? 24 : 18} />
      {!inHeader && 'Ask FAF'}
    </button>
  )
}
