'use client'

import { useEffect } from 'react'
import { useSession } from 'next-auth/react'
import { clearPickProblem, loadMyPicks, setPicksOwner, useMyPicks } from '@/lib/use-my-picks'

/** Loads My picks once for the whole app, and says so when a star could not be saved. */
export function MyPicksSync() {
  const { data: session, status } = useSession()
  const person = session?.user?.id
  const { problem } = useMyPicks()

  useEffect(() => {
    // Also reached when another tab signs out or changes account.
    if (status === 'loading') return
    setPicksOwner(person ?? null)
    if (!person) return
    // Picks may have changed on another device since.
    const onVisible = () => {
      if (document.visibilityState === 'visible') void loadMyPicks()
    }
    document.addEventListener('visibilitychange', onVisible)
    return () => document.removeEventListener('visibilitychange', onVisible)
  }, [status, person])

  if (!problem) return null
  return (
    <div
      role="alert"
      className="fixed inset-x-4 bottom-[calc(5rem+env(safe-area-inset-bottom))] z-[80] mx-auto flex max-w-md items-center justify-between gap-4 rounded-lg bg-gray-900 px-4 py-3 text-sm text-white shadow-lg xl:bottom-6"
    >
      {problem}
      <button type="button" onClick={clearPickProblem} className="shrink-0 font-semibold underline">Close</button>
    </div>
  )
}
