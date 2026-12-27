/** Whether FAF's window is open, shared by its buttons on every page and the window itself. */
import { useSyncExternalStore } from 'react'

interface FafWindowState {
  open: boolean
  /** The stock on show. Null is a chat about nothing in particular. */
  ticker: string | null
  /** Goes up when the window is opened on another stock, which loads the chat about that one. */
  visit: number
  /** FAF is working on an answer. */
  busy: boolean
}

const CLOSED: FafWindowState = { open: false, ticker: null, visit: 0, busy: false }
let state = CLOSED
const listeners = new Set<() => void>()

function update(change: Partial<FafWindowState>) {
  state = { ...state, ...change }
  listeners.forEach(listener => listener())
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

/** On a page without a stock, the last chat is still there. */
export const openFaf = (ticker: string | null) =>
  update(ticker && ticker !== state.ticker ? { open: true, ticker, visit: state.visit + 1 } : { open: true })
/** The window itself moved on to a chat about something else. */
export const nowAbout = (ticker: string | null) => update({ ticker })
export const closeFaf = () => update({ open: false })
export const setFafBusy = (busy: boolean) => {
  if (busy !== state.busy) update({ busy })
}
export const useFafWindow = () => useSyncExternalStore(subscribe, () => state, () => CLOSED)

/** The stock a page is about, from its address. */
export function tickerOn(pathname: string): string | null {
  const [, page, ticker] = pathname.split('/')
  if (page !== 'stock' || !ticker) return null
  try {
    return decodeURIComponent(ticker).toUpperCase()
  } catch {
    return null
  }
}
