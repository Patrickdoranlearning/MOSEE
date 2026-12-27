/**
 * The ticker in a web address or request, or null when it is not one.
 *
 * Characters are never removed: "M&M.NS" without its "&" is a different ticker, and an
 * answer about the wrong company is worse than none. Keep in step with TICKER_PATTERN in
 * MOSEE/constants.py.
 */
export function parseTicker(raw: string): string | null {
  let ticker = raw
  try {
    ticker = decodeURIComponent(raw)
  } catch {
    // A stray "%" is not part of any ticker, so the check below refuses it.
  }
  ticker = ticker.trim().toUpperCase()
  return /^[A-Z0-9][A-Z0-9.&-]{0,14}$/.test(ticker) ? ticker : null
}
