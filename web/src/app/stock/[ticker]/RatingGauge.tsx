import type { Verdict } from '@/types/mosee'

/** Worst to best. AVOID sits with SELL, and WATCHLIST (good, but too dear) with HOLD. */
const STEPS: Verdict[][] = [['SELL', 'AVOID'], ['REDUCE'], ['HOLD', 'WATCHLIST'], ['ACCUMULATE'], ['BUY'], ['STRONG BUY']]
const ARCS = [{ from: 0, to: 1 / 3, colour: '#be123c' }, { from: 1 / 3, to: 1 / 2, colour: '#1f2937' }, { from: 1 / 2, to: 1, colour: '#059669' }]

const point = (share: number, radius: number) => {
  const angle = Math.PI * (1 - share)
  return `${(40 + radius * Math.cos(angle)).toFixed(2)} ${(40 - radius * Math.sin(angle)).toFixed(2)}`
}

/** A dial from sell, through hold, to strong buy. Nothing for a stock without a real rating. */
export function RatingGauge({ verdict }: { verdict: Verdict }) {
  const step = STEPS.findIndex(verdicts => verdicts.includes(verdict))
  if (step < 0) return null
  return (
    <svg viewBox="0 0 80 46" className="w-20 shrink-0" role="img" aria-label={`${verdict}: step ${step + 1} of ${STEPS.length} from sell to strong buy`}>
      {ARCS.map(({ from, to, colour }) => (
        <path key={colour} fill="none" strokeWidth="5" stroke={colour}
          d={`M ${point(from + (from ? 0.02 : 0), 35)} A 35 35 0 0 1 ${point(to - (to < 1 ? 0.02 : 0), 35)}`} />
      ))}
      <path d={`M 40 40 L ${point((step + 0.5) / STEPS.length, 25)}`} stroke="#1f2937" strokeWidth="3.5" strokeLinecap="round" />
    </svg>
  )
}
