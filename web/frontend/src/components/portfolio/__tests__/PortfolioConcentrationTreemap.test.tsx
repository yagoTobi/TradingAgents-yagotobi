/// <reference types="@testing-library/jest-dom" />
import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { ThemeProvider } from '../../../context/ThemeContext'
import type { ChartColors } from '../../../hooks/useChartColors'
import {
  buildConcentrationTiles,
  formatConcentrationTooltip,
  PortfolioConcentrationTreemap,
  readableLabelContrast,
  type ConcentrationTile,
} from '../PortfolioConcentrationTreemap'
import type { Position } from '../portfolioTypes'

vi.mock('../../common/EChart', () => ({
  EChart: ({
    option,
    onChartClick,
    testId,
    ariaDescribedBy,
  }: {
    option: { series?: Array<{ data?: ConcentrationTile[] }> }
    onChartClick?: (event: { data: ConcentrationTile }) => void
    testId: string
    ariaDescribedBy?: string
  }) => (
    <section data-testid={testId} aria-describedby={ariaDescribedBy}>
      {(option.series?.[0]?.data ?? []).map((tile) => (
        <button
          key={tile.instrumentKey}
          type="button"
          data-testid={`concentration-tile-${tile.symbol}`}
          data-value={tile.value}
          data-color={tile.itemStyle.color}
          data-label-color={tile.label.color}
          onClick={() => onChartClick?.({ data: tile })}
        >
          {tile.symbol} {tile.portfolioWeight.toFixed(2)}%
        </button>
      ))}
    </section>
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
  {
    symbol: 'FLOW',
    name: 'Flow Traders',
    instrument_key: 'NL0011279492',
    value: 6000,
    weight_pct: 60,
    asset_class: 'STK',
    currency: 'EUR',
    subcategory: { id: 1, label: 'Global Core Equity', color_hex: '#f3f4f6' },
  },
  {
    symbol: 'ACOMO',
    name: 'Amsterdam Commodities',
    instrument_key: 'NL0000313286',
    value: 3000,
    weight_pct: 30,
    asset_class: 'STK',
    currency: 'EUR',
    subcategory: { id: 1, label: 'Global Core Equity', color_hex: '#f3f4f6' },
  },
  {
    symbol: 'BRK B',
    name: 'Berkshire Hathaway',
    instrument_key: 'US0846707026',
    value: 1000,
    weight_pct: 10,
    asset_class: 'STK',
    currency: 'USD',
    subcategory: { id: 2, label: 'Quality Compounders', color_hex: '#1f2937' },
  },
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

function LocationProbe() {
  const location = useLocation()
  return <output data-testid="location-probe">{location.pathname}</output>
}

test('sizes by current value and colours categorically by mandate sleeve', () => {
  const tiles = buildConcentrationTiles(POSITIONS, COLORS)

  expect(tiles.map((tile) => tile.symbol)).toEqual(['FLOW', 'ACOMO', 'BRK B'])
  expect(tiles[0].value / tiles[1].value).toBe(2)
  expect(tiles[0].portfolioWeight).toBe(60)
  expect(tiles[0].itemStyle.color).toBe(tiles[1].itemStyle.color)
  expect(tiles[2].itemStyle.color).not.toBe(tiles[0].itemStyle.color)
  expect(tiles.map((tile) => tile.itemStyle.color)).not.toContain(COLORS.positive)
  expect(tiles.map((tile) => tile.itemStyle.color)).not.toContain(COLORS.negative)
})

test('chooses a readable light or dark label for both bright and dark tiles', () => {
  expect(readableLabelContrast(
    '#f3f4f6',
    COLORS.labelDark,
    COLORS.labelLight,
  ).color).toBe(COLORS.labelDark)
  expect(readableLabelContrast(
    '#1f2937',
    COLORS.labelDark,
    COLORS.labelLight,
  ).color).toBe(COLORS.labelLight)
})

test('formats a complete escaped tooltip', () => {
  const tile = buildConcentrationTiles([
    {
      ...POSITIONS[0],
      name: '<Flow & Traders>',
    },
  ], COLORS)[0]

  const tooltip = formatConcentrationTooltip(tile)

  expect(tooltip).toContain('<strong>FLOW</strong>')
  expect(tooltip).toContain('&lt;Flow &amp; Traders&gt;')
  expect(tooltip).toContain('€6,000')
  expect(tooltip).toContain('100.00%')
  expect(tooltip).toContain('Global Core Equity')
  expect(tooltip).toContain('STK')
  expect(tooltip).toContain('EUR')
})

test('exposes complete accessible details and navigates on tile click', () => {
  render(
    <ThemeProvider>
      <MemoryRouter>
        <PortfolioConcentrationTreemap positions={POSITIONS} />
        <LocationProbe />
      </MemoryRouter>
    </ThemeProvider>,
  )

  const chart = screen.getByTestId('portfolio-concentration-echart')
  expect(chart).toHaveAttribute('aria-describedby', 'portfolio-concentration-details')
  expect(screen.getByText(/FLOW, Flow Traders, 60.00%/)).toBeInTheDocument()

  fireEvent.click(screen.getByTestId('concentration-tile-FLOW'))
  expect(screen.getByTestId('location-probe')).toHaveTextContent(
    '/portfolio/instrument/NL0011279492',
  )
})
