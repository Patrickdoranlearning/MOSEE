import { useSyncExternalStore } from 'react'

/** The signed-in person's own picks. One copy for the whole app, so every star agrees. */
interface State {
  tickers: ReadonlySet<string> | null // null until loaded
  /** The list could not be loaded at all. */
  failed: boolean
  /** The server no longer knows this person. */
  signedOut: boolean
  /** A star that could not be saved, in words. */
  problem: string | null
}

const EMPTY: State = { tickers: null, failed: false, signedOut: false, problem: null }
const TIMEOUT_MS = 15_000
let state = EMPTY
/** What the server last said. */
let confirmed: ReadonlySet<string> | null = null
/** Stars tapped since, on or off. They win over the server's list until it includes them. */
const wanted = new Map<string, boolean>()
/** The save under way for each ticker. */
const saving = new Map<string, symbol>()
/** An answer was put aside, or a save is in doubt: ask again once nothing is being saved. */
let askAgain = false
let changes = 0
let loads = 0
let owner: string | null = null
const listeners = new Set<() => void>()

function update(change: Partial<State> = {}) {
  let tickers: Set<string> | null = null
  if (confirmed) {
    tickers = new Set(confirmed)
    for (const [ticker, on] of wanted) {
      if (on) tickers.add(ticker)
      else tickers.delete(ticker)
    }
  }
  state = { ...state, ...change, tickers }
  listeners.forEach(listener => listener())
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

export const currentPicks = () => state
export const isPicked = (ticker: string) => wanted.get(ticker.toUpperCase()) ?? confirmed?.has(ticker.toUpperCase()) ?? false

/** For a sign-out or a change of account: the next person must not see these stars. */
export function forgetMyPicks(signedOut = false) {
  loads += 1 // an answer still on its way belongs to the last person
  confirmed = null
  wanted.clear()
  saving.clear() // their saves may finish, but no longer change anything here
  askAgain = false
  update({ ...EMPTY, signedOut })
}

export async function loadMyPicks() {
  const load = ++loads
  const before = changes
  askAgain = false
  if (state.failed) update({ failed: false })
  try {
    const response = await fetch('/api/my-picks', { signal: AbortSignal.timeout(TIMEOUT_MS) })
    if (response.status === 401) {
      if (load === loads) forgetMyPicks(true)
      return
    }
    if (!response.ok) throw new Error(`My picks failed (${response.status})`)
    const tickers = (await response.json()) as string[]
    // A newer request, or a star tapped or saved in the meantime, knows better than this answer.
    if (load !== loads) return
    if (before !== changes || saving.size > 0) {
      askAgain = true
      loadIfNeeded()
      return
    }
    confirmed = new Set(tickers)
    wanted.clear()
    update({ failed: false, signedOut: false })
  } catch {
    if (load === loads && !confirmed) update({ failed: true })
  }
}

function loadIfNeeded() {
  if (askAgain && saving.size === 0) void loadMyPicks()
}

/** Called when it is known who is signed in, and again if another tab changes that. */
export function setPicksOwner(person: string | null) {
  // From nobody to somebody keeps a star tapped while the page was still finding out.
  if (!person || (owner && owner !== person)) forgetMyPicks(!person)
  owner = person
  if (person) void loadMyPicks()
}

/** The answer's status, or 0 when there was none. */
async function save(ticker: string, on: boolean): Promise<number> {
  try {
    const response = await fetch(`/api/my-picks?ticker=${encodeURIComponent(ticker)}`, {
      method: on ? 'PUT' : 'DELETE',
      signal: AbortSignal.timeout(TIMEOUT_MS),
    })
    return response.status
  } catch {
    return 0
  }
}

/** Adds the stock, or removes it if it is there. Shown at once, and undone if it was not saved. */
export async function togglePick(rawTicker: string): Promise<'done' | 'signed-out'> {
  const ticker = rawTicker.toUpperCase()
  wanted.set(ticker, !isPicked(ticker))
  changes += 1
  update({ problem: null })
  // The save under way sends this tap too, once it has its answer.
  if (saving.has(ticker)) return 'done'

  const mine = Symbol(ticker)
  saving.set(ticker, mine)
  let on = false
  let status = 0
  do {
    on = isPicked(ticker)
    status = await save(ticker, on)
    // Signed out, or another person signed in, while it was being saved.
    if (saving.get(ticker) !== mine) return state.signedOut ? 'signed-out' : 'done'
  } while (status >= 200 && status < 300 && isPicked(ticker) !== on)
  saving.delete(ticker)
  changes += 1 // a list asked for during the save may not have it

  if (status === 401) {
    forgetMyPicks(true)
    return 'signed-out'
  }
  if (status < 200 || status >= 300) {
    wanted.delete(ticker)
    update({ problem: `${ticker} was not ${on ? 'added to' : 'removed from'} My picks. Please try again.` })
    askAgain = true // without an answer the change may still have been saved
  } else if (confirmed) {
    const tickers = new Set(confirmed)
    if (on) tickers.add(ticker)
    else tickers.delete(ticker)
    confirmed = tickers
    wanted.delete(ticker)
    update()
  } else askAgain = true // until the list is here, `wanted` keeps the star as tapped
  loadIfNeeded()
  return 'done'
}

export const clearPickProblem = () => update({ problem: null })

export function useMyPicks(): State {
  return useSyncExternalStore(subscribe, currentPicks, () => EMPTY)
}

/** Only the star that changed is drawn again. */
export function useIsPicked(ticker: string): boolean {
  return useSyncExternalStore(subscribe, () => isPicked(ticker), () => false)
}
