/// <reference types="@testing-library/jest-dom" />
import { render, screen, waitFor, fireEvent } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { ThemeProvider } from '../../context/ThemeContext'
import SvenCarlinPage from '../SvenCarlinPage'

// ── Mocks ─────────────────────────────────────────────────────────────────────

vi.mock('recharts', () => ({
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => <>{children}</>,
  LineChart: ({ children }: { children: React.ReactNode }) => (
    <svg data-testid="line-chart">{children}</svg>
  ),
  Line: () => null,
  XAxis: () => null,
  YAxis: () => null,
  Tooltip: () => null,
}))

vi.mock('../../components/common/MarkdownRenderer', () => ({
  default: ({ content }: { content: string }) => (
    <div data-testid="markdown-content">{content}</div>
  ),
}))

// ── Environment ───────────────────────────────────────────────────────────────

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

// ── Fixtures ──────────────────────────────────────────────────────────────────

const COVERAGE_FIXTURE = {
  items: [
    {
      ticker: 'MELI',
      priceOrMktCap: 2000,
      ratio: 0.5,
      intrinsic10pct: 4000,
      lynchType: 'Fast Grower',
      wouldSvenBuy: 'Yes',
      comment: 'LatAm e-commerce leader',
    },
  ],
}

const STOCKS_FIXTURE = {
  items: [
    { ticker: 'MELI', name: 'MercadoLibre, Inc.', lynchType: 'Fast Grower', ratingCurrent: 'Buy' },
    { ticker: 'RHIM', name: 'RHI Magnesita N.V.', lynchType: 'Cyclical' },
  ],
  total: 2,
}

const STOCK_DETAIL_FIXTURE = {
  ticker: 'MELI',
  name: 'MercadoLibre, Inc.',
  lynchType: 'Fast Grower',
  ratingCurrent: 'Buy',
  exchange: 'NASDAQ',
  country: 'US',
  story: {
    what: 'LatAm ecommerce champion',
    why: 'Network effects',
    catch: 'Competition risk',
  },
  verdictQuote: 'Best company in LatAm.',
  risks: ['Regulatory risk', 'Currency risk'],
  ratingHistory: [{ date: '2026-03-25', rating: 'Buy', source: 'analysis' }],
  writeup: {
    frontmatter: { title: 'MercadoLibre', analysisDate: '2026-03-25' },
    body: '## The Business\n\nLatAm e-commerce leader.',
  },
}

const PORTFOLIOS_FIXTURE = {
  items: [
    {
      id: 'model',
      name: 'Model Portfolio',
      strategy: 'Long-term value investing',
      rules: ['Buy undervalued companies', 'Hold for 5+ years'],
      performanceNote: 'Up 12% YTD',
      startDate: '2024-01-01',
    },
  ],
  total: 1,
}

const TIMELINE_FIXTURE = {
  items: [
    // ascending order from backend — component should sort desc
    { date: '2026-01-05', ticker: null, title: 'Model Portfolio Update', kind: 'portfolio' },
    { date: '2026-01-08', ticker: 'MELI', title: 'MercadoLibre note', kind: 'research' },
  ],
  total: 2,
}

const PHILOSOPHY_FIXTURE = {
  philosophy: {
    summary: 'Buy value.',
    rules: ['Only invest in what you understand', 'Buy with margin of safety'],
    quotes: [
      'The stock market is a device to transfer money from the impatient to the patient.',
    ],
    marketView2026: 'Cautiously optimistic.',
  },
  quadrant: {
    asOf: '2026-07',
    points: [{ ticker: 'MELI', name: 'MercadoLibre', risk: 'Low', reward: 'High' }],
    note: 'Based on Sven analysis.',
  },
  ftse_aim: { notes: [] },
}

// ── Fetch mock ────────────────────────────────────────────────────────────────

function makeDefaultFetch() {
  return vi.fn().mockImplementation((url: string) => {
    const u = String(url)
    // Specific stock detail — check before generic /stocks
    if (/\/api\/sven-carlin\/stocks\/[A-Z]+/.test(u)) {
      return Promise.resolve({ ok: true, status: 200, json: async () => STOCK_DETAIL_FIXTURE })
    }
    if (u.includes('/api/sven-carlin/stocks')) {
      return Promise.resolve({ ok: true, status: 200, json: async () => STOCKS_FIXTURE })
    }
    if (u.includes('/api/sven-carlin/coverage')) {
      return Promise.resolve({ ok: true, status: 200, json: async () => COVERAGE_FIXTURE })
    }
    if (u.includes('/api/sven-carlin/portfolios')) {
      return Promise.resolve({ ok: true, status: 200, json: async () => PORTFOLIOS_FIXTURE })
    }
    if (u.includes('/api/sven-carlin/timeline')) {
      return Promise.resolve({ ok: true, status: 200, json: async () => TIMELINE_FIXTURE })
    }
    if (u.includes('/api/sven-carlin/philosophy')) {
      return Promise.resolve({ ok: true, status: 200, json: async () => PHILOSOPHY_FIXTURE })
    }
    return Promise.reject(new Error(`Unhandled fetch: ${u}`))
  })
}

