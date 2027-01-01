import { useMemo, useState } from 'react'
import { applyFilters, extraFields, isFiltered, NO_FILTERS, readFilters, sortFor, writeFilters, type Filters, type Limits } from '@/lib/stock-filters'
import { bestFirst, isSortField, sortStocks, type Sort, type SortField } from '@/lib/stock-sort'
import { searchStocksAndIndustries } from '@/lib/search'
import { useMarketSearch } from '@/lib/use-market-search'
import type { ListStock } from '@/types/mosee'

const NO_TICKERS: string[] = []

/**
 * Filters, sorting and page number all live in the web address, so Back returns to the same
 * list and a search can be bookmarked. `replaceState` keeps each change out of the history:
 * Back leaves the page instead of undoing one filter at a time.
 */
function writeAddress(change: (params: URLSearchParams) => void): string {
  // Read afresh, so two quick changes in a row do not undo each other.
  const params = new URLSearchParams(window.location.search)
  change(params)
  const text = params.toString()
  window.history.replaceState(null, '', text ? `?${text}` : window.location.pathname)
  return text
}

function readSort(params: URLSearchParams): Sort | null {
  const [field, direction] = (params.get('sort') ?? '').split('.')
  return isSortField(field) && (direction === 'asc' || direction === 'desc') ? { field, direction } : null
}

const positiveInteger = (text: string | null) => {
  const value = Number(text)
  return Number.isInteger(value) && value > 0 ? value : null
}

/** Everything the address says about the list. */
function readView(address: string) {
  const params = new URLSearchParams(address)
  const filters = readFilters(params)
  return {
    filters,
    filtered: isFiltered(filters),
    chosenSort: readSort(params),
    chosenPage: positiveInteger(params.get('page')),
    chosenSize: positiveInteger(params.get('rows')),
  }
}

interface Options<T> {
  stocks: T[]
  /** Off until the full list is in: a part of it is never filtered or counted. */
  ready: boolean
  /** The address after the "?". */
  query: string
  defaultSort: SortField
  pageSizes?: number[]
  /** Columns this page shows whatever the filters, which other pages only add when needed. */
  ownColumns?: SortField[]
}

export function useStockView<T extends ListStock>({ stocks, ready, query, defaultSort, pageSizes = [50], ownColumns = [] }: Options<T>) {
  // The router reports a new address a moment later. Until it does, use the one just written,
  // or a ticked box would untick and tick itself again.
  const [reported, setReported] = useState(query)
  const [clears, setClears] = useState(0)
  const [written, setWritten] = useState<string | null>(null)
  if (query !== reported) {
    setReported(query)
    setWritten(null)
  }
  const changeAddress = (change: (params: URLSearchParams) => void) => setWritten(writeAddress(change))
  const address = query === reported ? written ?? query : query

  const { filters, filtered, chosenSort, chosenPage, chosenSize } = useMemo(() => readView(address), [address])
  const unknown = useMemo(() => ready && filters.q !== '' && searchStocksAndIndustries(stocks, filters.q).length === 0, [stocks, ready, filters.q])
  const { market } = useMarketSearch(unknown ? filters.q : '', NO_TICKERS)
  const meant = market.map(listing => listing.symbol.toUpperCase()).join(' ')
  const result = useMemo(() => (ready ? applyFilters(stocks, filters, meant.split(' ')) : null), [stocks, ready, filters, meant])
  const sort = chosenSort ?? bestFirst(sortFor(filters) ?? defaultSort)
  const { field, direction } = sort
  // The first rows are the top of the unfiltered list in its default order. For any other
  // view they would be the wrong ones, so that view waits for the full list.
  const waiting = !ready && (filtered || chosenSort !== null || chosenPage !== null)
  const rows = useMemo(
    () => (result ? sortStocks(result.matches, { field, direction }) : waiting ? [] : stocks),
    [result, waiting, stocks, field, direction],
  )

  return {
    ready,
    filters,
    filtered,
    waiting,
    result,
    total: stocks.length,
    rows,
    sort,
    page: chosenPage ?? 1,
    pageSize: chosenSize && pageSizes.includes(chosenSize) ? chosenSize : 50,
    pageSizes,
    setFilters: (change: Partial<Filters>) => changeAddress(next => {
      const before = readFilters(next)
      writeFilters(next, { ...before, ...change })
      next.delete('page')
      // Its column goes with the filter, and an order nobody can see would mislead.
      const sorted = readSort(next)?.field
      if (sorted && !ownColumns.includes(sorted) && extraFields(before).includes(sorted) && !extraFields(readFilters(next)).includes(sorted)) next.delete('sort')
    }),
    /** A one-tap button sets every limit, and its own order unless a heading is clicked after. */
    setLimits: (limits: Limits) => changeAddress(next => {
      writeFilters(next, { ...readFilters(next), ...limits, held: false })
      next.delete('page')
      next.delete('sort')
    }),
    clearFilters: () => {
      changeAddress(next => {
        writeFilters(next, NO_FILTERS)
        next.delete('page')
        next.delete('sort')
      })
      setClears(count => count + 1)
    },
    /** Goes up at each Clear, so the search box drops text it has not sent yet. */
    clears,
    /** The same heading again turns the order round. */
    setSort: (next: SortField) => {
      if (!ready) return // sorting only the first rows would mislead
      const chosen: Sort = next === field ? { field, direction: direction === 'asc' ? 'desc' : 'asc' } : bestFirst(next)
      changeAddress(params => {
        params.set('sort', `${chosen.field}.${chosen.direction}`)
        params.delete('page')
      })
    },
    setPage: (page: number) => changeAddress(next => (page > 1 ? next.set('page', String(page)) : next.delete('page'))),
    setPageSize: (rowsPerPage: number) => changeAddress(next => {
      next.set('rows', String(rowsPerPage))
      next.delete('page')
    }),
  }
}

export type StockView<T extends ListStock = ListStock> = ReturnType<typeof useStockView<T>>
