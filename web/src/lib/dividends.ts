/** The dividend in plain words, for the stock page and the PDF report. The sums are done in MOSEE/scoring/dividends.py. */

import type { Dividends } from '../types/mosee.ts'

export type Tone = 'good' | 'watch' | 'bad' | 'plain'
export interface Point { label: string; value: string; detail: string; tone: Tone }

const pct = (value: number, digits = 1) => `${(value * 100).toFixed(digits)}%`
const whole = (value: number) => pct(value, 0)
const day = (iso: string) =>
  new Date(`${iso}T12:00:00Z`).toLocaleDateString('en-IE', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' })

/** An amount per share. Small ones need more decimals than money usually has. */
export function perShare(value: number, currency: string | null): string {
  const digits = value >= 1000 ? 0 : value >= 1 || value === 0 ? 2 : value >= 0.1 ? 3 : 4
  return `${currency ? `${currency} ` : ''}${value.toLocaleString('en-IE', { minimumFractionDigits: Math.min(digits, 2), maximumFractionDigits: digits })}`
}

const COVER_WORDS = { profit: 'profit', 'free cash': 'cash left after investment', 'operating cash': 'cash from the business' } as const

const COVER: Record<Dividends['cover']['status'], [string, Tone, string]> = {
  covered: ['Yes', 'good', ''],
  tight: ['Only just', 'watch', ''],
  'profit only': ['From profit, not from cash', 'watch', 'Heavy investment, a one-time bill or a lending arm can cause that. So can profit that never turns into cash.'],
  'cash only': ['From cash, not from profit', 'watch', 'A write-down can cause that, because it costs no cash. So can a weak business.'],
  'not covered': ['Not lately', 'bad', 'It paid out more than it made.'],
  unknown: ['Not known', 'plain', ''],
}

export function cover({ cover }: Dividends): Point | null {
  if (!cover.years.length || !cover.paid) return null
  const parts = cover.parts.map(part =>
    part.earned === null ? `${COVER_WORDS[part.name]} not known`
      : part.share === null ? `${COVER_WORDS[part.name]} was zero or less`
        : `${whole(part.share)} of ${COVER_WORDS[part.name]}`)
  const detail = `${cover.years[0]} to ${cover.years[cover.years.length - 1]}, dividends paid out: ${parts.join(', ')}.`
  const [value, tone, why] = COVER[cover.status]
  return { label: 'Can it afford it?', value, tone, detail: why ? `${detail} ${why}` : detail }
}

function growth(d: Dividends): Point | null {
  const [years, rate] = d.growth_5 != null ? [5, d.growth_5] as const : [10, d.growth_10] as const
  // The yearly total, not one payment: an extra payment one year makes the next look like less.
  const cut = d.last_cut
    ? d.last_cut.by >= 0.995 ? `Paid nothing for a year up to ${d.last_cut.year}.`
      : `It paid ${whole(d.last_cut.by)} less in ${d.last_cut.year} than in ${d.last_cut.from_year}.` : ''
  const rises = d.rises_in_a_row ?? 0
  const parts = [
    d.growth_5 != null && d.growth_10 != null ? `${pct(d.growth_10)} a year over 10 years.` : '',
    rises >= 2 ? `Raised ${rises} years in a row.` : '',
    cut || (d.years_paid && d.years_paid >= 5 ? `The yearly total has not fallen by 10% in the ${d.years_paid} years MOSEE can see.` : ''),
  ].filter(Boolean).join(' ')
  if (rate == null) return parts ? { label: 'Is it growing?', value: 'Not known', detail: `Too few years. ${parts}`, tone: 'plain' } : null
  return {
    label: 'Is it growing?', detail: parts,
    value: Math.abs(rate) < 0.0005 ? `Flat over ${years} years` : `${rate > 0 ? '+' : ''}${pct(rate)} a year over ${years} years`,
    tone: rate >= 0.01 ? 'good' : rate <= -0.01 ? 'bad' : 'plain',
  }
}

function usual(d: Dividends): Point | null {
  if (d.yield_now == null || d.usual_yield == null) return null
  const times = d.yield_now / d.usual_yield
  return {
    label: 'Against its own past', value: `Usually ${pct(d.usual_yield)}`, tone: 'plain',
    detail: times >= 1.2 ? `Over the last ${d.usual_years} years. The price is low against the dividend. That can be a bargain, or a sign that people expect a cut.`
      : times <= 0.8 ? `Over the last ${d.usual_years} years. The price is high against the dividend.`
        : `Over the last ${d.usual_years} years. Today is about the same.`,
  }
}

/** The answers worth showing, most important first. Empty unless the company pays. */
export function dividendPoints(d: Dividends, price: number | null, buyPrice: number | null): Point[] {
  if (d.status !== 'pays' || d.a_year == null || d.yield_now == null) return []
  const held = d.bought_before
  const points: (Point | null)[] = [
    {
      label: 'What it pays', value: `${pct(d.yield_now)} a year`, tone: 'plain',
      detail: `${perShare(d.a_year, d.currency)} a share in the 12 months to ${d.a_year_to ? day(d.a_year_to) : 'its latest payment'}` +
        (price && buyPrice && buyPrice < price ? `. At MOSEE's buy price it would be ${pct(d.yield_now * price / buyPrice)}.` : '.'),
    },
    cover(d), growth(d), usual(d),
    held ? {
      label: `Bought ${held.years} years ago`, value: `${pct(held.yield_on_cost)} a year on your cost`, tone: 'plain',
      detail: `At ${perShare(held.price, d.currency)} a share. Dividends since then have paid back ${whole(held.paid_back)} of it, before tax.`,
    } : null,
  ]
  return points.filter(point => point !== null)
}

/** One sentence for a company that gives no yield, or null if it pays. */
export function noYield(d: Dividends): string | null {
  switch (d.status) {
    case 'pays': return null
    case 'never': return 'No dividend in the last 15 years, or since it was listed.'
    case 'stopped': return `No dividend since ${d.last_payment ? day(d.last_payment.date) : 'its last one'}. It is overdue or has stopped.`
    case 'no record': return 'The accounts show dividends paid, but Yahoo lists none per share. They may have gone to preference or minority shareholders. No yield is given.'
    case 'disagree': return 'The payments per share and the accounts do not agree, so no yield is given. Check the company\'s own website.'
    case 'too high': return 'The payments come to more than 30% of the price a year. Either the data is wrong or nobody expects that dividend to last, so no yield is given.'
    default: return d.last_payment ? 'MOSEE has less than a year of its payments, so no yield is given yet.' : 'MOSEE could not read the payments per share, so no yield is given.'
  }
}

/** Payments left out of the yield, or null. */
export function leftOut(d: Dividends): string | null {
  const recent = (d.one_offs ?? []).slice(-3).reverse()
  const wrong = d.ignored ?? []
  return [
    d.checked === false ? 'The accounts show no dividends to check these payments against, so they are not counted in the expected return.' : '',
    recent.length ? `One-off payments, not counted in the yield or the growth: ${recent.map(p => `${perShare(p.value, d.currency)} (${day(p.date)})`).join(', ')}.` : '',
    wrong.length ? `Ignored as a mistake at Yahoo, because it is more than half the share price: ${wrong.map(p => `${perShare(p.value, d.currency)} (${day(p.date)})`).join(', ')}.` : '',
  ].filter(Boolean).join(' ') || null
}

/** A saved share of the company's market value. Ratings saved without that value hold a 0 that means "not known". */
export const shareOfMarket = (saved: unknown, marketCap: number | null): number | null =>
  typeof saved === 'number' && marketCap !== null && marketCap > 0 ? saved : null

/** The yield from the checked payments; the accounts' figure only on ratings from before that check. */
export function dividendYieldNow(dividends: Dividends | null, fromAccounts: number | null): number | null {
  if (!dividends) return fromAccounts
  return dividends.yield_now ?? (dividends.status === 'never' || dividends.status === 'stopped' ? 0 : null)
}
