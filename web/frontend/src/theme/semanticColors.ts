import type { Rating } from '../lib/ratings'
import type { AgentStatusValue } from '../types'

// Categorical chart palette — 10 astryx data tokens used for pie/donut slice fills.
// Use via useChartColors().categoricalPalette — do NOT copy these names as bare strings
// into styling code; always resolve through the hook so mode switching works.
export const CATEGORICAL_CHART_PALETTE_TOKEN_NAMES = [
  '--color-data-categorical-blue',
  '--color-data-categorical-orange',
  '--color-data-categorical-purple',
  '--color-data-categorical-green',
  '--color-data-categorical-pink',
  '--color-data-categorical-cyan',
  '--color-data-categorical-red',
  '--color-data-categorical-teal',
  '--color-data-categorical-brown',
  '--color-data-categorical-indigo',
] as const satisfies readonly string[]

export const SEMANTIC_COLOR_TOKEN_NAMES = {
  positive: '--color-success',
  negative: '--color-error',
  warning: '--color-warning',
  info: '--color-data-categorical-blue',
} as const

export const SEMANTIC_COLOR_CSS_VARIABLES = {
  positive: 'var(--color-success)',
  negative: 'var(--color-error)',
  warning: 'var(--color-warning)',
  info: 'var(--color-data-categorical-blue)',
} as const

export const VERIFIED_ASTRYX_COLOR_TOKEN_NAMES = [
  SEMANTIC_COLOR_TOKEN_NAMES.positive,
  SEMANTIC_COLOR_TOKEN_NAMES.negative,
  SEMANTIC_COLOR_TOKEN_NAMES.warning,
  SEMANTIC_COLOR_TOKEN_NAMES.info,
] as const

export type SemanticColorName = keyof typeof SEMANTIC_COLOR_TOKEN_NAMES
export type SemanticColorTokenName = typeof SEMANTIC_COLOR_TOKEN_NAMES[SemanticColorName]
export type SemanticColorCssVariable = typeof SEMANTIC_COLOR_CSS_VARIABLES[SemanticColorName]

export const RATING_COLOR_TOKEN_NAMES = {
  Buy: SEMANTIC_COLOR_TOKEN_NAMES.positive,
  Overweight: SEMANTIC_COLOR_TOKEN_NAMES.positive,
  Hold: SEMANTIC_COLOR_TOKEN_NAMES.warning,
  Underweight: SEMANTIC_COLOR_TOKEN_NAMES.warning,
  Sell: SEMANTIC_COLOR_TOKEN_NAMES.negative,
} as const satisfies Record<Rating, SemanticColorTokenName>

export const RATING_COLOR_CSS_VARIABLES = {
  Buy: SEMANTIC_COLOR_CSS_VARIABLES.positive,
  Overweight: SEMANTIC_COLOR_CSS_VARIABLES.positive,
  Hold: SEMANTIC_COLOR_CSS_VARIABLES.warning,
  Underweight: SEMANTIC_COLOR_CSS_VARIABLES.warning,
  Sell: SEMANTIC_COLOR_CSS_VARIABLES.negative,
} as const satisfies Record<Rating, SemanticColorCssVariable>

export const RATING_FALLBACK_COLOR_TOKEN_NAME = SEMANTIC_COLOR_TOKEN_NAMES.info
export const RATING_FALLBACK_COLOR_CSS_VARIABLE = SEMANTIC_COLOR_CSS_VARIABLES.info

export const AGENT_STATUS_COLOR_TOKEN_NAMES = {
  pending: SEMANTIC_COLOR_TOKEN_NAMES.info,
  in_progress: SEMANTIC_COLOR_TOKEN_NAMES.info,
  completed: SEMANTIC_COLOR_TOKEN_NAMES.positive,
  error: SEMANTIC_COLOR_TOKEN_NAMES.negative,
} as const satisfies Record<AgentStatusValue, SemanticColorTokenName>

export const AGENT_STATUS_COLOR_CSS_VARIABLES = {
  pending: SEMANTIC_COLOR_CSS_VARIABLES.info,
  in_progress: SEMANTIC_COLOR_CSS_VARIABLES.info,
  completed: SEMANTIC_COLOR_CSS_VARIABLES.positive,
  error: SEMANTIC_COLOR_CSS_VARIABLES.negative,
} as const satisfies Record<AgentStatusValue, SemanticColorCssVariable>
