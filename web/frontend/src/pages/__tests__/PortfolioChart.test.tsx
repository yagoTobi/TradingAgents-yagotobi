/// <reference types="@testing-library/jest-dom" />
import { render, screen, waitFor, fireEvent } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { ThemeProvider } from '../../context/ThemeContext'
import PortfolioPage from '../PortfolioPage'

vi.mock('recharts', () => ({
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => <>{children}</>,
  PieChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="pie-chart">{children}</div>
  ),
  Pie: () => null,
  Cell: () => null,
  Tooltip: () => null,
  Legend: () => null,
}))

beforeEach(() => {
  Object.defineProperty(window, 'matchMedia', {
    writable: true,
    value: (query: string) => ({
      matches: false, media: query, onchange: null,
      addListener: () => {}, removeListener: () => {},
      addEventListener: () => {}, removeEventListener: () => {},
      dispatchEvent: () => false,
    }),
  })
})

function Wrapper({ children }: { children: React.ReactNode }) {
  return <ThemeProvider><MemoryRouter>{children}</MemoryRouter></ThemeProvider>
}

const CHART_PORTFOLIO = {
  reconciled: true,
  account_id: 'U999',
  as_of_date: '2026-07-18',
  nav_eur: 50000,
  nav_basis: 'market',
  positions: [
    {
      symbol: 'MSFT',
      name: 'MICROSOFT CORP',
      listing_exchange: 'NASDAQ',
      asset_class: 'STK',
      quantity: 10,
      avg_cost_base: 420,
      value: 45000,
      value_basis: 'market',
      weight_pct: 90.0,
      realized_pnl_ytd_base: 200,
      analyst_ticker: 'MSFT',
      ticker_unverified: false,
      unrealized_pnl_base: 800,
      first_bought: '2025-11-18',
      lots: [],
    },
    {
      symbol: 'XMK9',
      name: 'SOME GETTEX FUND',
      listing_exchange: 'GETTEX',
      asset_class: 'ETF',
      quantity: 5,
      avg_cost_base: 100,
      value: 5000,
      value_basis: 'market',
      weight_pct: 10.0,
      realized_pnl_ytd_base: 0,
      analyst_ticker: 'XMK9',
      ticker_unverified: false,
      unrealized_pnl_base: null,
      first_bought: null,
      lots: [],
    },
  ],
  allocation_by_asset_class: [
    { asset_class: 'STK', value: 45000, weight_pct: 90.0 },
    { asset_class: 'ETF', value: 5000, weight_pct: 10.0 },
  ],
}

function stubFetch(portfolio = CHART_PORTFOLIO) {
  vi.stubGlobal('fetch', vi.fn()
    .mockResolvedValueOnce({ ok: true, json: async () => ({ available: false }) } as Response)
    .mockResolvedValueOnce({ ok: true, json: async () => portfolio } as Response),
  )
}

describe('PortfolioChart', () => {
  it('sticky header present', async () => {
    stubFetch()
    const { container } = render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText('MICROSOFT CORP')).toBeInTheDocument())
    const theadRow = container.querySelector('thead tr')!
    expect(theadRow).not.toBeNull()
    expect(theadRow.className).toContain('sticky')
    expect(theadRow.className).toContain('top-0')
  })

  it('no chart when collapsed', async () => {
    stubFetch()
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText('MICROSOFT CORP')).toBeInTheDocument())
    expect(screen.queryByTestId('tv-chart')).toBeNull()
  })

  it('chart mounts on expand for mapped symbol', async () => {
    stubFetch()
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText('MICROSOFT CORP')).toBeInTheDocument())

    fireEvent.click(screen.getByRole('button', { name: /toggle msft details/i }))

    await waitFor(() => expect(screen.getByTestId('tv-chart')).toBeInTheDocument())
    const chart = screen.getByTestId('tv-chart')
    expect(chart.getAttribute('data-tv-symbol')).toBe('NASDAQ:MSFT')
    expect(chart.getAttribute('data-tv-range')).toMatch(/^(1M|3M|6M|12M|60M|ALL)$/)
  })

  it('fallback for unmapped exchange', async () => {
    stubFetch()
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText('SOME GETTEX FUND')).toBeInTheDocument())

    fireEvent.click(screen.getByRole('button', { name: /toggle xmk9 details/i }))

    await waitFor(() => expect(screen.getByTestId('detail-XMK9')).toBeInTheDocument())
    expect(screen.queryByTestId('tv-chart')).toBeNull()
    expect(screen.getByText('Chart unavailable for this listing.')).toBeInTheDocument()
  })

  it('chart unmounts on collapse', async () => {
    stubFetch()
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText('MICROSOFT CORP')).toBeInTheDocument())

    const toggleBtn = screen.getByRole('button', { name: /toggle msft details/i })
    fireEvent.click(toggleBtn)
    await waitFor(() => expect(screen.getByTestId('tv-chart')).toBeInTheDocument())

    fireEvent.click(toggleBtn)
    await waitFor(() => expect(screen.queryByTestId('tv-chart')).toBeNull())
  })
})
