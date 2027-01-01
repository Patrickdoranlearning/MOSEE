import { useEffect, useMemo, useState } from 'react'
import { searchStocks, type Searchable } from '@/lib/search'

export interface MarketResult {
  symbol: string
  name: string
  exchange: string
  type: string
}

const NONE: MarketResult[] = []

/**
 * Company names MOSEE does not know, resolved to tickers by Yahoo. Only asked when
 * our own list has few matches, and after a short pause in typing. `funds` adds ETFs.
 * `searching` is true until Yahoo has answered: nothing found is only known after that.
 */
export function useMarketSearch(query: string, localTickers: string[], funds = false): { market: MarketResult[]; searching: boolean } {
  const [found, setFound] = useState<{ query: string; results: MarketResult[] }>({ query: '', results: NONE })
  const q = query.trim()
  const wanted = q.length >= 2 && localTickers.length < 3

  useEffect(() => {
    if (!wanted) return
    let cancelled = false
    const show = (results: MarketResult[]) => {
      if (!cancelled) setFound({ query: q, results })
    }
    const timer = setTimeout(() => {
      fetch(`/api/ticker-search?q=${encodeURIComponent(q)}${funds ? '&funds=1' : ''}`)
        .then(res => res.json())
        .then(data => show(Array.isArray(data?.results) ? data.results : NONE))
        .catch(() => show(NONE))
    }, 300)
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [q, wanted, funds])

  if (!wanted) return { market: NONE, searching: false }
  if (found.query !== q) return { market: NONE, searching: true }
  const local = new Set(localTickers.map(t => t.toUpperCase()))
  return { market: found.results.filter(m => !local.has(m.symbol.toUpperCase())), searching: false }
}

/** Our own list first, then Yahoo. Rated stocks that only Yahoo found still count as ours. */
export function useStockSearch<T extends Searchable>(stocks: T[] | undefined, query: string) {
  const local = useMemo(
    () => (stocks && query.trim() ? searchStocks(stocks, query).slice(0, 8) : []),
    [stocks, query],
  )
  const { market, searching } = useMarketSearch(query, local.map(stock => stock.ticker))
  const found = new Set(market.map(m => m.symbol.toUpperCase()))
  const rated = found.size > 0 && stocks ? stocks.filter(stock => found.has(stock.ticker.toUpperCase())) : []
  const ratedTickers = new Set(rated.map(stock => stock.ticker.toUpperCase()))
  return {
    results: [...local, ...rated],
    others: market.filter(m => !ratedTickers.has(m.symbol.toUpperCase())),
    searching,
  }
}
