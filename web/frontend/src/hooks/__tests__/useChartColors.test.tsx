import type { ReactNode } from 'react'
import { cleanup, render } from '@testing-library/react'
import { Theme as AstryxTheme, resolveThemeToken } from '@astryxdesign/core/theme'
import type { ResolvedThemeMode } from '@astryxdesign/core/theme'
import { neutralTheme } from '@astryxdesign/theme-neutral/built'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  CHART_COLOR_KEYS,
  CHART_COLOR_TOKEN_NAMES,
  type ChartColors,
  useChartColors,
} from '../useChartColors'

vi.mock('@astryxdesign/core/theme', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@astryxdesign/core/theme')>()

  return {
    ...actual,
    resolveThemeToken: vi.fn(actual.resolveThemeToken),
  }
})

const CONCRETE_COLOR_PATTERN = /^(#|rgb|oklch|hsl)/i
const resolveThemeTokenMock = vi.mocked(resolveThemeToken)

function mockMatchMedia(prefersDark: boolean): void {
  Object.defineProperty(window, 'matchMedia', {
    writable: true,
    value: (query: string) => ({
      matches: query === '(prefers-color-scheme: dark)' ? prefersDark : false,
      media: query,
      onchange: null,
      addListener: () => {},
      removeListener: () => {},
      addEventListener: () => {},
      removeEventListener: () => {},
      dispatchEvent: () => false,
    }),
  })
}

function ChartColorsProbe({ onRender }: { readonly onRender: (colors: ChartColors) => void }) {
  const colors = useChartColors()
  onRender(colors)
  return null
}

function ChartColorsProvider({ children, mode }: { readonly children: ReactNode; readonly mode: ResolvedThemeMode }) {
  return (
    <AstryxTheme theme={neutralTheme} mode={mode}>
      {children}
    </AstryxTheme>
  )
}

function renderChartColors(mode: ResolvedThemeMode): ChartColors {
  let renderedColors: ChartColors | null = null

  render(
    <ChartColorsProvider mode={mode}>
      <ChartColorsProbe onRender={(colors) => { renderedColors = colors }} />
    </ChartColorsProvider>,
  )

  if (renderedColors === null) {
    throw new Error('useChartColors did not render')
  }

  return renderedColors
}

function expectConcreteChartColors(colors: ChartColors): void {
  for (const key of CHART_COLOR_KEYS) {
    const value = colors[key]

    expect(value, key).toMatch(CONCRETE_COLOR_PATTERN)
    expect(value, key).not.toMatch(/^var\(/)
  }
}

beforeEach(async () => {
  mockMatchMedia(false)
  const actual = await vi.importActual<typeof import('@astryxdesign/core/theme')>('@astryxdesign/core/theme')
  resolveThemeTokenMock.mockImplementation(actual.resolveThemeToken)
})

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

describe('useChartColors', () => {
  it('returns concrete color strings for every chart color key', () => {
    const colors = renderChartColors('light')

    const namedKeys = Object.keys(colors).filter((k) => k !== 'categoricalPalette')
    expect(namedKeys.sort()).toEqual([...CHART_COLOR_KEYS].sort())
    expect(Object.keys(CHART_COLOR_TOKEN_NAMES).sort()).toEqual([...CHART_COLOR_KEYS].sort())
    expectConcreteChartColors(colors)

    expect(Array.isArray(colors.categoricalPalette)).toBe(true)
    expect(colors.categoricalPalette.length).toBeGreaterThan(0)
    for (const paletteColor of colors.categoricalPalette) {
      expect(paletteColor).toMatch(CONCRETE_COLOR_PATTERN)
      expect(paletteColor).not.toMatch(/^var\(/)
    }
  })

  it('returns at least one different chart color when mode switches', () => {
    const lightColors = renderChartColors('light')
    cleanup()
    const darkColors = renderChartColors('dark')

    expect(CHART_COLOR_KEYS.some((key) => lightColors[key] !== darkColors[key])).toBe(true)
  })

  it('rejects unresolved CSS variable resolver results', () => {
    resolveThemeTokenMock.mockReturnValue('var(--color-success)')
    const colors = renderChartColors('light')

    expect(() => expectConcreteChartColors(colors)).toThrow(/positive|var/)
  })
})
