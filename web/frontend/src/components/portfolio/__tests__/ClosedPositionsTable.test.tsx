/// <reference types="@testing-library/jest-dom" />
import React from 'react'
import { render, screen, waitFor } from '@testing-library/react'
import { ThemeProvider } from '../../../context/ThemeContext'
import { ClosedPositionsTable, type ClosedPositionsPayload } from '../ClosedPositionsTable'
import { clearSinceExitChartCache } from '../ClosedPositionSinceExitChart'

vi.mock('recharts', () => ({
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => <>{children}</>,
  LineChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="line-chart">{children}</div>
  ),
  Line: ({ dataKey }: { dataKey: string }) => <div data-testid={`line-${dataKey}`} />,
  XAxis: () => null,
  YAxis: () => null,
  Tooltip: () => null,
  ReferenceLine: ({ y, label }: { y: number; label?: { value?: string } }) => (
    <div data-testid="reference-line" data-y={String(y)} data-label={label?.value ?? ''} />
  ),
}))

beforeEach(() => {
  clearSinceExitChartCache()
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

function makeFetch(points: { date: string; close: number }[] = []) {
  const mockFn = vi.fn().mockImplementation(() =>
    Promise.resolve({
      ok: true,
      json: async () => ({ points }),
    }),
  )
  vi.stubGlobal('fetch', mockFn)
  return mockFn
}

const AAPL_ROW = {
  symbol: 'AAPL',
  asset_class: 'STK',
  episode_index: 1,
  entry_date: '2024-01-02',
  entry_avg_price_native: 150.0,
  exit_date: '2024-06-01',
  exit_avg_price_native: 180.0,
  realized_pnl_base: 300.0,
  holding_period_days: 150,
  since_exit: null,
  subcategory: { id: 1, label: 'US Equities', color_hex: '#4f8ef7' },
}

const MSFT_ROW = {
  symbol: 'MSFT',
  asset_class: 'STK',
  episode_index: 1,
  entry_date: '2023-03-01',
  entry_avg_price_native: 250.0,
  exit_date: '2023-09-01',
  exit_avg_price_native: 320.0,
  realized_pnl_base: 700.0,
  holding_period_days: 184,
  since_exit: { pct_change: 15.3, as_of: '2024-12-01' },
  subcategory: { id: 2, label: 'Tech', color_hex: '#f7954f' },
}

const SAMPLE: ClosedPositionsPayload = {
  matching_rule: 'FIFO',
  view: 'management',
  unmatched_count: 0,
  closed_positions: [AAPL_ROW, MSFT_ROW],
}

describe('ClosedPositionsTable', () => {
  it('renders all six required fields for each row', () => {
    makeFetch()
    render(<ClosedPositionsTable payload={SAMPLE} />, { wrapper: Wrapper })

    expect(screen.getByText('AAPL')).toBeInTheDocument()
    expect(screen.getByText('2024-01-02')).toBeInTheDocument()
    expect(screen.getByText('150.00')).toBeInTheDocument()
    expect(screen.getByText('2024-06-01')).toBeInTheDocument()
    expect(screen.getByText('180.00')).toBeInTheDocument()
    expect(screen.getByText('5mo')).toBeInTheDocument()
  })

  it('groups rows by subcategory bucket with section header per bucket', () => {
    makeFetch()
    render(<ClosedPositionsTable payload={SAMPLE} />, { wrapper: Wrapper })

    expect(screen.getByTestId('section-header-1')).toBeInTheDocument()
    expect(screen.getByTestId('section-header-2')).toBeInTheDocument()
    expect(screen.getByText('US Equities')).toBeInTheDocument()
    expect(screen.getByText('Tech')).toBeInTheDocument()
  })

  it('shows FIFO and management-view label sourced from payload fields', () => {
    makeFetch()
    render(<ClosedPositionsTable payload={SAMPLE} />, { wrapper: Wrapper })
    const disclaimer = screen.getByText(/FIFO.*management view.*not tax reporting/i)
    expect(disclaimer).toBeInTheDocument()
  })

  it('shows empty state — not a broken table — when closed_positions is empty', () => {
    render(<ClosedPositionsTable payload={{ ...SAMPLE, closed_positions: [] }} />, { wrapper: Wrapper })
    expect(screen.getByText(/no closed positions/i)).toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })

  it('shows unmatched-trade warning when unmatched_count is non-zero', () => {
    makeFetch()
    render(<ClosedPositionsTable payload={{ ...SAMPLE, unmatched_count: 30 }} />, { wrapper: Wrapper })
    expect(screen.getByRole('alert')).toBeInTheDocument()
    expect(screen.getByText(/30 unmatched/i)).toBeInTheDocument()
  })

  it('does not show unmatched warning when count is zero', () => {
    makeFetch()
    render(<ClosedPositionsTable payload={SAMPLE} />, { wrapper: Wrapper })
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('shows — for since-exit when pct_change is null (not rendered as 0%)', () => {
    makeFetch()
    render(<ClosedPositionsTable payload={SAMPLE} />, { wrapper: Wrapper })
    const dashes = screen.getAllByText('—')
    expect(dashes.length).toBeGreaterThan(0)
    expect(screen.queryByText('0%')).not.toBeInTheDocument()
  })

  it('renders counterfactual framing for since-exit (not money)', () => {
    makeFetch()
    render(<ClosedPositionsTable payload={SAMPLE} />, { wrapper: Wrapper })
    expect(screen.getByText(/missed gain|avoided loss/i)).toBeInTheDocument()
    expect(screen.queryByText(/€15|€0\.15/)).not.toBeInTheDocument()
  })

  it('shows cloud-unavailable message when available is false', () => {
    render(
      <ClosedPositionsTable payload={{ ...SAMPLE, available: false, closed_positions: [] }} />,
      { wrapper: Wrapper },
    )
    expect(screen.getByText(/not available in cloud mode/i)).toBeInTheDocument()
  })

  it('does not render a symbol absent from closed_positions', () => {
    makeFetch()
    render(<ClosedPositionsTable payload={SAMPLE} />, { wrapper: Wrapper })
    expect(screen.queryByText('TSLA')).not.toBeInTheDocument()
  })

  it('renders loading state when payload is null', () => {
    render(<ClosedPositionsTable payload={null} />, { wrapper: Wrapper })
    expect(screen.getByRole('status')).toBeInTheDocument()
    expect(screen.getByText(/loading closed positions/i)).toBeInTheDocument()
  })

  it('renders instrument name as primary and symbol as secondary when name is present', () => {
    makeFetch()
    const rowWithName = { ...AAPL_ROW, name: 'Apple Inc.' }
    render(
      <ClosedPositionsTable payload={{ ...SAMPLE, closed_positions: [rowWithName] }} />,
      { wrapper: Wrapper },
    )
    const primary = screen.getByText('Apple Inc.')
    expect(primary).toBeInTheDocument()
    expect(primary).toHaveClass('font-medium', 'text-fg')
    expect(screen.getByText('AAPL')).toBeInTheDocument()
  })

  it('falls back to symbol-only when name is absent', () => {
    makeFetch()
    render(<ClosedPositionsTable payload={SAMPLE} />, { wrapper: Wrapper })
    const symbols = screen.getAllByText('AAPL')
    expect(symbols.length).toBeGreaterThanOrEqual(1)
    expect(symbols[0]).toHaveClass('font-medium', 'text-fg')
  })

  it('thead th elements have sticky and top-0 classes', () => {
    makeFetch()
    render(<ClosedPositionsTable payload={SAMPLE} />, { wrapper: Wrapper })
    const ths = document.querySelectorAll('thead th')
    expect(ths.length).toBeGreaterThan(0)
    ths.forEach((th) => {
      expect(th.className).toContain('sticky')
      expect(th.className).toContain('top-0')
    })
  })

  it('since-exit chart renders with history data', async () => {
    makeFetch([
      { date: '2024-06-01', close: 180 },
      { date: '2024-07-01', close: 190 },
    ])
    render(<ClosedPositionsTable payload={SAMPLE} />, { wrapper: Wrapper })
    await waitFor(() =>
      expect(screen.getAllByTestId('since-exit-chart').length).toBeGreaterThan(0),
    )
    const charts = screen.getAllByTestId('since-exit-chart')
    expect(charts.length).toBeGreaterThan(0)
  })

  it('falls back to numeric-only when history fetch rejects', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('network error')))
    render(<ClosedPositionsTable payload={{ ...SAMPLE, closed_positions: [MSFT_ROW] }} />, { wrapper: Wrapper })
    await waitFor(() =>
      expect(screen.queryByTestId('since-exit-chart')).not.toBeInTheDocument(),
    )
    expect(screen.getByText(/missed gain|avoided loss/i)).toBeInTheDocument()
  })

  it('falls back to numeric-only when history returns empty points', async () => {
    makeFetch([])
    render(<ClosedPositionsTable payload={{ ...SAMPLE, closed_positions: [MSFT_ROW] }} />, { wrapper: Wrapper })
    await waitFor(() =>
      expect(screen.queryByTestId('since-exit-chart')).not.toBeInTheDocument(),
    )
    expect(screen.getByText(/missed gain|avoided loss/i)).toBeInTheDocument()
  })

  it('since-exit chart includes a reference line at the exit price', async () => {
    makeFetch([
      { date: '2024-06-01', close: 180 },
      { date: '2024-07-01', close: 190 },
    ])
    render(
      <ClosedPositionsTable payload={{ ...SAMPLE, closed_positions: [MSFT_ROW] }} />,
      { wrapper: Wrapper },
    )
    await waitFor(() =>
      expect(screen.getByTestId('since-exit-chart')).toBeInTheDocument(),
    )
    const refLine = screen.getByTestId('reference-line')
    expect(refLine).toBeInTheDocument()
    expect(refLine.getAttribute('data-y')).toBe(String(MSFT_ROW.exit_avg_price_native))
  })
})
