/// <reference types="@testing-library/jest-dom" />
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { ThemeProvider } from '../../context/ThemeContext'
import PortfolioPage, { __resetPortfolioPageCache } from '../PortfolioPage'

vi.mock('../../components/common/EChart', () => ({
  EChart: ({ testId }: { testId: string }) => (
    <div data-testid={testId} data-chart-engine="echarts" />
  ),
}))

// mock matchMedia for jsdom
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
  vi.stubGlobal('ResizeObserver', class {
    observe() {}
    unobserve() {}
    disconnect() {}
  })
})

function Wrapper({ children }: { children: React.ReactNode }) {
  return <ThemeProvider><MemoryRouter>{children}</MemoryRouter></ThemeProvider>
}

const EMPTY_PORTFOLIO = { reconciled: false, positions: [], nav_eur: 0, account_id: null }

const SEEDED_PORTFOLIO = {
  reconciled: true,
  account_id: 'U123',
  as_of_date: '2026-07-17',
  nav_eur: 2900,
  nav_basis: 'mixed',
  cash: {
    base_currency: 'EUR',
    total_base: 650,
    basis: 'converted',
    degraded_currencies: [],
    by_currency: [
      { currency: 'EUR', amount: 500 },
      { currency: 'USD', amount: 175 },
    ],
  },
  positions: [
    {
      symbol: 'AAPL', asset_class: 'STK', currency: 'USD',
      quantity: 10, avg_cost_base: 100, value: 2000, value_basis: 'market',
      weight_pct: 68.97, realized_pnl_ytd_base: 150,
      unrealized_pnl_base: 250, instrument_key: 'SYM:AAPL',
      analyst_ticker: 'AAPL', ticker_unverified: false,
    },
    {
      symbol: 'VWCE', asset_class: 'ETF', currency: 'EUR',
      quantity: 5, avg_cost_base: 100, value: 500, value_basis: 'market',
      weight_pct: 17.24, realized_pnl_ytd_base: -20,
      unrealized_pnl_base: -25, instrument_key: 'SYM:VWCE',
      analyst_ticker: 'VWCE.DE', ticker_unverified: false,
    },
  ],
}

const UNRECONCILED_PORTFOLIO = { ...SEEDED_PORTFOLIO, reconciled: false }

