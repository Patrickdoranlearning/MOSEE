/**
 * What FAF hands in, and the check on it.
 *
 * FAF is MOSEE's scuttlebutt researcher. A language model can invent a quote, so none is
 * shown on trust: each one is looked for in the text of the page FAF opened.
 */

export const SOURCE_KINDS = {
  company: 'The company',
  competitor: 'Competitor',
  customers: 'Customers',
  staff: 'Staff',
  supplier: 'Supplier',
  trade_press: 'Trade press',
  regulator: 'Regulator or court',
  news: 'News',
} as const
export type SourceKind = keyof typeof SOURCE_KINDS

export const SIGNALS = {
  warning: 'Warning',
  mixed: 'Mixed',
  clean: 'No warning found',
  not_enough_found: 'Not enough found',
} as const
export type FafSignal = keyof typeof SIGNALS

export interface FafClaim {
  text: string
  source_kind: SourceKind
  source_name: string
  url: string
  /** When the source was published, as FAF read it. */
  date: string
  quote: string
  /** False when the page came back as a file whose text MOSEE cannot read. */
  quote_checked?: boolean
}

export interface FafReport {
  signal: FafSignal
  headline: string
  reasons_against: FafClaim[]
  reasons_for: FafClaim[]
  mosee_may_miss: FafClaim[]
  unknowns: string[]
  who_to_ring: { who: string; question: string }[]
  /** Claims MOSEE removed because the quote was not on the page. */
  dropped?: number
}

const CLAIM_LISTS = ['reasons_against', 'reasons_for', 'mosee_may_miss'] as const

/** A page FAF saw. `text` is null when it came back as a file and not as text. */
export interface SeenPage { url: string; text: string | null }

const isText = (value: unknown): value is string => typeof value === 'string' && value.trim() !== ''
const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value)

function isWebAddress(value: unknown): value is string {
  if (!isText(value)) return false
  try {
    return ['http:', 'https:'].includes(new URL(value).protocol)
  } catch {
    return false
  }
}

/** The report, or the list of what is wrong with it. */
export function readReport(input: unknown): { report: FafReport } | { problems: string[] } {
  if (!isRecord(input)) return { problems: ['The report must be an object.'] }
  const problems: string[] = []
  if (!isText(input.signal) || !Object.hasOwn(SIGNALS, input.signal)) problems.push(`signal must be one of ${Object.keys(SIGNALS).join(', ')}`)
  if (!isText(input.headline)) problems.push('headline is missing')

  const claims = (key: string): FafClaim[] => {
    const list = input[key]
    if (!Array.isArray(list)) {
      problems.push(`${key} must be a list`)
      return []
    }
    return list.flatMap((item, i) => {
      const wrong = !isRecord(item) ? ['object']
        : [
            ...['text', 'source_name', 'date', 'quote'].filter(field => !isText(item[field])),
            ...(isText(item.source_kind) && Object.hasOwn(SOURCE_KINDS, item.source_kind) ? [] : ['source_kind']),
            ...(isWebAddress(item.url) ? [] : ['url']),
          ]
      if (wrong.length > 0) {
        problems.push(`${key}[${i}]: missing or wrong ${wrong.join(', ')}`)
        return []
      }
      const { text, source_kind, source_name, url, date, quote } = item as unknown as FafClaim
      return [{ text, source_kind, source_name, url, date, quote }]
    })
  }
  const [reasons_against, reasons_for, mosee_may_miss] = CLAIM_LISTS.map(claims)

  if (!Array.isArray(input.unknowns) || !input.unknowns.every(isText)) problems.push('unknowns must be a list of sentences')
  const ring = input.who_to_ring
  if (!Array.isArray(ring) || ring.length === 0 || !ring.every(item => isRecord(item) && isText(item.who) && isText(item.question))) {
    problems.push('who_to_ring must list at least one { who, question }')
  }
  if (problems.length > 0) return { problems }
  return {
    report: {
      signal: input.signal as FafSignal,
      headline: input.headline as string,
      reasons_against, reasons_for, mosee_may_miss,
      unknowns: input.unknowns as string[],
      who_to_ring: (ring as FafReport['who_to_ring']).map(({ who, question }) => ({ who, question })),
    },
  }
}

