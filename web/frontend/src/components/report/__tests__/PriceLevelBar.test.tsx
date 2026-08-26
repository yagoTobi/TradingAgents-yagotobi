/// <reference types="@testing-library/jest-dom" />
import { screen, waitFor } from '@testing-library/react'
import { renderWithProviders } from '../../../test/renderWithProviders'
import { PriceLevelBar, clearPriceLevelBarCache } from '../PriceLevelBar'
import type { PriceLevels } from '../PriceLevelBar'

vi.mock('../../common/EChart', async () => import('../../../test/EChartMock'))

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

beforeEach(() => {
  clearPriceLevelBarCache()
})

afterEach(() => {
  vi.restoreAllMocks()
})

const ALL_LEVELS: PriceLevels = {
  thesis_break: 80,
  hard_stop: 90,
  entry: 100,
  current: 110,
  ma_200: 105,
  target: 150,
  prior_peak: 160,
}

function makeHistPoints(n = 2) {
  return Array.from({ length: n }, (_, i) => ({
    date: `2026-0${i + 2}-01`,
    close: 100 + i * 5,
  }))
}

function makeFetch(points: { date: string; close: number }[] = []) {
  const mockFn = vi.fn().mockImplementation(() =>
    Promise.resolve({
      ok: true,
      json: async () => ({ ticker: 'AAPL', points }),
    }),
  )
  vi.stubGlobal('fetch', mockFn)
  return mockFn
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe('PriceLevelBar', () => {
  // --- null / empty guard ---------------------------------------------------

  it('returns null when levels is null', () => {
    const { container } = renderWithProviders(<PriceLevelBar levels={null} />)
    expect(container.firstChild).toBeNull()
  })

  it('returns null when levels is undefined', () => {
    const { container } = renderWithProviders(<PriceLevelBar />)
    expect(container.firstChild).toBeNull()
  })

  it('returns null when all level fields are null (no marks)', () => {
    const empty: PriceLevels = {
      current: null,
      entry: null,
      target: null,
      hard_stop: null,
      thesis_break: null,
      ma_200: null,
      prior_peak: null,
    }
    const { container } = renderWithProviders(<PriceLevelBar levels={empty} />)
    expect(container.firstChild).toBeNull()
  })

  // --- legend always rendered -----------------------------------------------

  it('renders legend labels for all 7 non-null levels', () => {
    renderWithProviders(<PriceLevelBar levels={ALL_LEVELS} />)
    expect(screen.getByText('Thesis break')).toBeInTheDocument()
    expect(screen.getByText('Hard stop')).toBeInTheDocument()
    expect(screen.getByText('Entry')).toBeInTheDocument()
    expect(screen.getByText('Current')).toBeInTheDocument()
    expect(screen.getByText('200-day MA')).toBeInTheDocument()
    expect(screen.getByText('Target')).toBeInTheDocument()
    expect(screen.getByText('Prior peak')).toBeInTheDocument()
  })

  it('preserves formatted price values in legend', () => {
    renderWithProviders(<PriceLevelBar levels={{ entry: 100.5, hard_stop: 85 }} />)
    expect(screen.getByText('$100.5')).toBeInTheDocument()
    expect(screen.getByText('$85')).toBeInTheDocument()
  })

  it('uses target prop when levels.target is absent', () => {
    renderWithProviders(<PriceLevelBar levels={{ entry: 100 }} target={200} />)
    expect(screen.getByText('Target')).toBeInTheDocument()
    expect(screen.getByText('$200')).toBeInTheDocument()
  })

  it('levels.target takes precedence over target prop', () => {
    renderWithProviders(<PriceLevelBar levels={{ entry: 100, target: 180 }} target={200} />)
    // Only one Target row
    expect(screen.getAllByText('Target')).toHaveLength(1)
    expect(screen.getByText('$180')).toBeInTheDocument()
    expect(screen.queryByText('$200')).toBeNull()
  })

  // --- no ticker → no chart, no fetch ---------------------------------------

  it('renders only the legend when no ticker is provided', () => {
    renderWithProviders(<PriceLevelBar levels={ALL_LEVELS} />)
    expect(screen.queryByTestId('price-level-chart')).toBeNull()
    expect(screen.queryByTestId('price-level-chart-loading')).toBeNull()
    expect(screen.getByText('Entry')).toBeInTheDocument()
  })

  // --- loading state --------------------------------------------------------

  it('shows loading indicator while fetch is in flight', () => {
    vi.stubGlobal('fetch', vi.fn().mockReturnValue(new Promise(() => { /* never resolves */ })))
    renderWithProviders(
      <PriceLevelBar levels={ALL_LEVELS} ticker="AAPL" tradeDate="2026-08-05" />,
    )
    expect(screen.getByTestId('price-level-chart-loading')).toBeInTheDocument()
    expect(screen.queryByTestId('price-level-chart')).toBeNull()
    // legend still visible
    expect(screen.getByText('Entry')).toBeInTheDocument()
  })

  // --- chart with data ------------------------------------------------------

  it('renders an accessible EChart with price series and reference lines', async () => {
    makeFetch(makeHistPoints(6))
    renderWithProviders(
      <PriceLevelBar levels={ALL_LEVELS} ticker="AAPL" tradeDate="2026-08-05" />,
    )
    await waitFor(() =>
      expect(screen.getByTestId('price-level-chart')).toBeInTheDocument(),
    )
    expect(screen.getByTestId('price-level-echart')).toHaveAttribute(
      'aria-label',
      'AAPL price history with investment price levels',
    )
    expect(screen.getByTestId('price-level-echart')).toHaveAttribute(
      'data-chart-engine',
      'echarts',
    )
    expect(screen.getByTestId('echart-series')).toHaveAttribute('data-series-name', 'Close')
    // 7 reference lines, one per level
    expect(screen.getAllByTestId('echart-reference-line')).toHaveLength(7)
  })

  it('renders exactly one reference line per non-null level', async () => {
    makeFetch(makeHistPoints(2))
    const levels: PriceLevels = { entry: 100, hard_stop: 90, target: 150 }
    renderWithProviders(
      <PriceLevelBar levels={levels} ticker="AAPL" tradeDate="2026-08-05" />,
    )
    await waitFor(() =>
      expect(screen.getByTestId('price-level-chart')).toBeInTheDocument(),
    )
    expect(screen.getAllByTestId('echart-reference-line')).toHaveLength(3)
  })

  it('reference line labels match level labels', async () => {
    makeFetch(makeHistPoints(2))
    const levels: PriceLevels = { entry: 100, hard_stop: 90 }
    renderWithProviders(
      <PriceLevelBar levels={levels} ticker="AAPL" tradeDate="2026-08-05" />,
    )
    await waitFor(() =>
      expect(screen.getByTestId('price-level-chart')).toBeInTheDocument(),
    )
    const refLines = screen.getAllByTestId('echart-reference-line')
    const labels = refLines.map((el) => el.getAttribute('data-label'))
    expect(labels).toContain('Entry')
    expect(labels).toContain('Hard stop')
  })

  // --- fallback when empty or failed ----------------------------------------

  it('falls back to legend only when history returns empty array', async () => {
    makeFetch([])
    renderWithProviders(
      <PriceLevelBar levels={ALL_LEVELS} ticker="AAPL" tradeDate="2026-08-05" />,
    )
    await waitFor(() =>
      expect(screen.queryByTestId('price-level-chart-loading')).toBeNull(),
    )
    expect(screen.queryByTestId('price-level-chart')).toBeNull()
    expect(screen.getByText('Entry')).toBeInTheDocument()
  })

  it('falls back to legend only when fetch rejects', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockRejectedValue(new Error('network error')),
    )
    renderWithProviders(
      <PriceLevelBar levels={ALL_LEVELS} ticker="AAPL" tradeDate="2026-08-05" />,
    )
    await waitFor(() =>
      expect(screen.queryByTestId('price-level-chart-loading')).toBeNull(),
    )
    expect(screen.queryByTestId('price-level-chart')).toBeNull()
    expect(screen.getByText('Entry')).toBeInTheDocument()
  })

  // --- from date derivation -------------------------------------------------

  it('derives "from" as 6 months before tradeDate in the fetch URL', async () => {
    const mockFn = makeFetch(makeHistPoints(2))
    renderWithProviders(
      <PriceLevelBar levels={{ entry: 100 }} ticker="AAPL" tradeDate="2026-08-05" />,
    )
    await waitFor(() => expect(mockFn).toHaveBeenCalled())
    const url = String(mockFn.mock.calls[0][0])
    expect(url).toContain('ticker=AAPL')
    expect(url).toContain('from=2026-02-05')
  })

  it('includes isin in the fetch URL when provided', async () => {
    const mockFn = makeFetch(makeHistPoints(2))
    renderWithProviders(
      <PriceLevelBar
        levels={{ entry: 100 }}
        ticker="AAPL"
        tradeDate="2026-08-05"
        isin="US0378331005"
      />,
    )
    await waitFor(() => expect(mockFn).toHaveBeenCalled())
    const url = String(mockFn.mock.calls[0][0])
    expect(url).toContain('isin=US0378331005')
  })
})
