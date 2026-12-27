/**
 * '€1,234.50' and '1234.5' are the same amount. Null when it is not clearly one:
 * '12,50' could mean 12.50 or a slip for 1,250, so it is asked for again.
 */
export function readAmount(written: string): number | null {
  const plain = written.trim().replace(/^[€$£]\s*/, '')
  return /^(\d+|\d{1,3}(,\d{3})+)(\.\d+)?$/.test(plain) ? Number(plain.replaceAll(',', '')) : null
}
