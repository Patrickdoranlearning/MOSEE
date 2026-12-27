'use client'

import { useRouter } from 'next/navigation'
import { togglePick, useIsPicked } from '@/lib/use-my-picks'

const STAR = 'M11.049 2.927c.3-.921 1.603-.921 1.902 0l1.519 4.674a1 1 0 00.95.69h4.915c.969 0 1.371 1.24.588 1.81l-3.976 2.888a1 1 0 00-.363 1.118l1.518 4.674c.3.922-.755 1.688-1.538 1.118l-3.976-2.888a1 1 0 00-1.176 0l-3.976 2.888c-.783.57-1.838-.197-1.538-1.118l1.518-4.674a1 1 0 00-.363-1.118l-3.976-2.888c-.784-.57-.38-1.81.588-1.81h4.914a1 1 0 00.951-.69l1.519-4.674z'

/** The star that adds a stock to My picks. `labelled` spells it out, for a stock's own page. */
export function PickButton({ ticker, labelled = false, className = '' }: { ticker: string; labelled?: boolean; className?: string }) {
  const router = useRouter()
  const picked = useIsPicked(ticker)

  const onClick = async () => {
    if ((await togglePick(ticker)) === 'done') return
    const here = window.location.pathname + window.location.search
    router.push(`/login?callbackUrl=${encodeURIComponent(here)}`)
  }

  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={picked}
      aria-label={labelled ? undefined : `${ticker} in My picks`}
      title={picked ? 'Remove from My picks' : 'Add to My picks'}
      className={`inline-flex shrink-0 cursor-pointer items-center justify-center gap-2 transition-colors ${
        labelled
          ? 'rounded-lg border border-gray-300 px-4 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50'
          : 'h-11 w-11 rounded-full hover:bg-gray-100 md:h-8 md:w-8'
      } ${className}`}
    >
      <svg
        viewBox="0 0 24 24"
        aria-hidden="true"
        className={`h-5 w-5 ${picked ? 'fill-amber-400 stroke-amber-500' : 'fill-none stroke-gray-400'}`}
      >
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.8} d={STAR} />
      </svg>
      {labelled && (picked ? 'In My picks' : 'Add to My picks')}
    </button>
  )
}