describe('PortfolioPage', () => {
  it('renders Portfolio heading', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true, json: async () => ({ available: false, reason: '' }),
    } as Response))
    render(<PortfolioPage />, { wrapper: Wrapper })
    expect(screen.getByRole('heading', { name: /portfolio/i })).toBeInTheDocument()
  })

  it('renders empty-state when no positions', async () => {
    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce({ ok: true, json: async () => ({ available: false }) } as Response)
      .mockResolvedValueOnce({ ok: true, json: async () => EMPTY_PORTFOLIO } as Response))
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText(/no positions found/i)).toBeInTheDocument())
  })

  it('renders NAV and basis label from mocked payload', async () => {
    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce({ ok: true, json: async () => ({ available: false }) } as Response)
      .mockResolvedValueOnce({ ok: true, json: async () => SEEDED_PORTFOLIO } as Response))
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText(/2,900/)).toBeInTheDocument())
    expect(screen.getByText(/mixed/i)).toBeInTheDocument()
  })

  it('combines title, NAV, and cash into one responsive summary header', async () => {
    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce({ ok: true, json: async () => ({ available: false }) } as Response)
      .mockResolvedValueOnce({ ok: true, json: async () => SEEDED_PORTFOLIO } as Response))
    render(<PortfolioPage />, { wrapper: Wrapper })

    const header = await screen.findByTestId('portfolio-summary-header')
    expect(header).toContainElement(screen.getByRole('heading', { name: 'Portfolio' }))
    expect(header).toContainElement(screen.getByTestId('portfolio-nav-summary'))
    expect(header).toContainElement(screen.getByTestId('cash-summary'))
    expect(header.className).toContain('flex-wrap')
  })

  it('lets portfolio content use the full available width', async () => {
    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce({ ok: true, json: async () => ({ available: false }) } as Response)
      .mockResolvedValueOnce({ ok: true, json: async () => SEEDED_PORTFOLIO } as Response))
    const { container } = render(<PortfolioPage />, { wrapper: Wrapper })

    await screen.findByText('AAPL')
    const content = screen.getByTestId('portfolio-content')
    expect(content.className).toContain('w-full')
    expect(content.querySelector('[style*="max-width"]')).toBeNull()
    expect(container.querySelector('table[aria-label="Portfolio holdings"]')).toBeInTheDocument()
  })

  it('renders one row per position with correct weight%', async () => {
    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce({ ok: true, json: async () => ({ available: false }) } as Response)
      .mockResolvedValueOnce({ ok: true, json: async () => SEEDED_PORTFOLIO } as Response))
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText('AAPL')).toBeInTheDocument())
    expect(screen.getByText('VWCE')).toBeInTheDocument()
    expect(screen.getByText('69.0%')).toBeInTheDocument()
  })

  it('shows Reconciled badge when reconciled=true', async () => {
    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce({ ok: true, json: async () => ({ available: false }) } as Response)
      .mockResolvedValueOnce({ ok: true, json: async () => SEEDED_PORTFOLIO } as Response))
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText('Reconciled ✓')).toBeInTheDocument())
  })

  it('shows unreconciled banner when reconciled=false and positions present', async () => {
    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce({ ok: true, json: async () => ({ available: false }) } as Response)
      .mockResolvedValueOnce({ ok: true, json: async () => UNRECONCILED_PORTFOLIO } as Response))
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText(/positions shown may be unreconciled/i)).toBeInTheDocument())
    // Data must still be visible
    expect(screen.getByText('AAPL')).toBeInTheDocument()
  })

  it('revalidates a cached portfolio when the window regains focus', async () => {
    const corrected = {
      ...SEEDED_PORTFOLIO,
      reconciled: false,
      holdings_basis: 'broker',
      as_of_date: '2026-08-24',
      nav_eur: 10565888.8259,
    }
    let portfolioCalls = 0
    vi.stubGlobal('fetch', vi.fn().mockImplementation((url: string) => {
      const path = String(url)
      if (path.endsWith('/api/portfolio/refresh')) {
        return Promise.resolve(new Response(JSON.stringify({ available: false }), { status: 200 }))
      }
      if (path.endsWith('/api/portfolio/subcategories')) {
        return Promise.resolve(new Response(JSON.stringify({ subcategories: [] }), { status: 200 }))
      }
      if (path.endsWith('/api/portfolio')) {
        portfolioCalls += 1
        const body = portfolioCalls === 1 ? SEEDED_PORTFOLIO : corrected
        return Promise.resolve(new Response(JSON.stringify(body), { status: 200 }))
      }
      return Promise.reject(new Error(`Unhandled fetch: ${url}`))
    }))

    render(<PortfolioPage />, { wrapper: Wrapper })
    await screen.findByText(/2,900/)

    fireEvent.focus(window)

    await waitFor(() =>
      expect(screen.getByTestId('portfolio-nav-summary')).toHaveTextContent(/10,565,889/)
    )
    expect(portfolioCalls).toBe(2)
  })

  it('renders "Analyse →" button per position', async () => {
    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce({ ok: true, json: async () => ({ available: false }) } as Response)
      .mockResolvedValueOnce({ ok: true, json: async () => SEEDED_PORTFOLIO } as Response))
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => screen.getByText('AAPL'))
    const btns = screen.getAllByRole('button', { name: /analyse/i })
    expect(btns).toHaveLength(SEEDED_PORTFOLIO.positions.length)
  })

  it('uses a compact performance-oriented holdings table', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation((url: string) => {
        const path = String(url)
        if (path.endsWith('/api/portfolio/refresh')) {
          return Promise.resolve(new Response(JSON.stringify({ available: false }), { status: 200 }))
        }
        if (path.endsWith('/api/portfolio/subcategories')) {
          return Promise.resolve(new Response(JSON.stringify({ subcategories: [] }), { status: 200 }))
        }
        if (path.endsWith('/api/portfolio/returns/batch')) {
          return Promise.resolve(
            new Response(
              JSON.stringify({
                items: [
                  {
                    key: 'SYM:AAPL',
                    ticker: 'AAPL',
                    as_of: '2026-08-11',
                    latest_close: 200,
                    windows: {
                      '5d': { pct: 1.2, start_date: '2026-08-04', start_close: 197.63 },
                      '2w': null,
                      '1m': { pct: 3.4, start_date: '2026-07-11', start_close: 193.42 },
                      '3m': { pct: 7.8, start_date: '2026-05-11', start_close: 185.53 },
                      '6m': { pct: 12.6, start_date: '2026-02-11', start_close: 177.62 },
                      '1y': null,
                      '3y': null,
                      '5y': null,
                    },
                  },
                ],
              }),
              { status: 200 },
            ),
          )
        }
        if (path.endsWith('/api/portfolio')) {
          return Promise.resolve(new Response(JSON.stringify(SEEDED_PORTFOLIO), { status: 200 }))
        }
        return Promise.reject(new Error(`Unhandled fetch: ${url}`))
      }),
    )

    render(<PortfolioPage />, { wrapper: Wrapper })

    expect(await screen.findByRole('columnheader', { name: /instrument/i })).toBeInTheDocument()
    expect(screen.getByRole('columnheader', { name: 'P&L' })).toBeInTheDocument()
    expect(screen.getByRole('columnheader', { name: '1W' })).toBeInTheDocument()
    expect(screen.getByRole('columnheader', { name: '1M' })).toBeInTheDocument()
    expect(screen.getByRole('columnheader', { name: '3M' })).toBeInTheDocument()
    expect(screen.getByRole('columnheader', { name: '6M' })).toBeInTheDocument()
    expect(screen.queryByRole('columnheader', { name: 'Class' })).not.toBeInTheDocument()
    expect(screen.queryByRole('columnheader', { name: 'Basis' })).not.toBeInTheDocument()
    expect(screen.queryByRole('columnheader', { name: 'YTD P&L' })).not.toBeInTheDocument()
    expect(await screen.findByText('+1.2%')).toBeInTheDocument()
    expect(screen.getByText('+€250')).toBeInTheDocument()
  })
})
