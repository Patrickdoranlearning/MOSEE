import type { RecurrenceFrequency } from '@/types/wealth-tree'

/** All dates are plain 'YYYY-MM-DD' and all sums are in UTC, so summer time cannot move a day. */
const STEP_DAYS = { weekly: 7, biweekly: 14 } as const

function dateNumber(day: string, frequency: RecurrenceFrequency, step: number, dayOfMonth: number | null): string {
  const [year, month, date] = day.split('-').map(Number)
  if (frequency !== 'monthly') {
    return new Date(Date.UTC(year, month - 1, date + step * STEP_DAYS[frequency])).toISOString().slice(0, 10)
  }
  // Counted from the first date each time: 31 Jan, 28 Feb, 31 Mar.
  const lastOfMonth = new Date(Date.UTC(year, month - 1 + step + 1, 0)).getUTCDate()
  return new Date(Date.UTC(year, month - 1 + step, Math.min(dayOfMonth ?? date, lastOfMonth))).toISOString().slice(0, 10)
}

/**
 * The repeats of an entry that fall after `after`, up to and including `today`.
 * `dayOfMonth`: where a monthly entry belongs, if its first date is in a month too short for it.
 */
export function datesDue(
  first: string, frequency: RecurrenceFrequency, after: string, today: string, dayOfMonth: number | null = null,
): string[] {
  const dates: string[] = []
  for (let step = 1; ; step++) {
    const next = dateNumber(first, frequency, step, dayOfMonth)
    if (next > today) return dates
    if (next > after) dates.push(next)
  }
}

/** The day a monthly entry falls on this month, if its newest entry is from an earlier month. */
export function laterThisMonth(first: string, newest: string, today: string, dayOfMonth: number): string | null {
  if (newest.slice(0, 7) >= today.slice(0, 7)) return null
  return datesDue(first, 'monthly', newest, `${today.slice(0, 7)}-31`, dayOfMonth).at(-1) ?? null
}

/** A regular amount as an average month: 52 weeks spread over 12 months. */
export function perMonth(amount: number, frequency: RecurrenceFrequency): number {
  if (frequency === 'weekly') return (amount * 52) / 12
  if (frequency === 'biweekly') return (amount * 26) / 12
  return amount
}
