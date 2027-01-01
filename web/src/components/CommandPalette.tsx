'use client'

import { useState, useRef, useEffect, useCallback } from 'react'
import { useRouter } from 'next/navigation'
import { useStockSearch } from '@/lib/use-market-search'
import { loadStockList, useStockList } from '@/lib/use-stock-list'
import { StockRow, VERDICT_COLORS, formatCurrency } from '@/types/mosee'

const NONE: StockRow[] = []

export function CommandPalette() {
  const [isOpen, setIsOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [selectedIndex, setSelectedIndex] = useState(0)
  const inputRef = useRef<HTMLInputElement>(null)
  const router = useRouter()
  const { list, failed } = useStockList(isOpen)
  const stocks = list?.analysed ?? NONE
  const loading = !list && !failed

  // Cmd+K / Ctrl+K to open
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === 'k') {
        e.preventDefault()
        setIsOpen(prev => !prev)
      }
    }
    document.addEventListener('keydown', handler)
    return () => document.removeEventListener('keydown', handler)
  }, [])

  // Start clean each time
  useEffect(() => {
    if (isOpen) {
      setQuery('')
      setSelectedIndex(0)
    }
  }, [isOpen])

  const { results: found, others: marketCandidates, searching } = useStockSearch(stocks, query)
  const results = query.trim() ? found : stocks.slice(0, 8)

  useEffect(() => {
    setSelectedIndex(0)
  }, [query])

  const close = useCallback(() => {
    setIsOpen(false)
    setQuery('')
  }, [])

  const navigate = useCallback((ticker: string) => {
    router.push(`/stock/${ticker}`)
    close()
  }, [router, close])

  const handleKeyDown = (e: React.KeyboardEvent) => {
    const totalItems = results.length + marketCandidates.length + (query.trim() ? 1 : 0)
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setSelectedIndex(i => (i + 1) % totalItems)
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setSelectedIndex(i => (i - 1 + totalItems) % totalItems)
    } else if (e.key === 'Enter') {
      e.preventDefault()
      // NOV1 is not a ticker yet: wait for the company it stands for.
      if (results.length + marketCandidates.length === 0 && (searching || loading)) return
      if (selectedIndex < results.length) {
        navigate(results[selectedIndex].ticker)
      } else if (selectedIndex < results.length + marketCandidates.length) {
        navigate(marketCandidates[selectedIndex - results.length].symbol)
      } else if (query.trim()) {
        navigate(query.trim().toUpperCase())
      }
    } else if (e.key === 'Escape') {
      close()
    }
  }

  if (!isOpen) return null

  return (
    <div className="fixed inset-0 z-[100] flex items-start justify-center pt-2 sm:pt-[15vh]">
      {/* Backdrop */}
      <div
        className="absolute inset-0 bg-black/50 backdrop-blur-sm"
        onClick={close}
      />

      {/* Modal */}
      <div className="relative w-full max-w-xl mx-4 bg-white rounded-xl shadow-2xl overflow-hidden">
        {/* Search Input */}
        <div className="flex items-center px-4 border-b border-gray-200">
          <svg className="w-5 h-5 text-gray-400 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
          </svg>
          <input
            ref={inputRef}
            type="search"
            autoFocus
            enterKeyHint="search"
            autoCapitalize="off"
            autoCorrect="off"
            aria-label="Search stocks"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Search stocks..."
            className="w-full px-3 py-4 text-base focus:outline-none placeholder-gray-400"
          />
          <button onClick={close} className="sm:hidden py-3 pl-2 text-sm font-medium text-blue-600">Cancel</button>
          <kbd className="hidden sm:inline-flex items-center px-2 py-1 text-xs font-mono text-gray-400 bg-gray-100 rounded border border-gray-200">
            Esc
          </kbd>
        </div>

        {/* Results */}
        <div className="max-h-80 overflow-y-auto">
          {loading && <div className="px-4 py-6 text-center text-sm text-gray-500">Loading stocks…</div>}
          {!list && failed && (
            <div role="alert" className="px-4 py-4 text-center text-sm text-amber-800">
              The stock list did not load, so search is limited.{' '}
              <button onClick={() => void loadStockList()} className="font-semibold underline">Try again</button>
            </div>
          )}
          {list && searching && results.length === 0 && (
            <div role="status" className="px-4 py-6 text-center text-sm text-gray-500">Searching…</div>
          )}
          {list && !searching && results.length === 0 && marketCandidates.length === 0 && query.trim() && (
            <div className="px-4 py-6 text-center text-sm text-gray-500">
              No analyzed stocks match &ldquo;{query}&rdquo;
            </div>
          )}

          {results.map((stock, i) => (
            <button
              key={stock.ticker}
              className={`w-full flex items-center justify-between px-4 py-3 text-left transition-colors ${
                i === selectedIndex ? 'bg-blue-50' : 'hover:bg-gray-50'
              }`}
              onClick={() => navigate(stock.ticker)}
              onMouseEnter={() => setSelectedIndex(i)}
            >
              <div className="flex items-center gap-3 min-w-0">
                <span className="font-bold text-gray-900 shrink-0">{stock.ticker}</span>
                <span className="text-sm text-gray-500 truncate">
                  {stock.company_name || stock.ticker}
                </span>
              </div>
              <div className="flex items-center gap-3 shrink-0 ml-3">
                <span
                  className="px-2 py-0.5 text-xs font-semibold rounded-full text-white"
                  style={{ backgroundColor: VERDICT_COLORS[stock.verdict] }}
                >
                  {stock.verdict}
                </span>
                <span className="text-sm font-medium text-gray-700">
                  {formatCurrency(stock.current_price)}
                </span>
              </div>
            </button>
          ))}

          {/* Market search — resolve company names to tickers via Yahoo */}
          {marketCandidates.length > 0 && (
            <div className="px-4 pt-3 pb-1 text-xs font-semibold uppercase tracking-wide text-gray-400 border-t border-gray-100">
              Not analysed by MOSEE
            </div>
          )}
          {marketCandidates.map((m, i) => {
            const idx = results.length + i
            return (
              <button
                key={m.symbol}
                className={`w-full flex items-center justify-between px-4 py-3 text-left transition-colors ${
                  idx === selectedIndex ? 'bg-blue-50' : 'hover:bg-gray-50'
                }`}
                onClick={() => navigate(m.symbol)}
                onMouseEnter={() => setSelectedIndex(idx)}
              >
                <div className="flex items-center gap-3 min-w-0">
                  <span className="font-bold text-gray-900 shrink-0">{m.symbol}</span>
                  <span className="text-sm text-gray-500 truncate">{m.name}</span>
                </div>
                {m.exchange && (
                  <span className="text-xs text-gray-400 shrink-0 ml-3">{m.exchange}</span>
                )}
              </button>
            )
          })}

          {/* Search on market option */}
          {query.trim() && (
            <button
              className={`w-full flex items-center gap-3 px-4 py-3 text-left border-t border-gray-100 transition-colors ${
                selectedIndex === results.length + marketCandidates.length ? 'bg-blue-50' : 'hover:bg-gray-50'
              }`}
              onClick={() => navigate(query.trim().toUpperCase())}
              onMouseEnter={() => setSelectedIndex(results.length + marketCandidates.length)}
            >
              <svg className="w-4 h-4 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
              </svg>
              <span className="text-sm text-gray-600">
                Look up <span className="font-semibold text-gray-900">{query.trim().toUpperCase()}</span> on Yahoo Finance
              </span>
            </button>
          )}
        </div>

        {/* Footer hint */}
        <div className="hidden sm:flex items-center justify-between px-4 py-2 border-t border-gray-100 bg-gray-50 text-xs text-gray-400">
          <span>
            <kbd className="px-1.5 py-0.5 bg-white border border-gray-200 rounded font-mono">↑↓</kbd> navigate
            <span className="mx-2">|</span>
            <kbd className="px-1.5 py-0.5 bg-white border border-gray-200 rounded font-mono">↵</kbd> select
          </span>
          <span>{stocks.length} stocks indexed</span>
        </div>
      </div>
    </div>
  )
}
