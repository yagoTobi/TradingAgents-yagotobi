/// <reference types="@testing-library/jest-dom" />
import React from 'react'
import { render, screen, waitFor } from '@testing-library/react'
import { ThemeProvider } from '../../../context/ThemeContext'
import { PriceLevelBar, clearPriceLevelBarCache } from '../PriceLevelBar'
import type { PriceLevels } from '../PriceLevelBar'

// ---------------------------------------------------------------------------
// Recharts mock — avoids ResizeObserver + canvas errors in jsdom
// ---------------------------------------------------------------------------
vi.mock('recharts', () => ({
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => <>{children}</>,
  LineChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="line-chart">{children}</div>
  ),
  Line: ({ dataKey }: { dataKey: string }) => (
    <div data-testid={`line-${dataKey}`} />
  ),
  XAxis: () => null,
  YAxis: () => null,
  Tooltip: () => null,
  ReferenceLine: ({ y, label }: { y: number; label?: { value?: string } }) => (
    <div
      data-testid="reference-line"
      data-y={String(y)}
      data-label={label?.value ?? ''}
    />
  ),
}))

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

beforeEach(() => {
  clearPriceLevelBarCache()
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

afterEach(() => {
  vi.restoreAllMocks()
})

function Wrapper({ children }: { children: React.ReactNode }) {
  return <ThemeProvider>{children}</ThemeProvider>
}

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
    const { container } = render(<PriceLevelBar levels={null} />, { wrapper: Wrapper })
    expect(container.firstChild).toBeNull()
  })

  it('returns null when levels is undefined', () => {
    const { container } = render(<PriceLevelBar />, { wrapper: Wrapper })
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
    const { container } = render(<PriceLevelBar levels={empty} />, { wrapper: Wrapper })
    expect(container.firstChild).toBeNull()
  })

  // --- legend always rendered -----------------------------------------------

  it('renders legend labels for all 7 non-null levels', () => {
    render(<PriceLevelBar levels={ALL_LEVELS} />, { wrapper: Wrapper })
    expect(screen.getByText('Thesis break')).toBeInTheDocument()
    expect(screen.getByText('Hard stop')).toBeInTheDocument()
    expect(screen.getByText('Entry')).toBeInTheDocument()
    expect(screen.getByText('Current')).toBeInTheDocument()
    expect(screen.getByText('200-day MA')).toBeInTheDocument()
    expect(screen.getByText('Target')).toBeInTheDocument()
    expect(screen.getByText('Prior peak')).toBeInTheDocument()
  })

  it('preserves formatted price values in legend', () => {
    render(
      <PriceLevelBar levels={{ entry: 100.5, hard_stop: 85 }} />,
      { wrapper: Wrapper },
    )
    expect(screen.getByText('$100.5')).toBeInTheDocument()
    expect(screen.getByText('$85')).toBeInTheDocument()
  })

  it('uses target prop when levels.target is absent', () => {
    render(
      <PriceLevelBar levels={{ entry: 100 }} target={200} />,
      { wrapper: Wrapper },
    )
    expect(screen.getByText('Target')).toBeInTheDocument()
    expect(screen.getByText('$200')).toBeInTheDocument()
  })

  it('levels.target takes precedence over target prop', () => {
    render(
      <PriceLevelBar levels={{ entry: 100, target: 180 }} target={200} />,
      { wrapper: Wrapper },
    )
    // Only one Target row
    expect(screen.getAllByText('Target')).toHaveLength(1)
    expect(screen.getByText('$180')).toBeInTheDocument()
    expect(screen.queryByText('$200')).toBeNull()
  })

  // --- no ticker → no chart, no fetch ---------------------------------------

  it('renders only the legend when no ticker is provided', () => {
    render(<PriceLevelBar levels={ALL_LEVELS} />, { wrapper: Wrapper })
    expect(screen.queryByTestId('price-level-chart')).toBeNull()
    expect(screen.queryByTestId('price-level-chart-loading')).toBeNull()
    expect(screen.getByText('Entry')).toBeInTheDocument()
  })

  // --- loading state --------------------------------------------------------

  it('shows loading indicator while fetch is in flight', () => {
    vi.stubGlobal('fetch', vi.fn().mockReturnValue(new Promise(() => { /* never resolves */ })))
    render(
      <PriceLevelBar levels={ALL_LEVELS} ticker="AAPL" tradeDate="2026-08-05" />,
      { wrapper: Wrapper },
    )
    expect(screen.getByTestId('price-level-chart-loading')).toBeInTheDocument()
    expect(screen.queryByTestId('price-level-chart')).toBeNull()
    // legend still visible
    expect(screen.getByText('Entry')).toBeInTheDocument()
  })

  // --- chart with data ------------------------------------------------------

  it('renders LineChart with price Line and reference lines for all non-null levels', async () => {
    makeFetch(makeHistPoints(6))
    render(
      <PriceLevelBar levels={ALL_LEVELS} ticker="AAPL" tradeDate="2026-08-05" />,
      { wrapper: Wrapper },
    )
    await waitFor(() =>
      expect(screen.getByTestId('price-level-chart')).toBeInTheDocument(),
    )
    expect(screen.getByTestId('line-chart')).toBeInTheDocument()
    expect(screen.getByTestId('line-close')).toBeInTheDocument()
    // 7 reference lines, one per level
    expect(screen.getAllByTestId('reference-line')).toHaveLength(7)
  })

  it('renders exactly one reference line per non-null level', async () => {
    makeFetch(makeHistPoints(2))
    const levels: PriceLevels = { entry: 100, hard_stop: 90, target: 150 }
    render(
      <PriceLevelBar levels={levels} ticker="AAPL" tradeDate="2026-08-05" />,
      { wrapper: Wrapper },
    )
    await waitFor(() =>
      expect(screen.getByTestId('price-level-chart')).toBeInTheDocument(),
    )
    expect(screen.getAllByTestId('reference-line')).toHaveLength(3)
  })

  it('reference line labels match level labels', async () => {
    makeFetch(makeHistPoints(2))
    const levels: PriceLevels = { entry: 100, hard_stop: 90 }
    render(
      <PriceLevelBar levels={levels} ticker="AAPL" tradeDate="2026-08-05" />,
      { wrapper: Wrapper },
    )
    await waitFor(() =>
      expect(screen.getByTestId('price-level-chart')).toBeInTheDocument(),
    )
    const refLines = screen.getAllByTestId('reference-line')
    const labels = refLines.map((el) => el.getAttribute('data-label'))
    expect(labels).toContain('Entry')
    expect(labels).toContain('Hard stop')
  })

  // --- fallback when empty or failed ----------------------------------------

  it('falls back to legend only when history returns empty array', async () => {
    makeFetch([])
    render(
      <PriceLevelBar levels={ALL_LEVELS} ticker="AAPL" tradeDate="2026-08-05" />,
      { wrapper: Wrapper },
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
    render(
      <PriceLevelBar levels={ALL_LEVELS} ticker="AAPL" tradeDate="2026-08-05" />,
      { wrapper: Wrapper },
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
    render(
      <PriceLevelBar levels={{ entry: 100 }} ticker="AAPL" tradeDate="2026-08-05" />,
      { wrapper: Wrapper },
    )
    await waitFor(() => expect(mockFn).toHaveBeenCalled())
    const url = String(mockFn.mock.calls[0][0])
    expect(url).toContain('ticker=AAPL')
    expect(url).toContain('from=2026-02-05')
  })

  it('includes isin in the fetch URL when provided', async () => {
    const mockFn = makeFetch(makeHistPoints(2))
    render(
      <PriceLevelBar
        levels={{ entry: 100 }}
        ticker="AAPL"
        tradeDate="2026-08-05"
        isin="US0378331005"
      />,
      { wrapper: Wrapper },
    )
    await waitFor(() => expect(mockFn).toHaveBeenCalled())
    const url = String(mockFn.mock.calls[0][0])
    expect(url).toContain('isin=US0378331005')
  })
})
