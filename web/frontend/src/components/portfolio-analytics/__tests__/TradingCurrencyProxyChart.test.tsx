/// <reference types="@testing-library/jest-dom" />
import { render, screen } from '@testing-library/react'
import { ThemeProvider } from '../../../context/ThemeContext'
import type { ChartColors } from '../../../hooks/useChartColors'
import {
  buildTradingCurrencyOption,
  buildTradingCurrencyRows,
  formatTradingCurrencyTooltip,
  TradingCurrencyProxyChart,
} from '../TradingCurrencyProxyChart'
import type { Position } from '../../portfolio/portfolioTypes'

vi.mock('../../common/EChart', () => ({
  EChart: ({
    testId,
    ariaLabel,
    option,
  }: {
    testId: string
    ariaLabel: string
    option: { series?: unknown[] }
  }) => (
    <span
      role="img"
      aria-label={ariaLabel}
      data-testid={testId}
      data-series-count={option.series?.length ?? 0}
    />
  ),
}))

const COLORS: ChartColors = {
  positive: '#16803c',
  positiveMuted: '#d1fae5',
  positiveText: '#ffffff',
  negative: '#c62828',
  negativeMuted: '#fee2e2',
  negativeText: '#ffffff',
  warning: '#a16207',
  info: '#2563eb',
  allocationStroke: '#ffffff',
  tooltipBackground: '#ffffff',
  tooltipBorder: '#d1d5db',
  tooltipText: '#111827',
  labelDark: '#111827',
  labelLight: '#ffffff',
  axisTick: '#4b5563',
  referenceLine: '#a16207',
  unassignedCategory: '#6b7280',
  categoricalPalette: ['#3366cc', '#cc9933', '#7c3aed'],
}

const POSITIONS = [
  { value: 6000, currency: 'EUR' },
  { value: 3000, currency: 'USD' },
  { value: 1000, currency: 'EUR' },
] as Position[]

beforeEach(() => {
  Object.defineProperty(window, 'matchMedia', {
    writable: true,
    value: (query: string) => ({
      matches: false,
      media: query,
      onchange: null,
      addListener: () => {},
      removeListener: () => {},
      addEventListener: () => {},
      removeEventListener: () => {},
      dispatchEvent: () => false,
    }),
  })
})

test('groups every current position into a deterministic 100% currency proxy', () => {
  const rows = buildTradingCurrencyRows(POSITIONS)

  expect(rows).toEqual([
    { currency: 'EUR', value: 7000, weight: 0.7 },
    { currency: 'USD', value: 3000, weight: 0.3 },
  ])
  expect(rows.reduce((sum, row) => sum + row.weight, 0)).toBe(1)
})

test('builds one categorical stacked-bar series per currency', () => {
  const rows = buildTradingCurrencyRows(POSITIONS)
  const option = buildTradingCurrencyOption({ rows, chartColors: COLORS }) as {
    series: Array<{
      stack: string
      data: Array<{ value: number }>
      itemStyle: { color: string }
      label: { formatter: string }
    }>
  }

  expect(option.series).toHaveLength(2)
  expect(option.series.every((series) => series.stack === 'trading-currency')).toBe(true)
  expect(option.series.map((series) => series.data[0].value)).toEqual([70, 30])
  expect(option.series.map((series) => series.itemStyle.color)).toEqual(
    COLORS.categoricalPalette.slice(0, 2),
  )
  expect(option.series.map((series) => series.label.formatter)).toEqual([
    'EUR 70.0%',
    'USD 30.0%',
  ])
})

test('formats complete tooltip details and renders the labelled chart plus legend', () => {
  const rows = buildTradingCurrencyRows(POSITIONS)
  expect(formatTradingCurrencyTooltip(rows[0])).toContain('€7,000')
  expect(formatTradingCurrencyTooltip(rows[0])).toContain('70.00%')

  render(
    <ThemeProvider>
      <TradingCurrencyProxyChart rows={rows} />
    </ThemeProvider>,
  )

  expect(screen.getByTestId('trading-currency-proxy-echart')).toHaveAttribute(
    'aria-label',
    'Trading-currency proxy 100% stacked bar',
  )
  expect(screen.getByTestId('trading-currency-proxy-echart')).toHaveAttribute(
    'data-series-count',
    '2',
  )
  expect(screen.getByText(/70.0% · €7,000/)).toBeInTheDocument()
  expect(screen.getByText(/30.0% · €3,000/)).toBeInTheDocument()
})
