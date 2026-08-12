/// <reference types="@testing-library/jest-dom" />
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { ThemeProvider } from '../../context/ThemeContext'
import PortfolioPage, { __resetPortfolioPageCache } from '../PortfolioPage'

// recharts may be introduced by a sibling task (AllocationPie). Mock it so
// these state tests are resilient whether or not recharts is installed.
vi.mock('recharts', () => ({
  ResponsiveContainer: ({ children }: any) => children,
  PieChart: ({ children }: any) => <div data-testid="pie-chart">{children}</div>,
  Pie: () => null,
  Cell: () => null,
  Tooltip: () => null,
  Legend: () => null,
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
})

function Wrapper({ children }: { children: React.ReactNode }) {
  return <ThemeProvider><MemoryRouter>{children}</MemoryRouter></ThemeProvider>
}

const POSITION = {
  symbol: 'AAPL', asset_class: 'STK', currency: 'USD', quantity: 10,
  avg_cost_base: 100, value: 2000, value_basis: 'market', weight_pct: 100,
  realized_pnl_ytd_base: 0, analyst_ticker: 'AAPL', ticker_unverified: false,
}

// ── State (a): empty positions ────────────────────────────────────────────

describe('State (a) — empty positions', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce({ ok: true, json: async () => ({ available: false }) } as Response)
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ reconciled: false, positions: [], nav_eur: 0, account_id: null }),
      } as Response),
    )
  })

  it('shows empty-state hint to run a Flex pull', async () => {
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() =>
      expect(screen.getByText(/no positions found/i)).toBeInTheDocument()
    )
    expect(screen.getByText(/run a flex pull/i)).toBeInTheDocument()
  })

  it('does not show the positions table', async () => {
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => screen.getByText(/no positions found/i))
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })
})

// ── State (b): positions + unreconciled ───────────────────────────────────

describe('State (b) — positions + unreconciled', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce({ ok: true, json: async () => ({ available: false }) } as Response)
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          reconciled: false, account_id: 'U123', as_of_date: '2026-07-17',
          nav_eur: 2000, nav_basis: 'market',
          positions: [POSITION],
          allocation_by_asset_class: [{ asset_class: 'STK', value: 2000, weight_pct: 100 }],
        }),
      } as Response),
    )
  })

  it('shows the unreconciled warning banner', async () => {
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() =>
      expect(screen.getByText(/positions shown may be unreconciled/i)).toBeInTheDocument()
    )
  })

  it('still shows position data (rows not hidden)', async () => {
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => screen.getByText(/positions shown may be unreconciled/i))
    expect(screen.getByText('AAPL')).toBeInTheDocument()
  })

  it('does NOT show the Reconciled badge', async () => {
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => screen.getByText('AAPL'))
    expect(screen.queryByText(/reconciled ✓/i)).not.toBeInTheDocument()
  })
})

// ── State (c): positions + reconciled ────────────────────────────────────

describe('State (c) — positions + reconciled', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce({ ok: true, json: async () => ({ available: false }) } as Response)
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          reconciled: true, account_id: 'U123', as_of_date: '2026-07-17',
          nav_eur: 2000, nav_basis: 'market',
          positions: [POSITION],
          allocation_by_asset_class: [{ asset_class: 'STK', value: 2000, weight_pct: 100 }],
        }),
      } as Response),
    )
  })

  it('shows the Reconciled badge', async () => {
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() =>
      expect(screen.getByText(/reconciled ✓/i)).toBeInTheDocument()
    )
  })

  it('does NOT show the unreconciled warning banner', async () => {
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => screen.getByText('AAPL'))
    expect(screen.queryByText(/may be unreconciled/i)).not.toBeInTheDocument()
  })

  it('shows position rows', async () => {
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText('AAPL')).toBeInTheDocument())
  })
})

describe('Bundled closed positions', () => {
  it('renders the snapshot from /api/portfolio without a second closed-position request', async () => {
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      const path = String(url)
      if (path.endsWith('/api/portfolio/refresh')) {
        return Promise.resolve(new Response(JSON.stringify({ available: false }), { status: 200 }))
      }
      if (path.endsWith('/api/portfolio/subcategories')) {
        return Promise.resolve(new Response(JSON.stringify({ subcategories: [] }), { status: 200 }))
      }
      if (path.endsWith('/api/portfolio/closed-positions')) {
        return Promise.reject(new Error('legacy closed endpoint should not be requested'))
      }
      if (path.endsWith('/api/portfolio')) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              reconciled: true,
              account_id: 'U123',
              positions: [POSITION],
              allocation_by_asset_class: [],
                closed_history: {
                matching_rule: 'FIFO',
                view: 'management',
                closed_positions: [],
                unmatched_count: 0,
                available: true,
                reason: null,
              },
            }),
            { status: 200 },
          ),
        )
      }
      return Promise.reject(new Error(`Unhandled fetch: ${url}`))
    })
    vi.stubGlobal('fetch', fetchMock)

    render(<PortfolioPage />, { wrapper: Wrapper })
    fireEvent.click(await screen.findByTestId('tab-closed'))

    expect(await screen.findByText('No closed positions found.')).toBeInTheDocument()
    expect(
      fetchMock.mock.calls.some(([url]) => String(url).endsWith('/api/portfolio/closed-positions')),
    ).toBe(false)
  })
})
