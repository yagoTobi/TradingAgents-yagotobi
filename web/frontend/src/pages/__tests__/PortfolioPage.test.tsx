/// <reference types="@testing-library/jest-dom" />
import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { ThemeProvider } from '../../context/ThemeContext'
import PortfolioPage, { __resetPortfolioPageCache } from '../PortfolioPage'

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
  positions: [
    {
      symbol: 'AAPL', asset_class: 'STK', currency: 'USD',
      quantity: 10, avg_cost_base: 100, value: 2000, value_basis: 'market',
      weight_pct: 68.97, realized_pnl_ytd_base: 150,
      analyst_ticker: 'AAPL', ticker_unverified: false,
    },
    {
      symbol: 'VWCE', asset_class: 'ETF', currency: 'EUR',
      quantity: 5, avg_cost_base: 100, value: 500, value_basis: 'market',
      weight_pct: 17.24, realized_pnl_ytd_base: -20,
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

  it('renders "Analyse →" button per position', async () => {
    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce({ ok: true, json: async () => ({ available: false }) } as Response)
      .mockResolvedValueOnce({ ok: true, json: async () => SEEDED_PORTFOLIO } as Response))
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => screen.getByText('AAPL'))
    const btns = screen.getAllByRole('button', { name: /analyse/i })
    expect(btns).toHaveLength(SEEDED_PORTFOLIO.positions.length)
  })
})
