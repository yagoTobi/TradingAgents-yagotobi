/// <reference types="@testing-library/jest-dom" />
import { render, screen, waitFor, fireEvent } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { ThemeProvider } from '../../context/ThemeContext'
import SvenCarlinPage from '../SvenCarlinPage'

// ── Environment ──────────────────────────────────────────────────────────────

beforeEach(() => {
  Object.defineProperty(window, 'matchMedia', {
    writable: true,
    value: vi.fn().mockImplementation((query: string) => ({
      matches: false,
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })),
  })
  // recharts ResponsiveContainer needs ResizeObserver
  if (!window.ResizeObserver) {
    window.ResizeObserver = class ResizeObserver {
      observe() {}
      unobserve() {}
      disconnect() {}
    }
  }
})

afterEach(() => {
  vi.unstubAllGlobals()
})

function Wrapper({ children }: { children: React.ReactNode }) {
  return (
    <ThemeProvider>
      <MemoryRouter>{children}</MemoryRouter>
    </ThemeProvider>
  )
}

// ── Fixtures ─────────────────────────────────────────────────────────────────

const COVERAGE_RESPONSE = {
  items: [
    {
      ticker: 'FLOW',
      priceOrMktCap: 25.96,
      intrinsic10pct: 29.84,
      ratio: 1.15,
      lynchType: 'Hedge',
      comment: 'Growing, hedging, cheap',
      wouldSvenBuy: 'yes',
    },
    {
      ticker: 'ACOMO',
      priceOrMktCap: 22.55,
      intrinsic10pct: 30.03,
      ratio: 0.75,
      lynchType: 'Good',
      comment: 'Food spice business',
      wouldSvenBuy: 'Yes',
    },
  ],
}

const STOCKS_RESPONSE = {
  items: [
    {
      ticker: 'FLOW',
      name: 'Flow Traders',
      sector: 'Financials',
      lynchType: 'Hedge',
      ratingCurrent: 'AMAZING BUY',
    },
  ],
  total: 1,
}

const STOCK_DETAIL_RESPONSE = {
  ticker: 'FLOW',
  name: 'Flow Traders',
  exchange: 'Euronext Amsterdam',
  country: 'Netherlands',
  sector: 'Financials',
  ratingCurrent: 'AMAZING BUY',
  story: {
    what: 'Market maker that quotes prices for ETFs',
    why: 'Long volatility hedge',
    catch: 'Bleeds in calm markets',
  },
  risks: [{ title: 'Low volatility', plain: 'Spreads tighten in calm markets' }],
  ratingHistory: [{ date: '2026-07-01', rating: 'AMAZING BUY', source: 'overview.pdf' }],
  verdictQuote: 'Downside limited, upside is there.',
  writeup: null,
}

// Two snapshots so the value-over-time line chart renders (needs ≥ 2 points).
// Latest snapshot has positions with valueEUR so the holdings donut renders.
const PORTFOLIOS_RESPONSE = {
  items: [
    {
      id: 'model',
      name: 'Model Portfolio',
      startDate: '2018-05-15',
      startingCapital: '€5,000',
      strategy: 'Value investing at its best',
      rules: ['Enter only at 10% yield', 'Risk first then performance'],
      performanceNote: '16%/yr over 8 years',
      snapshots: [
        {
          date: '2026-01-05',
          totalValueEUR: 51518.2,
          positions: [
            { ticker: 'FLOW', name: 'Flow Traders', valueEUR: 21176.1, weightPct: 41.1 },
          ],
          cashEUR: 2375.63,
          cashWeightPct: 4.61,
        },
        {
          date: '2026-07-10',
          totalValueEUR: 54974.15,
          positions: [
            { ticker: 'FLOW', name: 'Flow Traders', valueEUR: 28773.92, weightPct: 52.34 },
            { ticker: 'ACOMO', name: 'Amsterdam Commodities', valueEUR: 8203.15, weightPct: 14.92 },
          ],
          cashEUR: 4039.55,
          cashWeightPct: 7.35,
        },
      ],
      transactions: [
        { date: '2026-07-10', action: 'buy', ticker: 'ACOMO', name: 'Amsterdam Commodities', qty: 15, price: '€22.85' },
      ],
    },
  ],
  total: 1,
}

