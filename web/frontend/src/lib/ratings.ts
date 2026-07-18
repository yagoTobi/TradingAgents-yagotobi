export type Rating = 'Buy' | 'Overweight' | 'Hold' | 'Underweight' | 'Sell'

export const RATING_STYLES: Record<string, string> = {
  Buy:         'bg-emerald-100 text-emerald-700 border border-emerald-300 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-700',
  Overweight:  'bg-teal-100 text-teal-700 border border-teal-300 dark:bg-teal-950/60 dark:text-teal-300 dark:border-teal-700',
  Hold:        'bg-amber-100 text-amber-700 border border-amber-300 dark:bg-amber-950/60 dark:text-amber-300 dark:border-amber-700',
  Underweight: 'bg-orange-100 text-orange-700 border border-orange-300 dark:bg-orange-950/60 dark:text-orange-300 dark:border-orange-700',
  Sell:        'bg-red-100 text-red-700 border border-red-300 dark:bg-red-950/60 dark:text-red-300 dark:border-red-700',
}

export const RATING_FALLBACK_STYLE =
  'bg-neutral-100 text-neutral-600 border border-neutral-300 dark:bg-neutral-800 dark:text-neutral-300 dark:border-neutral-600'

export function ratingStyle(rating?: string | null): string {
  if (!rating) return RATING_FALLBACK_STYLE
  return RATING_STYLES[rating] ?? RATING_FALLBACK_STYLE
}
