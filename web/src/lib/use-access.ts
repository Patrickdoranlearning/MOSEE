import { useEffect, useSyncExternalStore } from 'react'
import { useSession } from 'next-auth/react'

/** What the signed-in person may use. Only decides which buttons to show: the server checks each request. */
interface Shown { ai: boolean; owner: boolean }

const NOTHING: Shown = { ai: false, owner: false }
const STALE_MS = 60_000
let state: { person: string; shown: Shown | null } | null = null
let askedAt = 0
const listeners = new Set<() => void>()

function set(next: typeof state) {
  state = next
  listeners.forEach(listener => listener())
}

/** Somebody may have been approved, or no longer be, since this page was last looked at. */
function onReturn() {
  if (document.visibilityState === 'visible' && state?.shown && Date.now() - askedAt > STALE_MS) void load(state.person)
}

function subscribe(listener: () => void) {
  if (listeners.size === 0) document.addEventListener('visibilitychange', onReturn)
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
    if (listeners.size === 0) document.removeEventListener('visibilitychange', onReturn)
  }
}

async function load(person: string) {
  // What is already on show stays until the answer is there.
  const before = state?.person === person ? state.shown : null
  askedAt = Date.now()
  set({ person, shown: before })
  let shown: Shown
  try {
    const response = await fetch('/api/access')
    if (response.status === 401) shown = NOTHING
    else if (!response.ok) throw new Error(String(response.status))
    else shown = await response.json()
  } catch {
    // The buttons stay for somebody approved who lost their signal. The server still says no to others.
    shown = before ?? { ai: true, owner: false }
  }
  // Somebody else may have signed in meanwhile.
  if (state?.person === person) set({ person, shown })
}

/** Null while it is not known yet. Asked once for each person, however many buttons need it. */
export function useAccess(): Shown | null {
  const { data, status } = useSession()
  const person = data?.user?.id ?? null
  const known = useSyncExternalStore(subscribe, () => state, () => null)
  useEffect(() => {
    // Also when a new page brings new buttons, in case the answer has changed.
    if (person && (state?.person !== person || Date.now() - askedAt > STALE_MS)) void load(person)
    if (!person && status === 'unauthenticated' && state) set(null)
  }, [person, status])
  if (status === 'loading') return null
  if (!person) return NOTHING
  return known?.person === person ? known.shown : null
}
