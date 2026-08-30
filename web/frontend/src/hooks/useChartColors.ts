import { useContext, useMemo } from 'react'
import {
  ThemeContext as AstryxThemeContext,
  resolveThemeToken,
  useTheme as useAstryxTheme,
} from '@astryxdesign/core/theme'
import type { DefinedTheme, ResolveThemeTokenOptions } from '@astryxdesign/core/theme'
import {
  SEMANTIC_COLOR_TOKEN_NAMES,
  CATEGORICAL_CHART_PALETTE_TOKEN_NAMES,
} from '../theme/semanticColors'

export const CHART_COLOR_TOKEN_NAMES = {
  positive: SEMANTIC_COLOR_TOKEN_NAMES.positive,
  positiveMuted: '--color-success-muted',
  positiveText: '--color-on-success',
  negative: SEMANTIC_COLOR_TOKEN_NAMES.negative,
  negativeMuted: '--color-error-muted',
  negativeText: '--color-on-error',
  warning: SEMANTIC_COLOR_TOKEN_NAMES.warning,
  info: SEMANTIC_COLOR_TOKEN_NAMES.info,
  allocationStroke: '--color-background-surface',
  tooltipBackground: '--color-background-popover',
  tooltipBorder: '--color-border',
  tooltipText: '--color-text-primary',
  labelDark: '--color-text-primary',
  labelLight: '--color-text-primary',
  axisTick: '--color-text-secondary',
  referenceLine: SEMANTIC_COLOR_TOKEN_NAMES.warning,
  unassignedCategory: '--color-text-secondary',
} as const

export const CHART_COLOR_KEYS = [
  'positive',
  'positiveMuted',
  'positiveText',
  'negative',
  'negativeMuted',
  'negativeText',
  'warning',
  'info',
  'allocationStroke',
  'tooltipBackground',
  'tooltipBorder',
  'tooltipText',
  'labelDark',
  'labelLight',
  'axisTick',
  'referenceLine',
  'unassignedCategory',
] as const satisfies readonly (keyof typeof CHART_COLOR_TOKEN_NAMES)[]

export type ChartColorName = typeof CHART_COLOR_KEYS[number]
export type ChartColorTokenName = typeof CHART_COLOR_TOKEN_NAMES[ChartColorName]
export type ChartColors = Readonly<Record<ChartColorName, string> & { categoricalPalette: readonly string[] }>

function resolveChartColor(
  theme: DefinedTheme | null | undefined,
  name: ChartColorTokenName | string,
  options: ResolveThemeTokenOptions,
): string {
  return resolveThemeToken(theme, name, options)
}

function resolveChartColors(
  theme: DefinedTheme | null | undefined,
  options: ResolveThemeTokenOptions,
): Omit<ChartColors, 'categoricalPalette'> {
  return {
    positive: resolveChartColor(theme, CHART_COLOR_TOKEN_NAMES.positive, options),
    positiveMuted: resolveChartColor(theme, CHART_COLOR_TOKEN_NAMES.positiveMuted, options),
    positiveText: resolveChartColor(theme, CHART_COLOR_TOKEN_NAMES.positiveText, options),
    negative: resolveChartColor(theme, CHART_COLOR_TOKEN_NAMES.negative, options),
    negativeMuted: resolveChartColor(theme, CHART_COLOR_TOKEN_NAMES.negativeMuted, options),
    negativeText: resolveChartColor(theme, CHART_COLOR_TOKEN_NAMES.negativeText, options),
    warning: resolveChartColor(theme, CHART_COLOR_TOKEN_NAMES.warning, options),
    info: resolveChartColor(theme, CHART_COLOR_TOKEN_NAMES.info, options),
    allocationStroke: resolveChartColor(theme, CHART_COLOR_TOKEN_NAMES.allocationStroke, options),
    tooltipBackground: resolveChartColor(theme, CHART_COLOR_TOKEN_NAMES.tooltipBackground, options),
    tooltipBorder: resolveChartColor(theme, CHART_COLOR_TOKEN_NAMES.tooltipBorder, options),
    tooltipText: resolveChartColor(theme, CHART_COLOR_TOKEN_NAMES.tooltipText, options),
    labelDark: resolveChartColor(
      theme,
      CHART_COLOR_TOKEN_NAMES.labelDark,
      { mode: 'light' },
    ),
    labelLight: resolveChartColor(
      theme,
      CHART_COLOR_TOKEN_NAMES.labelLight,
      { mode: 'dark' },
    ),
    axisTick: resolveChartColor(theme, CHART_COLOR_TOKEN_NAMES.axisTick, options),
    referenceLine: resolveChartColor(theme, CHART_COLOR_TOKEN_NAMES.referenceLine, options),
    unassignedCategory: resolveChartColor(theme, CHART_COLOR_TOKEN_NAMES.unassignedCategory, options),
  }
}

export function useChartColors(): ChartColors {
  const astryxThemeContext = useContext(AstryxThemeContext)
  const { mode } = useAstryxTheme()

  return useMemo(
    () => ({
      ...resolveChartColors(astryxThemeContext?.theme, { mode }),
      categoricalPalette: CATEGORICAL_CHART_PALETTE_TOKEN_NAMES.map(
        (name) => resolveThemeToken(astryxThemeContext?.theme, name, { mode }),
      ),
    }),
    [astryxThemeContext?.theme, mode],
  )
}