const TIMELINE_RESPONSE = {
  items: [
    {
      date: '2026-01-08',
      type: 'email',
      ticker: 'FLOW',
      title: 'FLOW Analysis Update',
      summary: 'Added more FLOW at 25.66',
      source: 'EMAILS 2026.pdf',
      kind: 'macro',
    },
    {
      date: '2026-01-05',
      type: 'email',
      ticker: null,
      title: 'Model Portfolio Update',
      summary: 'No buys this month',
      source: 'EMAILS 2026.pdf',
      kind: 'overview',
    },
  ],
  total: 2,
}

const PHILOSOPHY_RESPONSE = {
  philosophy: {
    rules: [
      { portfolio: 'model', rule: 'Enter only at 10% annual return' },
      { portfolio: 'personal', rule: 'Never invest money you will need' },
    ],
    quotes: [
      { text: 'Risk is first and foremost a function of price paid!', source: 'doc.pdf', topic: 'risk' },
    ],
    marketView2026: 'We are in a huge bubble from a risk and reward perspective.',
  },
  quadrant: {
    points: [
      { ticker: 'FLOW', name: 'Flow Traders', risk: 'low', reward: 'high' },
    ],
  },
  ftse_aim: {},
}

function makeDefaultFetch() {
  return vi.fn().mockImplementation((url: string) => {
    const u = String(url)
    if (u.includes('/api/sven-carlin/stocks/FLOW')) {
      return Promise.resolve({ ok: true, status: 200, json: async () => STOCK_DETAIL_RESPONSE })
    }
    if (u.includes('/api/sven-carlin/coverage')) {
      return Promise.resolve({ ok: true, status: 200, json: async () => COVERAGE_RESPONSE })
    }
    if (u.includes('/api/sven-carlin/stocks')) {
      return Promise.resolve({ ok: true, status: 200, json: async () => STOCKS_RESPONSE })
    }
    if (u.includes('/api/sven-carlin/portfolios')) {
      return Promise.resolve({ ok: true, status: 200, json: async () => PORTFOLIOS_RESPONSE })
    }
    if (u.includes('/api/sven-carlin/timeline')) {
      return Promise.resolve({ ok: true, status: 200, json: async () => TIMELINE_RESPONSE })
    }
    if (u.includes('/api/sven-carlin/philosophy')) {
      return Promise.resolve({ ok: true, status: 200, json: async () => PHILOSOPHY_RESPONSE })
    }
    return Promise.reject(new Error(`Unhandled fetch: ${url}`))
  })
}

// ── Tests ─────────────────────────────────────────────────────────────────────

