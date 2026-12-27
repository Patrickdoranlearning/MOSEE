import { useEffect, useSyncExternalStore } from 'react'
import { fromColumns, type StockList, type StockListPayload } from '@/lib/stock-list'

const FRESH_MS = 5 * 60 * 1000

interface State {
  list: StockList | null
  /** The last download failed. With a list present, its figures are older than they should be. */
  failed: boolean
}

// One copy for the whole app: moving between pages does not download it again.
const EMPTY: State = { list: null, failed: false }
let state = EMPTY
let loadedAt = 0
let loading = false
const listeners = new Set<() => void>()

function update(next: State) {
  state = next
  listeners.forEach(listener => listener())
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

/** `changed`: a stock was just re-analysed, so skip every stored copy, Vercel's included. */
export async function loadStockList({ changed = false } = {}) {
  if (loading || (!changed && state.list && !state.failed && Date.now() - loadedAt < FRESH_MS)) return
  loading = true
  if (state.failed) update({ list: state.list, failed: false })
  try {
    const response = await fetch(changed ? `/api/stocks?after=${Date.now()}` : '/api/stocks', { signal: AbortSignal.timeout(45_000) })
    if (!response.ok) throw new Error(`Stock list failed (${response.status})`)
    const payload = (await response.json()) as StockListPayload
    loadedAt = Date.now()
    update({ list: { analysed: fromColumns(payload.analysed), pending: fromColumns(payload.pending) }, failed: false })
  } catch {
    update({ list: state.list, failed: true })
  } finally {
    loading = false
  }
}

/** Every stock, once downloaded. Reloaded when the app is reopened after a while. */
export function useStockList(enabled = true): State {
  const current = useSyncExternalStore(subscribe, () => state, () => EMPTY)

  useEffect(() => {
    if (!enabled) return
    void loadStockList()
    const onVisible = () => {
      if (document.visibilityState === 'visible') void loadStockList()
    }
    document.addEventListener('visibilitychange', onVisible)
    return () => document.removeEventListener('visibilitychange', onVisible)
  }, [enabled])

  return current
}
