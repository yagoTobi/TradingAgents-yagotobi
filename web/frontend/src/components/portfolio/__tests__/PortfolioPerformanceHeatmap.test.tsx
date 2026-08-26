/// <reference types="@testing-library/jest-dom" />
import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { ThemeProvider } from '../../../context/ThemeContext'
import {
  formatHeatmapTooltip,
  PortfolioPerformanceHeatmap,
  type HeatmapTile,
} from '../PortfolioPerformanceHeatmap'
import type { Position, PriceReturns } from '../portfolioTypes'

interface MockSeries {
  data?: HeatmapTile[]
}

vi.mock('../../common/EChart', () => ({
  EChart: ({
    option,
    onChartClick,
    testId,
  }: {
    option: { series?: MockSeries[] }
    onChartClick?: (event: { data: HeatmapTile }) => void
    testId: string
  }) => (
    <div data-testid={testId} data-chart-engine="echarts">
      {(option.series?.[0]?.data ?? []).map((item) => (
        <button
          type="button"
          key={item.symbol}
          data-testid={`heatmap-data-${item.symbol}`}
          data-size={item.size}
          onClick={() => onChartClick?.({ data: item })}
        >
          {item.symbol} {item.pct == null ? '—' : item.pct}
        </button>
      ))}
    </div>
  ),
}))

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

const POSITIONS = [
  {
    symbol: 'MSFT',
    name: 'MICROSOFT CORP',
    instrument_key: 'US5949181045',
    value: 6000,
    weight_pct: 60,
    unrealized_pnl_base: 1000,
  },
  {
    symbol: 'VWCE',
    name: 'VANGUARD FTSE ALL-WORLD',
    instrument_key: 'IE00BK5BQT80',
    value: 2000,
    weight_pct: 20,
    unrealized_pnl_base: -200,
  },
  {
    symbol: 'NEW',
    name: 'NEW LISTING',
    instrument_key: 'SYM:NEW',
    value: 100,
    weight_pct: 1,
    unrealized_pnl_base: null,
  },
] as Position[]

function returns(windows: PriceReturns['windows']): PriceReturns {
  return {
    ticker: null,
    as_of: '2026-08-24',
    latest_close: 100,
    windows,
  }
}

const EMPTY_WINDOWS = {
  '5d': null,
  '2w': null,
  '1m': null,
  '3m': null,
  '6m': null,
  ytd: null,
  '1y': null,
  '3y': null,
  '5y': null,
}

function LocationProbe() {
  const location = useLocation()
  return <span data-testid="location-probe">{location.pathname}</span>
}

function renderHeatmap() {
  const returnsByKey = new Map<string, PriceReturns>([
    [
      'US5949181045',
      returns({
        ...EMPTY_WINDOWS,
        '1m': { pct: 4.2, start_date: '2026-07-24', start_close: 95.97 },
        '3m': { pct: -6.5, start_date: '2026-05-22', start_close: 106.95 },
        '6m': { pct: 8.4, start_date: '2026-02-24', start_close: 92.25 },
        '1y': { pct: 14.8, start_date: '2025-08-22', start_close: 87.11 },
      }),
    ],
    [
      'IE00BK5BQT80',
      returns({
        ...EMPTY_WINDOWS,
        '1m': { pct: -2.1, start_date: '2026-07-24', start_close: 102.15 },
        '3m': { pct: 3.5, start_date: '2026-05-22', start_close: 96.62 },
      }),
    ],
  ])

  return render(
    <ThemeProvider>
      <MemoryRouter>
        <PortfolioPerformanceHeatmap
          positions={POSITIONS}
          returnsByKey={returnsByKey}
        />
        <LocationProbe />
      </MemoryRouter>
    </ThemeProvider>,
  )
}

describe('PortfolioPerformanceHeatmap', () => {
  it('renders every holding through the native ECharts host', () => {
    renderHeatmap()

    expect(screen.getByTestId('portfolio-performance-echart')).toHaveAttribute(
      'data-chart-engine',
      'echarts',
    )
    expect(screen.getByTestId('heatmap-data-MSFT')).toHaveTextContent('4.2')
    expect(screen.getByTestId('heatmap-data-VWCE')).toHaveTextContent('-2.1')
    expect(screen.getByTestId('heatmap-data-NEW')).toHaveTextContent('—')
  })

  it('keeps 1M, 3M, 6M, 1Y and Holding modes', () => {
    renderHeatmap()

    for (const label of ['1M', '3M', '6M', '1Y', 'Holding']) {
      expect(screen.getByText(label)).toBeInTheDocument()
    }

    fireEvent.click(screen.getByText('Holding'))

    expect(screen.getByTestId('heatmap-data-MSFT')).toHaveTextContent('20')
    expect(screen.getByTestId('heatmap-data-VWCE')).toHaveTextContent('-9.0909')
    expect(screen.getByTestId('heatmap-data-NEW')).toHaveTextContent('—')
  })

  it('passes exact position values to the proportional treemap', () => {
    renderHeatmap()

    expect(screen.getByTestId('heatmap-data-MSFT')).toHaveAttribute('data-size', '6000')
    expect(screen.getByTestId('heatmap-data-VWCE')).toHaveAttribute('data-size', '2000')
    expect(screen.getByTestId('heatmap-data-NEW')).toHaveAttribute('data-size', '100')
    expect(
      Number(screen.getByTestId('heatmap-data-MSFT').getAttribute('data-size'))
      / Number(screen.getByTestId('heatmap-data-VWCE').getAttribute('data-size')),
    ).toBe(3)
  })

  it('navigates to the full instrument view when a tile is clicked', () => {
    renderHeatmap()

    fireEvent.click(screen.getByTestId('heatmap-data-MSFT'))

    expect(screen.getByTestId('location-probe')).toHaveTextContent(
      '/portfolio/instrument/US5949181045',
    )
  })

  it('formats the polished native tooltip with holding details', () => {
    const tile: HeatmapTile = {
      key: 'US5949181045',
      instrumentKey: 'US5949181045',
      name: 'MICROSOFT CORP',
      symbol: 'MSFT',
      value: 6000,
      size: 6000,
      currentValue: 6000,
      portfolioWeight: 60,
      pct: 20,
      unrealizedPnlBase: 1000,
    }

    const tooltip = formatHeatmapTooltip(tile, 'Holding')

    expect(tooltip).toContain('<strong>MSFT</strong>')
    expect(tooltip).toContain('MICROSOFT CORP')
    expect(tooltip).toContain('Holding return')
    expect(tooltip).toContain('+20.0%')
    expect(tooltip).toContain('Unrealized P&amp;L')
    expect(tooltip).toContain('+€1,000')
    expect(tooltip).toContain('€6,000')
    expect(tooltip).toContain('60.0%')
    expect(tooltip).not.toContain('Click for full holding view')
  })
})
