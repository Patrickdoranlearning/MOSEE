import type { Deterioration } from '@/types/mosee'

const LOOK = {
  weaker: { title: 'Weaker than its own past', box: 'bg-red-50 border-red-200', text: 'text-red-800' },
  'one sign': { title: 'One warning sign', box: 'bg-amber-50 border-amber-200', text: 'text-amber-800' },
  'no signs': { title: 'No warning signs', box: 'bg-white border-gray-100', text: 'text-gray-900' },
  'cannot tell': { title: 'Not enough to tell', box: 'bg-white border-gray-100', text: 'text-gray-900' },
} as const

const MARK = {
  worse: { label: 'Worse', color: 'text-red-700' },
  ok: { label: 'OK', color: 'text-green-700' },
  unknown: { label: 'Not known', color: 'text-gray-500' },
} as const

/** Ratings saved before this check have no result, and banks, insurers and property are not checked. */
export function OwnPastCard({ result }: { result: Deterioration | null | undefined }) {
  if (!result || result.status === 'not checked') return null
  const look = LOOK[result.status]
  return (
    <section className={`mb-6 rounded-xl border p-4 shadow-sm sm:p-6 ${look.box}`}>
      <h2 className="text-sm font-medium text-gray-600">Is the business weaker than it was?</h2>
      <p className={`text-xl font-bold ${look.text}`}>{look.title}</p>
      <ul className="mt-3 space-y-2">
        {result.signs.map(sign => (
          <li key={sign.name} className="text-sm">
            <span className="font-medium text-gray-900">{sign.name}: </span>
            <span className={`font-medium ${MARK[sign.status].color}`}>{MARK[sign.status].label}</span>
            <span className="block break-words text-gray-600">{sign.detail}</span>
          </li>
        ))}
      </ul>
      <p className="mt-3 text-xs text-gray-600">
        This compares the last two years of accounts with the years before.
        {result.earlier_years === 2 && ' For at least one of them there are only two earlier years, which may have been unusually good or bad.'}
        {' '}It does not change the rating, and it is not a reason to sell on its own. It shows what has happened, not what comes next:
        a test on past accounts did not show that it predicts a further fall.
      </p>
    </section>
  )
}
