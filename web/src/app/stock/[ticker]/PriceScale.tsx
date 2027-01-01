import type { BuyRange } from '@/lib/buy-range'
import { formatCurrency } from '@/types/mosee'

interface PriceScaleProps {
  price: number | null
  cautious: number | null
  middle: number | null
  optimistic: number | null
  range: BuyRange | null
}

const isPrice = (value: number | null): value is number => value !== null && Number.isFinite(value) && value > 0

/**
 * Where the price stands between the buy range and the three values, all on one scale that
 * starts at zero. Cheap is always on the left.
 */
export function PriceScale({ price, cautious, middle, optimistic, range }: PriceScaleProps) {
  if (!isPrice(price) || !isPrice(middle)) return null
  const end = Math.max(price, middle, optimistic ?? 0) * 1.06
  const at = (value: number) => `${(Math.max(0, value) / end) * 100}%`
  const zones = [
    ...(range ? [
      { from: 0, to: range.strong, style: 'bg-green-600' },
      { from: range.strong, to: range.top, style: 'bg-green-300' },
    ] : []),
    { from: range?.top ?? 0, to: Math.max(middle, range?.top ?? 0), style: 'bg-gray-200' },
    { from: Math.max(middle, range?.top ?? 0), to: end, style: 'bg-orange-200' },
  ]
  const values = [
    { name: 'Cautious', value: cautious }, { name: 'Middle', value: middle }, { name: 'Optimistic', value: optimistic },
  ].filter((entry): entry is { name: string; value: number } => isPrice(entry.value))
  // The label stays inside the card when the price is near either end.
  const near = price / end
  const shift = near < 0.15 ? '-translate-x-2' : near > 0.85 ? '-translate-x-[calc(100%-0.5rem)]' : '-translate-x-1/2'

  return (
    <div>
      <div className="relative pt-9 pb-3">
        <div className="relative h-2.5 overflow-hidden rounded-full">
          {zones.map(({ from, to, style }) => to > from && (
            <div key={style} className={`absolute inset-y-0 border-r-2 border-white last:border-0 ${style}`}
              style={{ left: at(from), width: `${((to - from) / end) * 100}%` }} />
          ))}
        </div>
        <div className="absolute top-7 h-7 w-0.5 bg-gray-900" style={{ left: at(price) }}>
          <span className={`absolute bottom-full whitespace-nowrap rounded bg-gray-900 px-2 py-0.5 text-xs font-medium text-white ${shift}`}>
            Price {formatCurrency(price)}
          </span>
        </div>
        {values.map(({ name, value }) => (
          <div key={name} className="absolute bottom-0 h-2 w-0.5 bg-gray-500" style={{ left: at(value) }} title={`${name} ${formatCurrency(value)}`} />
        ))}
      </div>
      <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-gray-600">
        {range && <li><Swatch style="bg-green-600" />Strong buy</li>}
        {range && <li><Swatch style="bg-green-300" />Buy</li>}
        <li><Swatch style="bg-gray-200" />Below middle value</li>
        <li><Swatch style="bg-orange-200" />Above middle value</li>
      </ul>
      <dl className="mt-3 grid grid-cols-3 gap-2 text-center">
        {values.map(({ name, value }) => (
          <div key={name} className="rounded-lg bg-gray-50 px-2 py-2">
            <dt className="text-xs text-gray-500">{name} value</dt>
            <dd className="font-semibold text-gray-900">{formatCurrency(value)}</dd>
          </div>
        ))}
      </dl>
    </div>
  )
}

function Swatch({ style }: { style: string }) {
  return <span aria-hidden className={`mr-1.5 inline-block h-2.5 w-2.5 rounded-sm ${style}`} />
}
