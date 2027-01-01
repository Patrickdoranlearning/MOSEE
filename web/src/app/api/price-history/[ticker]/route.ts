import { NextRequest, NextResponse } from 'next/server'
import { sql } from '@/lib/pg'
import { parseTicker } from '@/lib/ticker'

/** Every stored daily close of one stock, in the currency it trades in. */
export async function GET(_request: NextRequest, { params }: { params: Promise<{ ticker: string }> }) {
  const ticker = parseTicker((await params).ticker)
  if (!ticker) return NextResponse.json({ error: 'That is not a ticker.' }, { status: 400 })
  try {
    const { rows } = await sql`
      SELECT year, days, closes, currency FROM mosee_price_history WHERE ticker = ${ticker} ORDER BY year
    `
    return NextResponse.json(
      { currency: rows.at(-1)?.currency ?? null, years: rows.map(({ year, days, closes }) => ({ year, days, closes: closes.map(Number) })) },
      // New prices arrive once a night at most.
      { headers: { 'Cache-Control': 'public, max-age=300, s-maxage=3600, stale-while-revalidate=3600' } },
    )
  } catch (error) {
    console.error(`GET /api/price-history/${ticker} failed:`, error)
    return NextResponse.json({ error: 'The prices are not available right now.' }, { status: 500 })
  }
}
