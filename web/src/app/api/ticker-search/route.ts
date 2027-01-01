import { NextRequest, NextResponse } from 'next/server'
import { listingsOfGermanCode, searchYahoo } from '@/lib/yahoo-search'

// Resolve a company name (or partial ticker) to candidate tickers via Yahoo's
// public search endpoint. /api/stocks only knows tickers in MOSEE's own list, so this fills the name -> ticker gap (e.g. "everplay" -> EVPL.L).
export async function GET(request: NextRequest) {
  const q = request.nextUrl.searchParams.get('q')?.trim()

  if (!q) {
    return NextResponse.json({ error: 'Missing query parameter "q"' }, { status: 400 })
  }

  // MOSEE only analyses companies, but a person can own a fund.
  const types = request.nextUrl.searchParams.get('funds') ? ['EQUITY', 'ETF'] : ['EQUITY']
  const found = await searchYahoo(q, types)
  if (!found) return NextResponse.json({ results: [], error: true })
  const german = (await listingsOfGermanCode(q, found, types)) ?? []
  const known = new Set(german.map(listing => listing.symbol))
  return NextResponse.json({ results: [...german, ...found.filter(listing => !known.has(listing.symbol))].slice(0, 8) })
}