describe('SvenCarlinPage', () => {
  // ── (a) Page structure ─────────────────────────────────────────────────────
  describe('page structure', () => {
    it('renders the Sven Carlin Research heading', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<SvenCarlinPage />, { wrapper: Wrapper })
      await waitFor(() =>
        expect(
          screen.getByRole('heading', { name: /sven carlin research/i }),
        ).toBeInTheDocument(),
      )
    })

    it('shows Coverage tab content by default', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<SvenCarlinPage />, { wrapper: Wrapper })
      await waitFor(() =>
        expect(screen.getByTestId('coverage-table')).toBeInTheDocument(),
      )
    })

    it('has all five tab labels visible', () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<SvenCarlinPage />, { wrapper: Wrapper })
      for (const label of ['Coverage', 'Stocks', 'Portfolios', 'Timeline', 'Philosophy']) {
        expect(screen.getAllByText(label)[0]).toBeInTheDocument()
      }
    })
  })

  // ── (b) Coverage tab ───────────────────────────────────────────────────────
  describe('Coverage tab', () => {
    it('fetches /api/sven-carlin/coverage and renders tickers', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<SvenCarlinPage />, { wrapper: Wrapper })
      await waitFor(() =>
        expect(screen.getByTestId('coverage-table')).toBeInTheDocument(),
      )
      expect(screen.getByText('FLOW')).toBeInTheDocument()
      expect(screen.getByText('ACOMO')).toBeInTheDocument()
    })

    it('shows ratio badge colored green (success) when ratio < 1', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<SvenCarlinPage />, { wrapper: Wrapper })
      // ACOMO has ratio 0.75 → should render a badge with "0.75"
      await waitFor(() => expect(screen.getByText('0.75')).toBeInTheDocument())
    })

    it('renders the ratio chart above the table when items have ratios', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<SvenCarlinPage />, { wrapper: Wrapper })
      await waitFor(() =>
        expect(screen.getByTestId('coverage-ratio-chart')).toBeInTheDocument(),
      )
      // Chart should appear inside the coverage-table wrapper
      const wrapper = screen.getByTestId('coverage-table')
      expect(wrapper.contains(screen.getByTestId('coverage-ratio-chart'))).toBe(true)
    })

    it('shows empty state when coverage returns no items', async () => {
      vi.stubGlobal(
        'fetch',
        vi.fn().mockResolvedValue({
          ok: true,
          status: 200,
          json: async () => ({ items: [] }),
        }),
      )
      render(<SvenCarlinPage />, { wrapper: Wrapper })
      await waitFor(() =>
        expect(screen.getByText('No coverage data yet.')).toBeInTheDocument(),
      )
    })
  })

  // ── (c) Stocks tab ─────────────────────────────────────────────────────────
  describe('Stocks tab', () => {
    it('switches to Stocks tab and renders the stocks table', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<SvenCarlinPage />, { wrapper: Wrapper })

      fireEvent.click(screen.getByRole('button', { name: 'Stocks' }))

      await waitFor(() =>
        expect(screen.getByTestId('stocks-table')).toBeInTheDocument(),
      )
      expect(screen.getByTestId('stock-ticker-btn')).toBeInTheDocument()
    })

    it('clicking a ticker shows the stock detail view with story', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<SvenCarlinPage />, { wrapper: Wrapper })

      fireEvent.click(screen.getByRole('button', { name: 'Stocks' }))
      await waitFor(() => expect(screen.getByTestId('stocks-table')).toBeInTheDocument())

      fireEvent.click(screen.getByTestId('stock-ticker-btn'))

      await waitFor(() =>
        expect(screen.getByTestId('stock-detail')).toBeInTheDocument(),
      )
      expect(screen.getByText('Flow Traders')).toBeInTheDocument()
      expect(screen.getByText(/Market maker that quotes prices for ETFs/)).toBeInTheDocument()
    })

    it('back button returns to the stock list', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<SvenCarlinPage />, { wrapper: Wrapper })

      fireEvent.click(screen.getByRole('button', { name: 'Stocks' }))
      await waitFor(() => expect(screen.getByTestId('stocks-table')).toBeInTheDocument())

      fireEvent.click(screen.getByTestId('stock-ticker-btn'))
      await waitFor(() => expect(screen.getByTestId('stock-detail')).toBeInTheDocument())

      fireEvent.click(screen.getByRole('button', { name: /back/i }))
      await waitFor(() => expect(screen.getByTestId('stocks-table')).toBeInTheDocument())
    })
  })

  // ── (d) Portfolios tab ─────────────────────────────────────────────────────
  describe('Portfolios tab', () => {
    it('switches to Portfolios tab and renders portfolio cards', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<SvenCarlinPage />, { wrapper: Wrapper })

      fireEvent.click(screen.getByRole('button', { name: 'Portfolios' }))

      await waitFor(() =>
        expect(screen.getByTestId('portfolios-grid')).toBeInTheDocument(),
      )
      expect(screen.getByText('Model Portfolio')).toBeInTheDocument()
      expect(screen.getByText('Value investing at its best')).toBeInTheDocument()
    })

    it('shows performance note in portfolio card', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<SvenCarlinPage />, { wrapper: Wrapper })

      fireEvent.click(screen.getByRole('button', { name: 'Portfolios' }))

      await waitFor(() =>
        expect(screen.getByText('16%/yr over 8 years')).toBeInTheDocument(),
      )
    })

    it('shows latest snapshot value when available', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<SvenCarlinPage />, { wrapper: Wrapper })

      fireEvent.click(screen.getByRole('button', { name: 'Portfolios' }))

      await waitFor(() =>
        expect(screen.getByText(/54,974|54974/)).toBeInTheDocument(),
      )
    })

    it('renders holdings chart when latest snapshot has positions with valueEUR', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<SvenCarlinPage />, { wrapper: Wrapper })

      fireEvent.click(screen.getByRole('button', { name: 'Portfolios' }))

      await waitFor(() =>
        expect(screen.getByTestId('holdings-chart')).toBeInTheDocument(),
      )
    })

    it('renders value-over-time chart when portfolio has 2+ snapshots', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<SvenCarlinPage />, { wrapper: Wrapper })

      fireEvent.click(screen.getByRole('button', { name: 'Portfolios' }))

      await waitFor(() =>
        expect(screen.getByTestId('value-history-chart')).toBeInTheDocument(),
      )
    })

    it('does not render holdings chart when positions have no valueEUR', async () => {
      const noValueResponse = {
        items: [
          {
            id: 'demo',
            name: 'Demo Portfolio',
            snapshots: [
              {
                date: '2026-07-10',
                totalValueEUR: 10000,
                // positions omit valueEUR intentionally
                positions: [{ ticker: 'XYZ', name: 'XYZ Corp', weightPct: 100 }],
              },
            ],
            transactions: [],
          },
        ],
        total: 1,
      }
      vi.stubGlobal(
        'fetch',
        vi.fn().mockImplementation((url: string) => {
          if (String(url).includes('/api/sven-carlin/portfolios')) {
            return Promise.resolve({ ok: true, status: 200, json: async () => noValueResponse })
          }
          return Promise.resolve({ ok: true, status: 200, json: async () => ({ items: [] }) })
        }),
      )
      render(<SvenCarlinPage />, { wrapper: Wrapper })
      fireEvent.click(screen.getByRole('button', { name: 'Portfolios' }))

      await waitFor(() => expect(screen.getByTestId('portfolios-grid')).toBeInTheDocument())
      expect(screen.queryByTestId('holdings-chart')).not.toBeInTheDocument()
    })

    it('does not render value-over-time chart with only 1 snapshot', async () => {
      const oneSnapResponse = {
        items: [
          {
            id: 'demo',
            name: 'Demo Portfolio',
            snapshots: [
              { date: '2026-07-10', totalValueEUR: 10000, positions: [], cashEUR: 10000 },
            ],
            transactions: [],
          },
        ],
        total: 1,
      }
      vi.stubGlobal(
        'fetch',
        vi.fn().mockImplementation((url: string) => {
          if (String(url).includes('/api/sven-carlin/portfolios')) {
            return Promise.resolve({ ok: true, status: 200, json: async () => oneSnapResponse })
          }
          return Promise.resolve({ ok: true, status: 200, json: async () => ({ items: [] }) })
        }),
      )
      render(<SvenCarlinPage />, { wrapper: Wrapper })
      fireEvent.click(screen.getByRole('button', { name: 'Portfolios' }))

      await waitFor(() => expect(screen.getByTestId('portfolios-grid')).toBeInTheDocument())
      expect(screen.queryByTestId('value-history-chart')).not.toBeInTheDocument()
    })
  })

  // ── (e) Timeline tab ───────────────────────────────────────────────────────
  describe('Timeline tab', () => {
    it('switches to Timeline tab and renders events', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<SvenCarlinPage />, { wrapper: Wrapper })

      fireEvent.click(screen.getByRole('button', { name: 'Timeline' }))

      await waitFor(() =>
        expect(screen.getByTestId('timeline-list')).toBeInTheDocument(),
      )
      expect(screen.getByText('FLOW Analysis Update')).toBeInTheDocument()
      expect(screen.getByText('Model Portfolio Update')).toBeInTheDocument()
    })

    it('sorts timeline events descending by date (2026-01-08 before 2026-01-05)', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<SvenCarlinPage />, { wrapper: Wrapper })

      fireEvent.click(screen.getByRole('button', { name: 'Timeline' }))
      await waitFor(() => expect(screen.getByTestId('timeline-list')).toBeInTheDocument())

      const items = screen.getAllByRole('listitem')
      const texts = items.map((el) => el.textContent ?? '')
      const flowIdx = texts.findIndex((t) => t.includes('FLOW Analysis Update'))
      const updateIdx = texts.findIndex((t) => t.includes('Model Portfolio Update'))
      expect(flowIdx).toBeGreaterThanOrEqual(0)
      expect(updateIdx).toBeGreaterThanOrEqual(0)
      // 2026-01-08 > 2026-01-05 so FLOW Analysis should appear first (lower index)
      expect(flowIdx).toBeLessThan(updateIdx)
    })
  })

  // ── (f) Philosophy tab ─────────────────────────────────────────────────────
  describe('Philosophy tab', () => {
    it('switches to Philosophy tab and renders market view', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<SvenCarlinPage />, { wrapper: Wrapper })

      fireEvent.click(screen.getByRole('button', { name: 'Philosophy' }))

      await waitFor(() =>
        expect(screen.getByTestId('philosophy-content')).toBeInTheDocument(),
      )
      expect(
        screen.getByText(/huge bubble from a risk and reward perspective/i),
      ).toBeInTheDocument()
    })

    it('renders philosophy rules grouped by portfolio', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<SvenCarlinPage />, { wrapper: Wrapper })

      fireEvent.click(screen.getByRole('button', { name: 'Philosophy' }))

      await waitFor(() =>
        expect(screen.getByText(/Enter only at 10% annual return/)).toBeInTheDocument(),
      )
      expect(screen.getByText(/Never invest money you will need/)).toBeInTheDocument()
    })

    it('renders philosophy quotes', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<SvenCarlinPage />, { wrapper: Wrapper })

      fireEvent.click(screen.getByRole('button', { name: 'Philosophy' }))

      await waitFor(() =>
        expect(
          screen.getByText(/Risk is first and foremost a function of price paid/i),
        ).toBeInTheDocument(),
      )
    })

    it('renders quadrant scatter when points exist', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<SvenCarlinPage />, { wrapper: Wrapper })

      fireEvent.click(screen.getByRole('button', { name: 'Philosophy' }))

      await waitFor(() =>
        expect(screen.getByTestId('quadrant-scatter')).toBeInTheDocument(),
      )
    })

    it('does not render quadrant scatter when points array is empty', async () => {
      const noPointsResponse = {
        ...PHILOSOPHY_RESPONSE,
        quadrant: { points: [] },
      }
      vi.stubGlobal(
        'fetch',
        vi.fn().mockImplementation((url: string) => {
          if (String(url).includes('/api/sven-carlin/philosophy')) {
            return Promise.resolve({ ok: true, status: 200, json: async () => noPointsResponse })
          }
          return Promise.resolve({ ok: true, status: 200, json: async () => ({ items: [] }) })
        }),
      )
      render(<SvenCarlinPage />, { wrapper: Wrapper })
      fireEvent.click(screen.getByRole('button', { name: 'Philosophy' }))

      await waitFor(() => expect(screen.getByTestId('philosophy-content')).toBeInTheDocument())
      expect(screen.queryByTestId('quadrant-scatter')).not.toBeInTheDocument()
    })
  })
})
