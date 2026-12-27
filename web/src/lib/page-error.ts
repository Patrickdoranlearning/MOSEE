/**
 * What a list page does when its data cannot be loaded.
 *
 * With a database configured, throw: a failed rebuild then keeps the last good copy of
 * the page (and a failed build keeps the last good deployment) instead of publishing an
 * error page to everybody. Without one, as in CI, the page renders a notice.
 */
export function pageError(error: unknown): string {
  console.error('Page data could not be loaded:', error)
  if (process.env.POSTGRES_URL) throw error
  return 'Stock data is not available right now. Please try again in a few minutes.'
}
