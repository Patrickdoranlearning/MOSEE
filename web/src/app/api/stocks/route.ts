import { NextResponse } from 'next/server'
import { getStockList } from '@/lib/db'
import { pendingStocks } from '@/lib/company-names'
import { toColumns, type StockListPayload } from '@/lib/stock-list'

export const dynamic = 'force-dynamic'

/** The whole stock list, shared by every list page and search box. */
export async function GET() {
  try {
    const analysed = await getStockList()
    const payload: StockListPayload = {
      analysed: toColumns(analysed),
      pending: toColumns(pendingStocks(analysed)),
    }
    return NextResponse.json(payload, {
      // Vercel's network answers most requests; its copy is never more than 10 minutes old.
      headers: { 'Cache-Control': 'public, max-age=0, s-maxage=300, stale-while-revalidate=300' },
    })
  } catch (error) {
    console.error('GET /api/stocks failed:', error)
    return NextResponse.json({ error: 'The stock list is not available right now.' }, { status: 500 })
  }
}
