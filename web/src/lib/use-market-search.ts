import { useEffect, useState } from 'react'

export interface MarketResult {
  symbol: string
  name: string
  exchange: string
  type: string
}

/**
 * Company names MOSEE does not know, resolved to tickers by Yahoo. Only asked when
 * our own list has few matches, and after a short pause in typing.
 */
export function useMarketSearch(query: string, localTickers: string[]): MarketResult[] {
  const [found, setFound] = useState<{ query: string; results: MarketResult[] }>({ query: '', results: [] })
  const q = query.trim()
  const wanted = q.length >= 2 && localTickers.length < 3

  useEffect(() => {
    if (!wanted) return
    let cancelled = false
    const timer = setTimeout(() => {
      fetch(`/api/ticker-search?q=${encodeURIComponent(q)}`)
        .then(res => res.json())
        .then(data => {
          if (!cancelled) setFound({ query: q, results: Array.isArray(data?.results) ? data.results : [] })
        })
        .catch(() => {})
    }, 300)
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [q, wanted])

  if (!wanted || found.query !== q) return []
  const local = new Set(localTickers.map(t => t.toUpperCase()))
  return found.results.filter(m => !local.has(m.symbol.toUpperCase()))
}
