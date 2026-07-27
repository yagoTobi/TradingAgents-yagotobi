export type Rating = 'Buy' | 'Overweight' | 'Hold' | 'Underweight' | 'Sell'

export const RATING_STYLES: Record<string, string> = {
  Buy:         'bg-positive/10 text-positive border border-positive/30',
  Overweight:  'bg-positive/10 text-positive border border-positive/30',
  Hold:        'bg-warning/10 text-warning border border-warning/30',
  Underweight: 'bg-warning/10 text-warning border border-warning/30',
  Sell:        'bg-negative/10 text-negative border border-negative/30',
}

export const RATING_FALLBACK_STYLE =
  'bg-surface text-muted border border-border-neutral'

export function ratingStyle(rating?: string | null): string {
  if (!rating) return RATING_FALLBACK_STYLE
  return RATING_STYLES[rating] ?? RATING_FALLBACK_STYLE
}
