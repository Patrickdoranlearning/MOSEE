import { NextRequest, NextResponse } from 'next/server'
import { auth } from '@/auth'
import { getFafRuns, getIndustryPeers, getStockAnalysis } from '@/lib/db'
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

    // On the site only signed-in people can read FAF's report, so the same goes for the PDF.
    // It is worth having without it too.
    const faf = await auth()
      .then(session => (session?.user?.id ? getFafRuns(stock.ticker) : null))
      .then(runs => (runs?.finished?.report ? { report: runs.finished.report, askedOn: runs.finished.requested_at } : null))
      .catch(error => {
        console.error('Report FAF section failed:', error)
        return null
      })

    const pdf = Buffer.from(buildReport(stock, peers, faf))
    return new NextResponse(pdf, {
      status: 200,
      headers: {
        'Content-Type': 'application/pdf',
        'Cache-Control': 'private, no-store',
        'Content-Disposition': `attachment; filename="${sanitizedTicker}_MOSEE_Report.pdf"`,
        'Content-Length': pdf.length.toString(),
      },
    })
  } catch (error) {
    console.error('Error generating PDF:', error)
    return NextResponse.json({ error: 'Error generating report' }, { status: 500 })
  }
}
