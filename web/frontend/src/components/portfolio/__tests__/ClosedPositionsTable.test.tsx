/// <reference types="@testing-library/jest-dom" />
import React from 'react'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ThemeProvider } from '../../../context/ThemeContext'
import {
  ClosedPositionsTable,
  type ClosedPosition,
  type ClosedPositionsPayload,
} from '../ClosedPositionsTable'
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

const AAPL_ROW: ClosedPosition = {
  account_id: 'U123',
  con_id: 101,
  symbol: 'AAPL',
  name: null,
  isin: 'US0378331005',
  listing_exchange: 'NASDAQ',
  asset_class: 'STK',
  currency: 'USD',
  base_currency: 'EUR',
  matching_rule: 'FIFO',
  view: 'management',
  episode_index: 1,
  quantity: 10,
  entry_date: '2024-01-02',
  entry_avg_price_native: 150.0,
  entry_avg_price_base: 138.0,
  exit_date: '2024-06-01',
  exit_avg_price_native: 180.0,
  exit_avg_price_base: 165.6,
  cost_basis_base: 1380,
  proceeds_base: 1680,
  fees_base: 0,
  realized_pnl_base: 300.0,
  holding_period_days: 150,
  since_exit: null,
  subcategory: { id: 1, label: 'US Equities', color_hex: '#4f8ef7' },
}

const MSFT_ROW: ClosedPosition = {
  account_id: 'U123',
  con_id: 102,
  symbol: 'MSFT',
  name: null,
  isin: 'US5949181045',
  listing_exchange: 'NASDAQ',
  asset_class: 'STK',
  currency: 'USD',
  base_currency: 'EUR',
  matching_rule: 'FIFO',
  view: 'management',
  episode_index: 1,
  quantity: 10,
  entry_date: '2023-03-01',
  entry_avg_price_native: 250.0,
  entry_avg_price_base: 230.0,
  exit_date: '2023-09-01',
  exit_avg_price_native: 320.0,
  exit_avg_price_base: 294.0,
  cost_basis_base: 2300,
  proceeds_base: 3000,
  fees_base: 0,
  realized_pnl_base: 700.0,
  holding_period_days: 184,
  since_exit: {
    analyst_ticker: 'MSFT',
    ticker_unverified: false,
    pct_change: 15.3,
    as_of: '2024-12-01',
    exit_price: 320,
    current_price: 368.96,
  },
  subcategory: { id: 2, label: 'Tech', color_hex: '#f7954f' },
}

const SAMPLE: ClosedPositionsPayload = {
  matching_rule: 'FIFO',
  view: 'management',
  unmatched_count: 0,
  closed_positions: [AAPL_ROW, MSFT_ROW],
  available: true,
  reason: null,
}

describe('ClosedPositionsTable', () => {
  it('renders all six required fields for each row', () => {
    makeFetch()
    render(<ClosedPositionsTable payload={SAMPLE} />, { wrapper: Wrapper })

    expect(screen.getByText('AAPL')).toBeInTheDocument()
    expect(screen.getByText('2024-01-02')).toBeInTheDocument()
    expect(screen.getByText('USD 150.00')).toBeInTheDocument()
    expect(screen.getByText('2024-06-01')).toBeInTheDocument()
    expect(screen.getByText('USD 180.00')).toBeInTheDocument()
    expect(screen.getByText('5mo')).toBeInTheDocument()
  })

  it('labels native prices and base-currency realised P&L explicitly', () => {
    makeFetch()
    render(<ClosedPositionsTable payload={{ ...SAMPLE, closed_positions: [AAPL_ROW] }} />, {
      wrapper: Wrapper,
    })

    expect(screen.getByText('USD 150.00')).toBeInTheDocument()
    expect(screen.getByText('USD 180.00')).toBeInTheDocument()
    expect(
      within(screen.getByTestId('closed-position-row-AAPL-1')).getByText('+EUR 300'),
    ).toBeInTheDocument()
  })

  it('does not repeat the irrelevant asset-class field', () => {
    makeFetch()
    render(<ClosedPositionsTable payload={SAMPLE} />, { wrapper: Wrapper })
    expect(screen.queryByText('STK')).not.toBeInTheDocument()
  })

  it('groups rows by subcategory bucket with section header per bucket', () => {
    makeFetch()
    render(<ClosedPositionsTable payload={SAMPLE} />, { wrapper: Wrapper })

    expect(screen.getByTestId('section-header-1')).toBeInTheDocument()
    expect(screen.getByTestId('section-header-2')).toBeInTheDocument()
    expect(screen.getByText('US Equities')).toBeInTheDocument()
    expect(screen.getByText('Tech')).toBeInTheDocument()
  })

  it('shows aggregate realised P&L in each group header', () => {
    makeFetch()
    render(<ClosedPositionsTable payload={SAMPLE} />, { wrapper: Wrapper })

    expect(within(screen.getByTestId('section-header-1')).getByText('+EUR 300')).toBeInTheDocument()
    expect(within(screen.getByTestId('section-header-2')).getByText('+EUR 700')).toBeInTheDocument()
  })

  it('collapses and expands category groups', async () => {
    const user = userEvent.setup()
    makeFetch()
    render(<ClosedPositionsTable payload={SAMPLE} />, { wrapper: Wrapper })

    const groupButton = screen.getByRole('button', { name: /US Equities/i })
    expect(groupButton).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByTestId('closed-position-row-AAPL-1')).toBeInTheDocument()

    await user.click(groupButton)
    expect(groupButton).toHaveAttribute('aria-expanded', 'false')
    expect(screen.queryByTestId('closed-position-row-AAPL-1')).not.toBeInTheDocument()

    await user.click(groupButton)
    expect(screen.getByTestId('closed-position-row-AAPL-1')).toBeInTheDocument()
  })

  it('sorts newest exits first within each group', () => {
    makeFetch()
    const newer = {
      ...MSFT_ROW,
      exit_date: '2025-01-15',
      subcategory: AAPL_ROW.subcategory,
    }
    render(
      <ClosedPositionsTable
        payload={{ ...SAMPLE, closed_positions: [AAPL_ROW, newer] }}
      />,
      { wrapper: Wrapper },
    )

    const rows = screen.getAllByTestId(/closed-position-row-/)
    expect(rows.map((row) => row.getAttribute('data-testid'))).toEqual([
      'closed-position-row-MSFT-1',
      'closed-position-row-AAPL-1',
    ])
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

  it('uses fixed column widths and keeps the instrument column sticky', () => {
    makeFetch()
    render(<ClosedPositionsTable payload={SAMPLE} />, { wrapper: Wrapper })

    const table = screen.getByRole('table', { name: 'Closed positions' })
    expect(table).toHaveStyle({ minWidth: '61rem' })
    const cols = table.querySelectorAll('col')
    expect(Array.from(cols).map((col) => col.getAttribute('style'))).toEqual([
      'width: 16rem;',
      'width: 9rem;',
      'width: 9rem;',
      'width: 10rem;',
      'width: 5.5rem;',
      'width: 11.5rem;',
    ])

    expect(screen.getByRole('columnheader', { name: 'Instrument' })).toHaveClass('left-0', 'z-40')
    expect(screen.getByTestId('closed-position-row-AAPL-1').firstElementChild).toHaveClass(
      'sticky',
      'left-0',
    )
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
    expect(refLine.getAttribute('data-label')).toBe('')
  })
})