/**
 * Letters and digits only, so that layout, dashes and curly quotes cannot hide a real quote.
 * Minus signs, decimal points and an opening bracket stay part of their number: -14 is not 14,
 * 14.5 is not 5, accounts write a loss of 14 as (14), and £14 is not $14.
 */
const plain = (text: string) => text.normalize('NFKC').toLowerCase()
  .replace(/\p{Sc}\s?/gu, sign => ` sign${sign.codePointAt(0)}x`)
  .replace(/(?<![\p{L}\p{N}])[-\u2010-\u2015\u2212]\s*(?=(?:sign\d+x)?[.\d])/gu, ' minus')
  .replace(/\(\s*(?=(?:sign\d+x)?[.\d])/gu, ' bracket')
  .replace(/<\s*(?=(?:sign\d+x)?[.\d])/g, ' under')
  .replace(/>\s*(?=(?:sign\d+x)?[.\d])/g, ' over')
  .replace(/(?<!\d)\.(?=\d)/g, 'point')
  .replace(/(?<=\d),(?=\d{3}(?!\d))/g, '')
  .replace(/(?<=\d)[.,](?=\d)/g, 'point')
  .replace(/[^\p{L}\p{N}]+/gu, ' ').trim()

function samePage(address: string): string {
  try {
    const url = new URL(address)
    for (const name of [...url.searchParams.keys()]) if (name.startsWith('utm_')) url.searchParams.delete(name)
    return url.host.replace(/^www\./, '') + url.pathname.replace(/\/$/, '') + url.search
  } catch {
    return address
  }
}

// Shorter than this, a "quote" would be found on almost any page.
const MIN_QUOTE_WORDS = 4

/** Why the quote cannot stand, or null when it can. */
function quoteProblem(claim: FafClaim, pages: SeenPage[]): { problem: string } | { checked: boolean; url: string } {
  const opened = pages.filter(page => isWebAddress(page.url) && samePage(page.url) === samePage(claim.url))
  if (opened.length === 0) return { problem: 'you did not open this address' }
  const parts = claim.quote.split(/\.{3}|…/).map(plain).filter(Boolean)
  if (parts.join(' ').split(' ').length < MIN_QUOTE_WORDS) return { problem: `the quote is shorter than ${MIN_QUOTE_WORDS} words` }
  const found = opened.find(page => {
    if (page.text === null) return false
    const text = ` ${plain(page.text)} `
    let from = 0
    return parts.every(part => {
      const at = text.indexOf(` ${part} `, from)
      from = at + part.length
      return at >= 0
    })
  })
  // The reader is sent to the address that was read, not to FAF's spelling of it.
  if (found) return { checked: true, url: found.url }
  const unreadable = opened.find(page => page.text === null)
  return unreadable ? { checked: false, url: unreadable.url } : { problem: 'these exact words are not on the page' }
}

/** Keeps the claims whose quote stands, and lists the others so FAF can put them right. */
export function checkQuotes(report: FafReport, pages: SeenPage[]): { report: FafReport; failures: string[] } {
  const failures: string[] = []
  const kept = Object.fromEntries(CLAIM_LISTS.map(key => [key, report[key].flatMap((claim, i) => {
    const result = quoteProblem(claim, pages)
    if ('problem' in result) {
      failures.push(`${key}[${i}] (${claim.url}): ${result.problem}`)
      return []
    }
    return [{ ...claim, url: result.url, quote_checked: result.checked }]
  })])) as Pick<FafReport, (typeof CLAIM_LISTS)[number]>

  const nothingLeft = CLAIM_LISTS.every(key => kept[key].length === 0)
  return {
    failures,
    report: {
      ...report, ...kept, dropped: failures.length,
      // Without one claim that stands, there is nothing for a signal or headline to rest on.
      ...(nothingLeft && {
        signal: 'not_enough_found' as const,
        headline: failures.length > 0
          ? 'FAF could not back up what it found, so there is nothing to show.'
          : 'FAF did not find enough evidence to say anything about this company.',
      }),
    },
  }
}
