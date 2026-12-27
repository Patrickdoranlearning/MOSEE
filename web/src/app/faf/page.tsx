import Link from 'next/link'
import { auth } from '@/auth'
import { getAccess, mayUseAi } from '@/lib/access'
import { countFafRunsThisMonth, getFafListings, type FafListing } from '@/lib/db'
import { fafReady, monthlyLimit } from '@/lib/faf'
import { SIGNALS } from '@/lib/faf-report'
import { AskFafButton } from '@/components/faf/AskFafButton'
import { FafSearch } from './FafSearch'

export const metadata = { title: 'FAF | MOSEE' }
export const dynamic = 'force-dynamic'

export default async function FafPage() {
  let listings: FafListing[] = []
  let left = 0
  let approved = false
  let failed = false
  try {
    const userId = (await auth())?.user?.id
    const [found, used, access] = await Promise.all([
      getFafListings(), countFafRunsThisMonth(), userId ? getAccess(userId) : null,
    ])
    listings = found
    approved = mayUseAi(access)
    left = Math.max(0, monthlyLimit() - used)
  } catch (error) {
    console.error('FAF page failed:', error)
    failed = true
  }

  return (
    <div className="max-w-3xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
      <h1 className="text-3xl font-bold text-gray-900">FAF</h1>
      <p className="mt-1 text-gray-600">
        Talk to FAF about any company, from any page. Before you buy a stock, get its full report: FAF looks for reasons not to buy, in the latest results first, then in what competitors, customers and staff say.
      </p>
      {fafReady() && <div className="mt-4 flex"><AskFafButton /></div>}

      {failed ? (
        <p role="alert" className="mt-6 text-red-700">FAF&apos;s reports could not be loaded. Please try again in a few minutes.</p>
      ) : (
        <>
          {fafReady() && !approved ? (
            <p className="mt-6 text-gray-700">You can read FAF&apos;s reports below. Only approved people can ask FAF. Ask Patrick for access.</p>
          ) : fafReady() ? (
            <>
              <h2 className="mt-8 text-xl font-bold text-gray-900">Get a report</h2>
              <FafSearch />
              <p className="mt-2 text-sm text-gray-500">
                {left === 0 ? 'No reports left this month.' : `${left} ${left === 1 ? 'report' : 'reports'} left this month.`}
              </p>
            </>
          ) : (
            <p className="mt-6 text-gray-600">FAF is not switched on.</p>
          )}

          <h2 className="mt-10 mb-3 text-xl font-bold text-gray-900">Reports</h2>
          {listings.length === 0 && <p className="text-gray-600">No reports yet.</p>}
          <ul className="space-y-3">
            {listings.map(report => (
              <li key={report.ticker}>
                <Link
                  href={`/stock/${encodeURIComponent(report.ticker)}#faf`}
                  className="block rounded-xl border border-gray-100 bg-white p-4 shadow-sm hover:border-gray-300"
                >
                  <span className="flex flex-wrap items-baseline justify-between gap-x-3">
                    <span className="font-bold text-gray-900">
                      {report.ticker} <span className="font-normal text-gray-600">{report.company_name}</span>
                    </span>
                    <span className="text-sm text-gray-500">
                      {report.requested_at.toLocaleDateString('en-IE', { day: 'numeric', month: 'short', year: 'numeric' })}
                    </span>
                  </span>
                  <span className="mt-1 block text-sm font-semibold text-gray-800">{SIGNALS[report.signal]}</span>
                  <span className="mt-1 block text-sm text-gray-700">{report.headline}</span>
                  {report.dropped > 0 && (
                    <span className="mt-1 block text-xs text-gray-500">
                      {report.dropped} {report.dropped === 1 ? 'claim was' : 'claims were'} removed because the quote was not found. The summary may still lean on {report.dropped === 1 ? 'it' : 'them'}.
                    </span>
                  )}
                </Link>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  )
}
