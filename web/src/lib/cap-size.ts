/** Company sizes, largest first. Stored under several spellings, shown under one. */
export const CAP_SIZES = ['Mega', 'XL', 'Large', 'Mid', 'Small', 'Micro', 'Nano']

const LABELS: Record<string, string> = {
  mega: 'Mega', extra_large: 'XL', large: 'Large', medium: 'Mid', mid: 'Mid', small: 'Small',
  extra_small: 'Micro', micro: 'Micro', nano: 'Nano',
}

export function capSizeLabel(cap: string | null): string | null {
  return cap ? LABELS[cap.toLowerCase()] ?? cap : null
}
