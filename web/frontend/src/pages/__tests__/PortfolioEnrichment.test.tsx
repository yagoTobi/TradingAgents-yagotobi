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

function Wrapper({ children }: { children: React.ReactNode }) {
  return <ThemeProvider><MemoryRouter>{children}</MemoryRouter></ThemeProvider>
}

const ENRICHED_PORTFOLIO = {
  reconciled: true,
  account_id: 'U123',
  as_of_date: '2026-07-17',
  nav_eur: 100000,
  nav_basis: 'market',
  positions: [
    {
      symbol: 'MSFT',
      name: 'MICROSOFT CORP',
      sector: 'Technology',
      asset_class: 'STK',
      currency: 'USD',
      quantity: 51.02,
      avg_cost_base: 490,
      value: 82000,
      value_basis: 'market',
      weight_pct: 82.0,
      realized_pnl_ytd_base: 300,
      analyst_ticker: 'MSFT',
      ticker_unverified: false,
      unrealized_pnl_base: 1234.56,
      first_bought: '2025-11-18',
      instrument_key: 'US5949181045',
      subcategory: { id: 1, label: 'Global Core Equity', color_hex: '#3b82f6' },
      lots: [
        { trade_dt: '2025-11-18', quantity: 51.02, price_native: 489.99, currency: 'USD' },
      ],
    },
    {
      symbol: 'VWCE',
      name: 'VANGUARD FTSE ALL-WORLD',
      sector: 'Other',
      asset_class: 'ETF',
      currency: 'EUR',
      quantity: 10,
      avg_cost_base: 100,
      value: 18000,
      value_basis: 'market',
      weight_pct: 18.0,
      realized_pnl_ytd_base: -50,
      analyst_ticker: 'VWCE.DE',
      ticker_unverified: false,
      unrealized_pnl_base: null,
      first_bought: '2025-12-01',
      instrument_key: 'IE00B3RBWM25',
      subcategory: { id: 2, label: 'Global Diversified ETF', color_hex: '#10b981' },
      lots: [
        { trade_dt: '2025-12-01', quantity: 10, price_native: 99.50, currency: 'EUR' },
      ],
    },
  ],
  allocation_by_sector: [
    { sector: 'Technology', value: 82000, weight_pct: 82.0 },
    { sector: 'Other', value: 18000, weight_pct: 18.0 },
  ],
  allocation_by_asset_class: [
    { asset_class: 'STK', value: 82000, weight_pct: 82.0 },
    { asset_class: 'ETF', value: 18000, weight_pct: 18.0 },
  ],
  allocation_by_subcategory: [
    { id: 1, label: 'Global Core Equity', color_hex: '#3b82f6', value: 82000, weight_pct: 82.0 },
    { id: 2, label: 'Global Diversified ETF', color_hex: '#10b981', value: 18000, weight_pct: 18.0 },
  ],
}

function stubFetch(portfolio = ENRICHED_PORTFOLIO) {
  vi.stubGlobal('fetch', vi.fn().mockImplementation((url: string) => {
    const u = String(url)
    if (u.includes('/api/portfolio/subcategories')) {
      return Promise.resolve({ ok: true, json: async () => ({ subcategories: [] }) })
    }
    if (u.includes('/api/portfolio/history')) {
      return Promise.resolve({ ok: true, json: async () => ({ ticker: '', points: [] }) })
    }
    if (u.includes('/api/portfolio/refresh')) {
      return Promise.resolve({ ok: true, json: async () => ({ available: false }) })
    }
    if (u.includes('/api/portfolio')) {
      return Promise.resolve({ ok: true, json: async () => portfolio })
    }
    return Promise.reject(new Error(`Unhandled fetch: ${url}`))
  }))
}

describe('PortfolioEnrichment', () => {
  it('renders instrument name and ticker', async () => {
    stubFetch()
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText('MICROSOFT CORP')).toBeInTheDocument())
    expect(screen.getByText('MSFT')).toBeInTheDocument()
    expect(screen.getByText('VANGUARD FTSE ALL-WORLD')).toBeInTheDocument()
    expect(screen.getByText('VWCE')).toBeInTheDocument()
  })

  it('pie uses subcategory heading when allocation_by_subcategory present', async () => {
    stubFetch()
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() =>
      expect(screen.getByText(/allocation by subcategory/i)).toBeInTheDocument()
    )
  })

  it('row expands to show purchase date and unrealized P&L', async () => {
    stubFetch()
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText('MICROSOFT CORP')).toBeInTheDocument())

    fireEvent.click(screen.getByRole('button', { name: /toggle msft details/i }))

    await waitFor(() =>
      expect(screen.getByTestId('detail-MSFT')).toBeInTheDocument()
    )
    const detail = screen.getByTestId('detail-MSFT')
    expect(detail.textContent).toContain('2025-11-18')
    expect(detail.textContent).toMatch(/1[,.]?234/)
  })

  it('unrealized P&L shows cost-basis placeholder when null', async () => {
    stubFetch()
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText('VANGUARD FTSE ALL-WORLD')).toBeInTheDocument())

    fireEvent.click(screen.getByRole('button', { name: /toggle vwce details/i }))

    await waitFor(() =>
      expect(screen.getByTestId('detail-VWCE')).toBeInTheDocument()
    )
    expect(screen.getByTestId('detail-VWCE').textContent).toContain('cost basis')
  })

  it('View full details link navigates to instrument page', async () => {
    stubFetch()
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText('MICROSOFT CORP')).toBeInTheDocument())

    fireEvent.click(screen.getByRole('button', { name: /toggle msft details/i }))

    await waitFor(() => expect(screen.getByTestId('detail-MSFT')).toBeInTheDocument())

    const link = screen.getByTestId('view-full-details')
    expect(link.tagName).toBe('A')
    expect(link).toHaveAttribute('href', '/portfolio/instrument/US5949181045')
  })

  it('collapse hides detail', async () => {
    stubFetch()
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText('MICROSOFT CORP')).toBeInTheDocument())

    const toggleBtn = screen.getByRole('button', { name: /toggle msft details/i })
    fireEvent.click(toggleBtn)
    await waitFor(() => expect(screen.getByTestId('detail-MSFT')).toBeInTheDocument())

    fireEvent.click(toggleBtn)
    await waitFor(() =>
      expect(screen.queryByTestId('detail-MSFT')).not.toBeInTheDocument()
    )
  })
})
