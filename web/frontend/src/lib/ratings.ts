export type Rating = 'Buy' | 'Overweight' | 'Hold' | 'Underweight' | 'Sell'

export const RATING_STYLES: Record<string, string> = {
  Buy:         'bg-emerald-100 text-emerald-700 border border-emerald-300',
  Overweight:  'bg-teal-100 text-teal-700 border border-teal-300',
  Hold:        'bg-amber-100 text-amber-700 border border-amber-300',
  Underweight: 'bg-orange-100 text-orange-700 border border-orange-300',
  Sell:        'bg-red-100 text-red-700 border border-red-300',
}

export const RATING_FALLBACK_STYLE =
  'bg-neutral-100 text-neutral-600 border border-neutral-300'

export function ratingStyle(rating?: string | null): string {
  if (!rating) return RATING_FALLBACK_STYLE
  return RATING_STYLES[rating] ?? RATING_FALLBACK_STYLE
}
