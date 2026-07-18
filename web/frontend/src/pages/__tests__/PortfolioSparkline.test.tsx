/// <reference types="@testing-library/jest-dom" />
import { render, screen, waitFor, fireEvent } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { ThemeProvider } from '../../context/ThemeContext'
import PortfolioPage, { __resetPortfolioPageCache } from '../PortfolioPage'

vi.mock('recharts', () => ({
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => <>{children}</>,
  PieChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="pie-chart">{children}</div>
  ),
  Pie: () => null,
  Cell: () => null,
  Tooltip: () => null,
  Legend: () => null,
  LineChart: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  Line: () => null,
  XAxis: () => null,
  YAxis: () => null,
  ReferenceLine: () => null,
}))

beforeEach(() => {
  __resetPortfolioPageCache()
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

afterEach(() => {
  vi.restoreAllMocks()
})

function Wrapper({ children }: { children: React.ReactNode }) {
  return <ThemeProvider><MemoryRouter>{children}</MemoryRouter></ThemeProvider>
}

const AAPL_PORTFOLIO = {
  reconciled: true,
  account_id: 'U001',
  as_of_date: '2026-07-18',
  nav_eur: 10000,
  nav_basis: 'market',
  positions: [
    {
      symbol: 'AAPL',
      name: 'APPLE INC',
      listing_exchange: 'NASDAQ',
      asset_class: 'STK',
      quantity: 10,
      avg_cost_base: 92.89,
      value: 1000,
      value_basis: 'market',
      weight_pct: 100.0,
      realized_pnl_ytd_base: 0,
      analyst_ticker: 'AAPL',
      ticker_unverified: false,
      unrealized_pnl_base: 107.11,
      first_bought: '2025-12-01',
      lots: [
        { trade_dt: '2025-12-01', quantity: 10, price_native: 92.89, currency: 'EUR' },
      ],
    },
  ],
}

function makeFetch(
  portfolio = AAPL_PORTFOLIO,
  historyPoints: { date: string; close: number }[] = [],
) {
  const mockFn = vi.fn().mockImplementation((url: string) => {
    const u = String(url)
    if (u.includes('/api/portfolio/history')) {
      return Promise.resolve({ ok: true, json: async () => ({ ticker: 'AAPL', points: historyPoints }) })
    }
    if (u.includes('/api/portfolio/refresh')) {
      return Promise.resolve({ ok: true, json: async () => ({ available: false }) })
    }
    if (u.includes('/api/portfolio')) {
      return Promise.resolve({ ok: true, json: async () => portfolio })
    }
    return Promise.reject(new Error(`Unhandled fetch: ${url}`))
  })
  vi.stubGlobal('fetch', mockFn)
  return mockFn
}

describe('PortfolioSparkline', () => {
  it('sparkline renders on expand', async () => {
    makeFetch(AAPL_PORTFOLIO, [
      { date: '2025-12-01', close: 92.89 },
      { date: '2026-07-18', close: 200.00 },
    ])
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText('APPLE INC')).toBeInTheDocument())

    fireEvent.click(screen.getByRole('button', { name: /toggle aapl details/i }))

    await waitFor(() => expect(screen.getByTestId('sparkline')).toBeInTheDocument())
  })

  it('sparkline empty state', async () => {
    makeFetch(AAPL_PORTFOLIO, [])
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText('APPLE INC')).toBeInTheDocument())

    fireEvent.click(screen.getByRole('button', { name: /toggle aapl details/i }))

    await waitFor(() => expect(screen.getByTestId('sparkline-empty')).toBeInTheDocument())
    expect(screen.queryByTestId('sparkline')).toBeNull()
  })

  it('two-column layout', async () => {
    makeFetch(AAPL_PORTFOLIO, [
      { date: '2025-12-01', close: 92.89 },
      { date: '2026-07-18', close: 200.00 },
    ])
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText('APPLE INC')).toBeInTheDocument())

    fireEvent.click(screen.getByRole('button', { name: /toggle aapl details/i }))

    await waitFor(() => expect(screen.getByTestId('detail-AAPL')).toBeInTheDocument())
    const detail = screen.getByTestId('detail-AAPL')
    expect(detail.textContent).toContain('2025-12-01')

    await waitFor(() => expect(screen.getByTestId('sparkline')).toBeInTheDocument())
    expect(detail.contains(screen.getByTestId('sparkline'))).toBe(true)
  })

  it('Full chart link opens Yahoo Finance for the analyst ticker', async () => {
    makeFetch(AAPL_PORTFOLIO, [{ date: '2025-12-01', close: 92.89 }])
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText('APPLE INC')).toBeInTheDocument())

    fireEvent.click(screen.getByRole('button', { name: /toggle aapl details/i }))

    await waitFor(() => expect(screen.getByTestId('detail-AAPL')).toBeInTheDocument())
    await waitFor(() => expect(screen.getByTestId('sparkline')).toBeInTheDocument())

    const link = screen.getByRole('link', { name: /full chart/i })
    expect(link).toHaveAttribute('target', '_blank')
    expect(link.getAttribute('rel')).toMatch(/noopener/)
    const href = link.getAttribute('href') ?? ''
    expect(href).toMatch(/finance\.yahoo\.com/)
    expect(href).toContain('AAPL')
  })

  it('no history fetch when collapsed', async () => {
    const mockFn = makeFetch()
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText('APPLE INC')).toBeInTheDocument())

    expect(screen.queryByTestId('sparkline')).toBeNull()
    expect(screen.queryByTestId('sparkline-loading')).toBeNull()

    const historyCalls = mockFn.mock.calls.filter((args) =>
      String(args[0]).includes('/api/portfolio/history'),
    )
    expect(historyCalls).toHaveLength(0)
  })

  it('empty history still links out to the full chart', async () => {
    const portfolio = {
      ...AAPL_PORTFOLIO,
      positions: [{
        ...AAPL_PORTFOLIO.positions[0],
        symbol: 'XM29',
        analyst_ticker: 'XM29',
        listing_exchange: 'GETTEX',
        name: 'GETTEX FUND',
        lots: [],
      }],
    }
    makeFetch(portfolio, [])
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText('GETTEX FUND')).toBeInTheDocument())

    fireEvent.click(screen.getByRole('button', { name: /toggle xm29 details/i }))

    await waitFor(() => expect(screen.getByTestId('detail-XM29')).toBeInTheDocument())
    await waitFor(() => expect(screen.getByTestId('sparkline-empty')).toBeInTheDocument())

    const link = screen.getByRole('link', { name: /full chart/i })
    const href = link.getAttribute('href') ?? ''
    expect(href).toMatch(/finance\.yahoo\.com/)
    expect(href).toContain('XM29')
  })
})