// ── Helpers ───────────────────────────────────────────────────────────────────

/** Click a tab by its data-tab-value attribute (avoids the aria-hidden duplicate label issue). */
const clickTab = (value: string): void => {
  const btn = document.querySelector(`[data-tab-value="${value}"]`) as HTMLElement | null
  if (!btn) throw new Error(`No tab button found with data-tab-value="${value}"`)
  fireEvent.click(btn)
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

    it('renders all five tab buttons', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<SvenCarlinPage />, { wrapper: Wrapper })
      await waitFor(() =>
        expect(screen.getByTestId('sven-carlin-page')).toBeInTheDocument(),
      )
      expect(document.querySelector('[data-tab-value="coverage"]')).not.toBeNull()
      expect(document.querySelector('[data-tab-value="stocks"]')).not.toBeNull()
      expect(document.querySelector('[data-tab-value="portfolios"]')).not.toBeNull()
      expect(document.querySelector('[data-tab-value="timeline"]')).not.toBeNull()
      expect(document.querySelector('[data-tab-value="philosophy"]')).not.toBeNull()
    })

    it('shows Coverage tab content by default', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<SvenCarlinPage />, { wrapper: Wrapper })
      await waitFor(() =>
        expect(screen.getByTestId('tab-coverage')).toBeInTheDocument(),
      )
      // Other tabs not yet activated (not mounted)
      expect(screen.queryByTestId('tab-stocks')).not.toBeInTheDocument()
    })
  })

  // ── (b) Coverage tab ───────────────────────────────────────────────────────
  describe('Coverage tab', () => {
    it('shows spinner while loading', () => {
      // Don't resolve the fetch — keep it pending
      vi.stubGlobal(
        'fetch',
        vi.fn().mockReturnValue(new Promise(() => {})),
      )
      render(<SvenCarlinPage />, { wrapper: Wrapper })
      expect(screen.getByTestId('coverage-loading')).toBeInTheDocument()
    })

    it('renders coverage table with ticker and ratio data', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<SvenCarlinPage />, { wrapper: Wrapper })
      await waitFor(() =>
        expect(screen.getByTestId('coverage-table')).toBeInTheDocument(),
      )
      expect(screen.getByText('MELI')).toBeInTheDocument()
      // ratio 0.5 renders a "0.50" Badge
      expect(screen.getByText('0.50')).toBeInTheDocument()
    })

    it('shows empty state when no coverage items', async () => {
      vi.stubGlobal(
        'fetch',
        vi.fn().mockImplementation((url: string) => {
          if (String(url).includes('/api/sven-carlin/coverage'))
            return Promise.resolve({ ok: true, status: 200, json: async () => ({ items: [] }) })
          return Promise.reject(new Error('Unhandled'))
        }),
      )
      render(<SvenCarlinPage />, { wrapper: Wrapper })
      await waitFor(() =>
        expect(screen.getByTestId('coverage-empty')).toBeInTheDocument(),
      )
    })

    it('shows error banner when coverage fetch fails', async () => {
      vi.stubGlobal(
        'fetch',
        vi.fn().mockImplementation((url: string) => {
          if (String(url).includes('/api/sven-carlin/coverage'))
            return Promise.resolve({ ok: false, status: 500, json: async () => ({}) })
          return Promise.reject(new Error('Unhandled'))
        }),
      )
      render(<SvenCarlinPage />, { wrapper: Wrapper })
      await waitFor(() =>
        expect(screen.getByTestId('coverage-error')).toBeInTheDocument(),
      )
    })
  })

  // ── (c) Stocks tab ─────────────────────────────────────────────────────────
  describe('Stocks tab', () => {
    it('lazy-loads stocks when Stocks tab first activated', async () => {
      const mockFetch = makeDefaultFetch()
      vi.stubGlobal('fetch', mockFetch)
      render(<SvenCarlinPage />, { wrapper: Wrapper })

      // Coverage loads first
      await waitFor(() => expect(screen.getByTestId('coverage-table')).toBeInTheDocument())

      // Stocks endpoint NOT called yet
      const stocksCalls = mockFetch.mock.calls.filter((c: unknown[]) =>
        String(c[0]).includes('/api/sven-carlin/stocks'),
      )
      expect(stocksCalls).toHaveLength(0)

      clickTab('stocks')
      await waitFor(() => expect(screen.getByTestId('stocks-table')).toBeInTheDocument())

      const stocksCallsAfter = mockFetch.mock.calls.filter((c: unknown[]) =>
        String(c[0]).includes('/api/sven-carlin/stocks'),
      )
      expect(stocksCallsAfter.length).toBeGreaterThanOrEqual(1)
    })

    it('renders stock names and lynch type badges', async () => {
      const mockFetch = makeDefaultFetch()
      vi.stubGlobal('fetch', mockFetch)
      render(<SvenCarlinPage />, { wrapper: Wrapper })
      await waitFor(() => expect(screen.getByTestId('coverage-table')).toBeInTheDocument())

      clickTab('stocks')
      await waitFor(() => expect(screen.getByTestId('stocks-table')).toBeInTheDocument())

      expect(screen.getByText('MercadoLibre, Inc.')).toBeInTheDocument()
      expect(screen.getByText('RHI Magnesita N.V.')).toBeInTheDocument()
    })

    it('shows stock detail panel when ticker button clicked', async () => {
      const mockFetch = makeDefaultFetch()
      vi.stubGlobal('fetch', mockFetch)
      render(<SvenCarlinPage />, { wrapper: Wrapper })
      await waitFor(() => expect(screen.getByTestId('coverage-table')).toBeInTheDocument())

      clickTab('stocks')
      await waitFor(() => expect(screen.getByTestId('stocks-table')).toBeInTheDocument())

      const tickerBtns = screen.getAllByTestId('stock-ticker-btn')
      fireEvent.click(tickerBtns[0])

      await waitFor(() =>
        expect(screen.getByTestId('stock-detail-panel')).toBeInTheDocument(),
      )
      expect(screen.getByText('LatAm ecommerce champion')).toBeInTheDocument()
    })

    it('closes stock detail panel on Close button click', async () => {
      const mockFetch = makeDefaultFetch()
      vi.stubGlobal('fetch', mockFetch)
      render(<SvenCarlinPage />, { wrapper: Wrapper })
      await waitFor(() => expect(screen.getByTestId('coverage-table')).toBeInTheDocument())

      clickTab('stocks')
      await waitFor(() => expect(screen.getByTestId('stocks-table')).toBeInTheDocument())

      fireEvent.click(screen.getAllByTestId('stock-ticker-btn')[0])
      await waitFor(() =>
        expect(screen.getByTestId('stock-detail-panel')).toBeInTheDocument(),
      )

      fireEvent.click(screen.getByTestId('stock-detail-close'))
      expect(screen.queryByTestId('stock-detail-panel')).not.toBeInTheDocument()
    })

    it('renders writeup markdown in detail panel', async () => {
      const mockFetch = makeDefaultFetch()
      vi.stubGlobal('fetch', mockFetch)
      render(<SvenCarlinPage />, { wrapper: Wrapper })
      await waitFor(() => expect(screen.getByTestId('coverage-table')).toBeInTheDocument())

      clickTab('stocks')
      await waitFor(() => expect(screen.getByTestId('stocks-table')).toBeInTheDocument())

      fireEvent.click(screen.getAllByTestId('stock-ticker-btn')[0])
      await waitFor(() => expect(screen.getByTestId('stock-writeup')).toBeInTheDocument())
      expect(screen.getByTestId('markdown-content')).toBeInTheDocument()
    })
  })

  describe('Portfolios tab', () => {
    it('renders portfolio card with name, strategy, and rules', async () => {
      const mockFetch = makeDefaultFetch()
      vi.stubGlobal('fetch', mockFetch)
      render(<SvenCarlinPage />, { wrapper: Wrapper })
      await waitFor(() => expect(screen.getByTestId('coverage-table')).toBeInTheDocument())

      clickTab('portfolios')
      await waitFor(() => expect(screen.getByTestId('portfolios-tab')).toBeInTheDocument())

      expect(screen.getByText('Model Portfolio')).toBeInTheDocument()
      expect(screen.getByText('Long-term value investing')).toBeInTheDocument()
      expect(screen.getByText('Buy undervalued companies')).toBeInTheDocument()
      expect(screen.getByText('Hold for 5+ years')).toBeInTheDocument()
    })

    it('renders portfolio card element', async () => {
      const mockFetch = makeDefaultFetch()
      vi.stubGlobal('fetch', mockFetch)
      render(<SvenCarlinPage />, { wrapper: Wrapper })
      await waitFor(() => expect(screen.getByTestId('coverage-table')).toBeInTheDocument())

      clickTab('portfolios')
      await waitFor(() => expect(screen.getByTestId('portfolio-card')).toBeInTheDocument())
    })
  })

  describe('Timeline tab', () => {
    it('renders timeline events sorted descending by date', async () => {
      const mockFetch = makeDefaultFetch()
      vi.stubGlobal('fetch', mockFetch)
      render(<SvenCarlinPage />, { wrapper: Wrapper })
      await waitFor(() => expect(screen.getByTestId('coverage-table')).toBeInTheDocument())

      clickTab('timeline')
      await waitFor(() => expect(screen.getByTestId('timeline-table')).toBeInTheDocument())

      expect(screen.getByText('MercadoLibre note')).toBeInTheDocument()
      expect(screen.getByText('Model Portfolio Update')).toBeInTheDocument()

      const allText = screen.getByTestId('timeline-table').textContent ?? ''
      expect(allText.indexOf('2026-01-08')).toBeLessThan(allText.indexOf('2026-01-05'))
    })

    it('shows ticker filter form', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<SvenCarlinPage />, { wrapper: Wrapper })
      await waitFor(() => expect(screen.getByTestId('coverage-table')).toBeInTheDocument())

      clickTab('timeline')
      await waitFor(() => expect(screen.getByTestId('timeline-tab')).toBeInTheDocument())

      expect(screen.getByTestId('timeline-ticker-input')).toBeInTheDocument()
    })

    it('passes ticker param when filter is submitted', async () => {
      const mockFetch = makeDefaultFetch()
      vi.stubGlobal('fetch', mockFetch)
      render(<SvenCarlinPage />, { wrapper: Wrapper })
      await waitFor(() => expect(screen.getByTestId('coverage-table')).toBeInTheDocument())

      clickTab('timeline')
      await waitFor(() => expect(screen.getByTestId('timeline-table')).toBeInTheDocument())

      const input = screen.getByTestId('timeline-ticker-input')
      fireEvent.change(input, { target: { value: 'meli' } })
      fireEvent.click(screen.getByTestId('timeline-filter-btn'))

      await waitFor(() => {
        const calls = mockFetch.mock.calls.map((c: unknown[]) => String(c[0]))
        expect(calls.some((u) => u.includes('ticker=MELI'))).toBe(true)
      })
    })
  })

  describe('Philosophy tab', () => {
    it('renders philosophy summary, rules, and quotes', async () => {
      const mockFetch = makeDefaultFetch()
      vi.stubGlobal('fetch', mockFetch)
      render(<SvenCarlinPage />, { wrapper: Wrapper })
      await waitFor(() => expect(screen.getByTestId('coverage-table')).toBeInTheDocument())

      clickTab('philosophy')
      await waitFor(() => expect(screen.getByTestId('philosophy-tab')).toBeInTheDocument())

      expect(screen.getByText('Buy value.')).toBeInTheDocument()
      expect(screen.getByText('Only invest in what you understand')).toBeInTheDocument()
      expect(
        screen.getByText(
          'The stock market is a device to transfer money from the impatient to the patient.',
        ),
      ).toBeInTheDocument()
    })

    it('renders quadrant points in a table', async () => {
      const mockFetch = makeDefaultFetch()
      vi.stubGlobal('fetch', mockFetch)
      render(<SvenCarlinPage />, { wrapper: Wrapper })
      await waitFor(() => expect(screen.getByTestId('coverage-table')).toBeInTheDocument())

      clickTab('philosophy')
      await waitFor(() => expect(screen.getByTestId('quadrant-table')).toBeInTheDocument())
    })
  })

  describe('lazy loading', () => {
    it('does not fetch portfolios/timeline/philosophy on mount', async () => {
      const mockFetch = makeDefaultFetch()
      vi.stubGlobal('fetch', mockFetch)
      render(<SvenCarlinPage />, { wrapper: Wrapper })
      await waitFor(() => expect(screen.getByTestId('coverage-table')).toBeInTheDocument())

      const urls = mockFetch.mock.calls.map((c: unknown[]) => String(c[0]))
      expect(urls.some((u) => u.includes('/api/sven-carlin/portfolios'))).toBe(false)
      expect(urls.some((u) => u.includes('/api/sven-carlin/timeline'))).toBe(false)
      expect(urls.some((u) => u.includes('/api/sven-carlin/philosophy'))).toBe(false)
    })

    it('keeps already-loaded tab content mounted when switching away', async () => {
      const mockFetch = makeDefaultFetch()
      vi.stubGlobal('fetch', mockFetch)
      render(<SvenCarlinPage />, { wrapper: Wrapper })
      await waitFor(() => expect(screen.getByTestId('coverage-table')).toBeInTheDocument())

      clickTab('stocks')
      await waitFor(() => expect(screen.getByTestId('stocks-table')).toBeInTheDocument())

      clickTab('coverage')
      expect(screen.getByTestId('tab-coverage')).toBeInTheDocument()
      expect(screen.getByTestId('tab-stocks')).toBeInTheDocument()
    })
  })
})
