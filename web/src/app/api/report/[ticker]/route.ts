import { NextRequest, NextResponse } from 'next/server'
import { getIndustryPeers, getStockAnalysis } from '@/lib/db'
import { buildReport } from '@/lib/report/build'
import { named } from '@/lib/report/facts'
import { parseTicker } from '@/lib/ticker'

interface RouteContext {
  params: Promise<{ ticker: string }>
}

export async function GET(_request: NextRequest, context: RouteContext): Promise<NextResponse> {
  const { ticker } = await context.params
  const sanitizedTicker = parseTicker(ticker)
  if (!sanitizedTicker) {
    return NextResponse.json({ error: 'Invalid ticker symbol' }, { status: 400 })
  }

  try {
    const stock = await getStockAnalysis(sanitizedTicker)
    if (!stock) {
      return NextResponse.json({ error: 'Stock not found', ticker: sanitizedTicker }, { status: 404 })
    }

    // The report is still worth having without the comparison.
    const industry = named(stock.industry)
    const peers = industry
      ? await getIndustryPeers(industry, stock.ticker).catch(error => {
        console.error('Report competitors failed:', error)
        return []
      })
      : []

    const pdf = Buffer.from(buildReport(stock, peers))
    return new NextResponse(pdf, {
      status: 200,
      headers: {
        'Content-Type': 'application/pdf',
        'Content-Disposition': `attachment; filename="${sanitizedTicker}_MOSEE_Report.pdf"`,
        'Content-Length': pdf.length.toString(),
      },
    })
  } catch (error) {
    console.error('Error generating PDF:', error)
    return NextResponse.json({ error: 'Error generating report' }, { status: 500 })
  }
}
