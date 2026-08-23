/// <reference types="@testing-library/jest-dom" />
import { render, screen, waitFor, fireEvent } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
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

function LocationProbe() {
  const location = useLocation()
  return (
    <output data-testid="route-location">
      {location.pathname}
      {location.search}
    </output>
  )
}

// ── Fixtures ─────────────────────────────────────────────────────────────────

const COVERAGE_RESPONSE = {
  items: [
    {
      ticker: 'FLOW',
      stockKey: 'FLOW',
      sleeveSignal: 'eligible',
      priceOrMktCap: 25.96,
      intrinsic10pct: 29.84,
      ratio: 1.15,
      lynchType: 'Hedge',
      comment: 'Growing, hedging, cheap',
      wouldSvenBuy: 'yes',
      ratingAug: 'AMAZING BUY — strong results despite lower volatility',
    },
    {
      ticker: 'ACOMO',
      stockKey: 'ACOMO',
      sleeveSignal: 'eligible',
      priceOrMktCap: 22.55,
      intrinsic10pct: 30.03,
      ratio: 1.33,
      lynchType: 'Good',
      comment: 'Food spice business',
      wouldSvenBuy: 'Yes',
      ratingAug: 'GREAT BUY — defensive dividend growth at a low valuation',
    },
  ],
}

const STOCKS_RESPONSE = {
  items: [
    {
      detailKey: 'FLOW',
      ticker: 'FLOW',
      name: 'Flow Traders',
      sector: 'Financials',
      lynchType: 'Hedge',
      ratingCurrent: 'AMAZING BUY — strong results despite lower volatility',
      story: {
        why: 'Long volatility can produce exceptional earnings when markets become stressed.',
        catch: 'Calm markets compress spreads and can leave earnings subdued for years.',
      },
      risks: [
        { title: 'Low volatility', plain: 'Spreads tighten in calm markets.' },
      ],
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
  lynchType: 'Hedge',
  ratingCurrent: 'AMAZING BUY',
  keyStats: {
    pe: 8.7,
    marketCap: '€1.12B',
    fcfYieldPct: 11.4,
  },
  story: {
    what: 'Market maker that quotes prices for ETFs',
    why: 'Long volatility hedge',
    catch: 'Bleeds in calm markets',
  },
  risks: [{ title: 'Low volatility', plain: 'Spreads tighten in calm markets' }],
  ratingHistory: [
    { date: '2026-07-01', rating: 'AMAZING BUY', source: 'overview.pdf' },
    { date: '2026-08-18', rating: 'AMAZING BUY — results update', source: 'results.pdf' },
  ],
  verdictQuote: 'Downside limited, upside is there.',
  writeup: {
    body: `## The Business

Flow provides liquidity across global markets.

## The Thesis

Volatility creates unusually attractive trading conditions.

## The Numbers

The source note values the company using scenarios.

## Risks

Extended calm markets can suppress earnings.

## Sven's Verdict

> Downside limited, upside is there.`,
  },
}

const SPARSE_STOCK_DETAIL_RESPONSE = {
  ticker: '0941.HK',
  name: 'China Mobile Limited',
  exchange: 'Hong Kong',
  country: 'China',
  sector: 'Telecom',
  lynchType: 'Div growth',
  ratingCurrent: 'Stable dividend buy',
  keyStats: {
    pe: 11.2,
    divYieldPct: 7.86,
    marketCap: 'HKD 1.68T',
  },
  story: {
    what: 'A scaled telecom network with recurring subscriber revenue.',
    why: 'A high dividend yield plus measured earnings growth.',
    catch: 'Sanctions and state influence can constrain the investment case.',
  },
  risks: [
    {
      title: 'Policy and sanctions',
      plain: 'External restrictions can reduce the available investor base.',
    },
  ],
  ratingHistory: [],
  verdictQuote: 'A stable dividend holding, sized with the geopolitical risk in mind.',
  writeup: {
    body: `## The Business

China Mobile operates the largest mobile network in China.

## The Thesis

The case rests on durable cash generation and dividends.

## The Numbers

This note uses earnings and yield rather than a formal intrinsic-value estimate.

## Risks

The geopolitical discount may persist.

## Sven's Verdict

Treat it as a diversified dividend position.`,
  },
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
    {
      id: 'personal',
      name: 'Personal Portfolio',
      startDate: '2023-01-23',
      strategy: 'Concentrated personal capital',
      performanceNote: '100% FLOW at the latest snapshot',
      rules: ['Add over time', 'Never invest money you will need'],
      snapshots: [
        {
          date: '2026-06-10',
          totalValueEUR: 99332.8,
          positions: [
            { ticker: 'FLOW', name: 'Flow Traders', valueEUR: 99332.8, weightPct: 100 },
          ],
          cashEUR: 0,
          cashWeightPct: 0,
        },
      ],
      transactions: [],
    },
  ],
  total: 2,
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
      {
        ticker: 'FLOW',
        stockKey: 'FLOW',
        name: 'Flow Traders',
        risk: 'low',
        reward: 'high',
      },
    ],
  },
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

function renderSvenPage(
  fetchMock = makeDefaultFetch(),
  initialEntry = '/sven-carlin/research',
) {
  vi.stubGlobal('fetch', fetchMock)
  return render(
    <ThemeProvider>
      <MemoryRouter initialEntries={[initialEntry]}>
        <LocationProbe />
        <Routes>
          <Route path="/sven-carlin/*" element={<SvenCarlinPage />} />
        </Routes>
      </MemoryRouter>
    </ThemeProvider>,
  )
}

// ── Tests ─────────────────────────────────────────────────────────────────────

describe('SvenCarlinPage', () => {
  // ── (a) Page structure ─────────────────────────────────────────────────────
  describe('page structure', () => {
    it('renders the Sven Carlin Research heading', async () => {
      renderSvenPage()
      await waitFor(() =>
        expect(
          screen.getByRole('heading', { name: /sven carlin research/i }),
        ).toBeInTheDocument(),
      )
    })

    it('shows the integrated Research index by default', async () => {
      renderSvenPage()
      await waitFor(() =>
        expect(screen.getByTestId('research-index')).toBeInTheDocument(),
      )
      expect(screen.getByTestId('route-location')).toHaveTextContent(
        '/sven-carlin/research',
      )
    })

    it('redirects the bare Sven workspace URL to the Research index', async () => {
      renderSvenPage(makeDefaultFetch(), '/sven-carlin')

      await waitFor(() =>
        expect(screen.getByTestId('research-index')).toBeInTheDocument(),
      )
      expect(screen.getByTestId('route-location')).toHaveTextContent(
        '/sven-carlin/research',
      )
    })

    it('has four story-oriented tab labels and no duplicate Stocks tab', () => {
      renderSvenPage()
      for (const label of ['Research', 'Portfolios', 'Timeline', 'Philosophy']) {
        expect(screen.getAllByText(label)[0]).toBeInTheDocument()
      }
      expect(screen.queryByRole('button', { name: 'Coverage' })).not.toBeInTheDocument()
      expect(screen.queryByRole('button', { name: 'Stocks' })).not.toBeInTheDocument()
    })

    it('uses the app shell as the only vertical scroll owner and fills the available width', () => {
      renderSvenPage()

      const page = screen.getByTestId('sven-carlin-page')
      const content = screen.getByTestId('sven-carlin-content')

      expect(page).toHaveClass('min-h-full')
      expect(page).not.toHaveClass('h-full')
      expect(content).toHaveClass('w-full')
      expect(content).not.toHaveClass('overflow-auto')
      expect(content).not.toHaveStyle({ maxWidth: '1100px' })
    })
  })

  // ── (b) Integrated Research tab ────────────────────────────────────────────
  describe('Research tab', () => {
    it('combines valuation coverage and stock notes into one index', async () => {
      renderSvenPage()
      await waitFor(() =>
        expect(screen.getByTestId('research-index')).toBeInTheDocument(),
      )
      expect(screen.getAllByText('FLOW').length).toBeGreaterThan(0)
      expect(screen.getByText('ACOMO')).toBeInTheDocument()
      expect(screen.getAllByText('Flow Traders').length).toBeGreaterThan(0)
      expect(screen.getByText('Growing, hedging, cheap')).toBeInTheDocument()
    })

    it('starts with the actionable sleeve queue without an introductory mandate block', async () => {
      const fetchMock = makeDefaultFetch()
      renderSvenPage(fetchMock)

      await waitFor(() =>
        expect(screen.getByTestId('sleeve-queue-summary')).toBeInTheDocument(),
      )
      expect(screen.queryByRole('heading', { name: 'Research index' })).not.toBeInTheDocument()
      expect(screen.queryByRole('heading', { name: 'Value Investing sleeve' })).not.toBeInTheDocument()
      expect(screen.queryByTestId('value-sleeve-mandate')).not.toBeInTheDocument()
      expect(
        fetchMock.mock.calls.some(([url]) => String(url).includes('/api/portfolio')),
      ).toBe(false)
    })

    it('keeps filters, both research charts, and the table in one workspace', async () => {
      renderSvenPage()

      await waitFor(() =>
        expect(screen.getByTestId('coverage-ratio-chart')).toBeInTheDocument(),
      )
      const workspace = screen.getByTestId('research-workspace')
      expect(workspace).toContainElement(screen.getByLabelText('Search research'))
      expect(workspace).toContainElement(screen.getByTestId('coverage-ratio-chart'))
      expect(workspace).toContainElement(screen.getByTestId('quadrant-scatter'))
      expect(workspace).toContainElement(screen.getByTestId('research-table-results'))
      const chartGrid = screen.getByTestId('research-chart-grid')
      expect(chartGrid).toHaveClass('grid-cols-1', 'xl:grid-cols-2')
      expect(chartGrid).toContainElement(screen.getByTestId('coverage-ratio-chart'))
      expect(chartGrid).toContainElement(screen.getByTestId('quadrant-scatter'))
      expect(screen.getByTestId('coverage-ratio-chart')).toHaveClass(
        'flex',
        'min-h-[22rem]',
        'flex-1',
        'flex-col',
      )
      expect(screen.getByTestId('coverage-ratio-chart')).toHaveAttribute(
        'data-chart-row-count',
        '2',
      )
      expect(screen.getByTestId('coverage-ratio-plot')).toHaveClass(
        'min-h-[18rem]',
        'flex-1',
      )
      const orderedFilters = [
        screen.getByLabelText('Search research'),
        screen.getByLabelText('Sleeve state'),
        screen.getByLabelText('Valuation slice'),
        screen.getByLabelText('Business type'),
      ]
      for (let index = 0; index < orderedFilters.length - 1; index += 1) {
        expect(
          orderedFilters[index].compareDocumentPosition(orderedFilters[index + 1]) &
            Node.DOCUMENT_POSITION_FOLLOWING,
        ).toBeTruthy()
      }
      expect(screen.getByRole('heading', { name: 'Valuation map' })).toBeInTheDocument()
      expect(screen.getByRole('heading', { name: 'Risk / reward map' })).toBeInTheDocument()
      expect(screen.getByText(/intrinsic \/ source price/i)).toBeInTheDocument()
      expect(
        screen.queryByText(/approximate quadrant for the filtered research names/i),
      ).not.toBeInTheDocument()
    })

    it('explains the trade-off zones and each stock position without redundant helper copy', async () => {
      renderSvenPage()

      await waitFor(() => expect(screen.getByTestId('quadrant-matrix')).toBeInTheDocument())

      expect(screen.queryByText(/Risk and uncertainty increase/i)).not.toBeInTheDocument()
      expect(screen.queryByText(/Potential reward increases/i)).not.toBeInTheDocument()
      for (const zone of ['Weak trade-off', 'Speculative', 'Defensive', 'Golden quadrant']) {
        expect(screen.getAllByText(new RegExp(zone)).length).toBeGreaterThan(0)
      }
      const goldenQuadrant = screen.getByTestId('golden-quadrant')
      expect(goldenQuadrant).toHaveAttribute(
        'data-golden-quadrant',
        'true',
      )
      expect(goldenQuadrant.style.boxShadow).toBe('')
      expect(screen.queryByText('★ Golden quadrant')).not.toBeInTheDocument()

      expect(screen.getByTestId('quadrant-matrix')).toHaveClass(
        'grid',
        'grid-cols-3',
        'grid-rows-3',
        'min-h-72',
      )
      expect(screen.getByTestId('quadrant-point-FLOW')).toHaveAccessibleName(
        'Open FLOW research: Lower risk, Higher reward',
      )
      expect(screen.getByTestId('quadrant-point-FLOW')).toHaveAttribute(
        'data-research-linked',
        'true',
      )
      const explanation = screen.getByTestId('quadrant-explanation-FLOW')
      expect(explanation).toHaveTextContent(
        'Reward case: Long volatility can produce exceptional earnings when markets become stressed.',
      )
      expect(explanation).toHaveTextContent(
        'Risk case: Calm markets compress spreads and can leave earnings subdued for years.',
      )
      expect(explanation).toHaveClass(
        'w-72',
        'max-w-[calc(100vw-3rem)]',
        'overflow-hidden',
        'break-words',
        'whitespace-normal',
      )
      expect(explanation.style.color).toBe('var(--color-background-surface)')
      expect(explanation.querySelectorAll('p')).toHaveLength(0)
    })

    it('opens the linked stock research page when a quadrant dot is clicked', async () => {
      renderSvenPage()

      const point = await screen.findByTestId('quadrant-point-FLOW')
      fireEvent.click(point)

      await waitFor(() => expect(screen.getByTestId('stock-detail')).toBeInTheDocument())
      expect(screen.getByTestId('route-location')).toHaveTextContent(
        '/sven-carlin/research/FLOW',
      )
      expect(screen.getByText(/Market maker that quotes prices for ETFs/)).toBeInTheDocument()
      expect(screen.getByRole('button', { name: /research index/i })).toBeInTheDocument()
    })

    it('lets the user collapse both charts while keeping the filtered table visible', async () => {
      renderSvenPage()
      await waitFor(() => expect(screen.getByTestId('coverage-ratio-chart')).toBeInTheDocument())

      fireEvent.click(screen.getByRole('button', { name: 'Hide charts' }))

      expect(screen.queryByTestId('coverage-ratio-chart')).not.toBeInTheDocument()
      expect(screen.queryByTestId('quadrant-scatter')).not.toBeInTheDocument()
      expect(screen.getByTestId('research-table-results')).toBeInTheDocument()
      expect(screen.getByRole('button', { name: 'Show charts' })).toBeInTheDocument()
    })

    it('slices the research table by search text', async () => {
      renderSvenPage()
      await waitFor(() => expect(screen.getByTestId('research-index')).toBeInTheDocument())

      fireEvent.change(screen.getByLabelText('Search research'), {
        target: { value: 'ACOMO' },
      })

      await waitFor(() =>
        expect(screen.getByTestId('route-location')).toHaveTextContent(
          '/sven-carlin/research?q=ACOMO',
        ),
      )
      expect(screen.getByText('ACOMO')).toBeInTheDocument()
      expect(screen.queryByText('Flow Traders')).not.toBeInTheDocument()
      expect(screen.getByText(/Showing 1 of 2 companies/)).toBeInTheDocument()
      expect(screen.queryByTestId('quadrant-scatter')).not.toBeInTheDocument()
    })

    it('shows the latest rating and valuation signal in the same row', async () => {
      renderSvenPage()
      await waitFor(() =>
        expect(
          screen.getByText('AMAZING BUY — strong results despite lower volatility'),
        ).toBeInTheDocument(),
      )
      expect(screen.getByText('1.33×')).toBeInTheDocument()
    })

    it('keeps the research headers sticky when the app shell scrolls', async () => {
      renderSvenPage()

      await waitFor(() => expect(screen.getByTestId('research-index')).toBeInTheDocument())

      const headers = screen.getAllByRole('columnheader')
      expect(headers).toHaveLength(5)
      for (const header of headers) {
        expect(header).toHaveClass('sticky', 'top-0', 'z-30', 'bg-surface')
        expect(header).toHaveAttribute('data-sticky-header', 'true')
      }
      expect(screen.getByTestId('research-workspace')).not.toHaveClass('overflow-hidden')
    })

    it('wraps long research views instead of truncating the last column', async () => {
      renderSvenPage()

      await waitFor(() => expect(screen.getByTestId('research-index')).toBeInTheDocument())

      const researchViews = screen.getAllByTestId('research-view-cell')
      expect(researchViews.length).toBeGreaterThan(0)
      for (const cell of researchViews) {
        expect(cell).toHaveClass('whitespace-normal', 'break-words')
        expect(cell).toHaveStyle({ overflowWrap: 'anywhere' })
      }
    })

    it('keeps the company column compact and gives the research view the largest share', async () => {
      renderSvenPage()

      await waitFor(() => expect(screen.getByTestId('research-index')).toBeInTheDocument())

      const companyHeader = screen.getByRole('columnheader', { name: 'Company' })
      const researchHeader = screen.getByRole('columnheader', { name: 'Research view' })
      const table = companyHeader.closest('table')

      expect(parseFloat(companyHeader.style.width)).toBeLessThan(20)
      expect(companyHeader).toHaveStyle({ minWidth: '150px' })
      expect(parseFloat(researchHeader.style.width)).toBeGreaterThan(40)
      expect(table).not.toBeNull()
      expect(parseFloat(table?.style.minWidth ?? '')).toBeLessThanOrEqual(1010)
    })

    it('explains the condensed research headers with concise accessible tooltips', async () => {
      renderSvenPage()

      await waitFor(() => expect(screen.getByTestId('research-index')).toBeInTheDocument())

      const tooltips = screen.getAllByRole('tooltip', { hidden: true })
      const expectedHelp = [
        ['Sleeve state', 'Working state derived from Sven’s latest documented view: eligible now, watch or wait, outside the core sleeve, or needs review.'],
        ['Valuation', 'Source price, 10% return-hurdle estimate, and intrinsic value divided by price.'],
        ['Type', 'Sven’s business and risk category. It controls how the sleeve treats the idea.'],
        ['Research view', 'Latest documented source rating plus the coverage note. Open the ticker for the thesis and risks.'],
      ]

      for (const [label, description] of expectedHelp) {
        const headerTrigger = screen
          .getAllByText(label)
          .find((element) => element.hasAttribute('aria-describedby'))
        expect(headerTrigger).toHaveAttribute('aria-describedby')
        expect(tooltips.some((tooltip) => tooltip.textContent?.trim() === description)).toBe(true)
      }
    })

    it('opens the full stock story directly from a linked coverage row', async () => {
      renderSvenPage()

      await waitFor(() => expect(screen.getByTestId('research-index')).toBeInTheDocument())
      fireEvent.click(screen.getByTestId('research-ticker-btn'))

      await waitFor(() =>
        expect(screen.getByTestId('stock-detail')).toBeInTheDocument(),
      )
      expect(screen.getByTestId('route-location')).toHaveTextContent(
        '/sven-carlin/research/FLOW',
      )
      expect(screen.getByText(/Market maker that quotes prices for ETFs/)).toBeInTheDocument()
      expect(screen.getByTestId('stock-valuation-snapshot')).toBeInTheDocument()
      expect(screen.getByText('29.84')).toBeInTheDocument()
    })

    it('standardises a stock page into a decision brief, research trail, and readable article', async () => {
      renderSvenPage(
        makeDefaultFetch(),
        '/sven-carlin/research/FLOW',
      )

      await waitFor(() => expect(screen.getByTestId('stock-detail')).toBeInTheDocument())

      expect(screen.getByTestId('stock-hero')).toBeInTheDocument()
      expect(screen.getByTestId('stock-metric-strip')).toHaveTextContent('FCF yield')
      expect(screen.getByTestId('stock-decision-brief')).toHaveTextContent('The business')
      expect(screen.getByTestId('stock-decision-brief')).toHaveTextContent('Why it may work')
      expect(screen.getByTestId('stock-decision-brief')).toHaveTextContent('What can go wrong')
      expect(screen.getByTestId('stock-risk-register')).toHaveTextContent('Low volatility')

      const history = screen.getByTestId('stock-rating-history')
      expect(history.firstElementChild).toHaveTextContent('2026-08-18')

      expect(screen.getByTestId('stock-research-note')).toBeInTheDocument()
      expect(screen.getByTestId('stock-research-article')).toHaveClass('max-w-3xl')

      const outline = screen.getByTestId('stock-research-outline')
      const outlineLinks = Array.from(outline.querySelectorAll('a'))
      expect(outlineLinks).toHaveLength(5)
      expect(outlineLinks.map((link) => link.getAttribute('href'))).toEqual([
        '#the-business',
        '#the-thesis',
        '#the-numbers',
        '#risks',
        '#svens-verdict',
      ])
    })

    it('keeps the standard stock layout useful without a formal valuation', async () => {
      const sparseFetch = vi.fn().mockImplementation((url: string) => {
        const u = String(url)
        if (u.includes('/api/sven-carlin/stocks/0941.HK')) {
          return Promise.resolve({
            ok: true,
            status: 200,
            json: async () => SPARSE_STOCK_DETAIL_RESPONSE,
          })
        }
        return makeDefaultFetch()(url)
      })

      renderSvenPage(
        sparseFetch,
        '/sven-carlin/research/0941.HK',
      )

      await waitFor(() => expect(screen.getByTestId('stock-detail')).toBeInTheDocument())

      const metrics = screen.getByTestId('stock-metric-strip')
      expect(metrics).toHaveTextContent('Market cap')
      expect(metrics).toHaveTextContent('P/E')
      expect(metrics).toHaveTextContent('Dividend yield')
      expect(metrics).not.toHaveTextContent('Intrinsic value')
      expect(metrics).not.toHaveTextContent('Intrinsic / price')
      expect(screen.getByTestId('stock-decision-brief')).toBeInTheDocument()
      expect(screen.getByTestId('stock-risk-register')).toBeInTheDocument()
      expect(screen.getByTestId('stock-research-article')).toHaveTextContent(
        'This note uses earnings and yield rather than a formal intrinsic-value estimate.',
      )
    })

    it('returns from a stock story to the same Research index', async () => {
      renderSvenPage()

      await waitFor(() => expect(screen.getByTestId('research-index')).toBeInTheDocument())
      fireEvent.change(screen.getByLabelText('Search research'), {
        target: { value: 'FLOW' },
      })
      await waitFor(() =>
        expect(screen.getByTestId('route-location')).toHaveTextContent('?q=FLOW'),
      )
      fireEvent.click(screen.getByTestId('research-ticker-btn'))
      await waitFor(() => expect(screen.getByTestId('stock-detail')).toBeInTheDocument())
      expect(screen.getByTestId('route-location')).toHaveTextContent(
        '/sven-carlin/research/FLOW?q=FLOW',
      )

      fireEvent.click(screen.getByRole('button', { name: /research index/i }))
      await waitFor(() => expect(screen.getByTestId('research-index')).toBeInTheDocument())
      expect(screen.getByTestId('route-location')).toHaveTextContent(
        '/sven-carlin/research?q=FLOW',
      )
      expect(screen.getByLabelText('Search research')).toHaveValue('FLOW')
    })

    it('opens a stock directly from its canonical research URL', async () => {
      renderSvenPage(
        makeDefaultFetch(),
        '/sven-carlin/research/FLOW?sleeve=eligible',
      )

      await waitFor(() => expect(screen.getByTestId('stock-detail')).toBeInTheDocument())
      expect(screen.getByText(/Market maker that quotes prices for ETFs/)).toBeInTheDocument()
      expect(screen.getByTestId('route-location')).toHaveTextContent(
        '/sven-carlin/research/FLOW?sleeve=eligible',
      )
    })

    it('shows an empty state only when both research sources are empty', async () => {
      renderSvenPage(
        vi.fn().mockResolvedValue({
          ok: true,
          status: 200,
          json: async () => ({ items: [] }),
        }),
      )
      await waitFor(() =>
        expect(screen.getByText('No research data yet.')).toBeInTheDocument(),
      )
    })
  })

  // ── (d) Portfolios tab ─────────────────────────────────────────────────────
  describe('Portfolios tab', () => {
    it('explains why the portfolios exist and shows one selected mandate', async () => {
      renderSvenPage()

      fireEvent.click(screen.getByRole('button', { name: 'Portfolios' }))

      await waitFor(() =>
        expect(screen.getByTestId('portfolios-view')).toBeInTheDocument(),
      )
      expect(screen.getByTestId('route-location')).toHaveTextContent(
        '/sven-carlin/portfolios',
      )
      expect(screen.getByRole('heading', { name: 'Portfolio evidence' })).toBeInTheDocument()
      expect(screen.getByText(/same research changes under different mandates/i)).toBeInTheDocument()
      expect(screen.getByText('Model Portfolio')).toBeInTheDocument()
      expect(screen.getByText('Value investing at its best')).toBeInTheDocument()
      expect(screen.queryByText('Concentrated personal capital')).not.toBeInTheDocument()
      expect(screen.getByTestId('portfolio-detail')).toBeInTheDocument()
    })

    it('switches portfolio stories without expanding all portfolios at once', async () => {
      renderSvenPage()

      fireEvent.click(screen.getByRole('button', { name: 'Portfolios' }))
      await waitFor(() => expect(screen.getByText('Model Portfolio')).toBeInTheDocument())

      fireEvent.click(screen.getByRole('button', { name: 'Personal' }))

      await waitFor(() =>
        expect(screen.getByRole('heading', { name: 'Personal Portfolio' })).toBeInTheDocument(),
      )
      expect(screen.getByTestId('route-location')).toHaveTextContent(
        '/sven-carlin/portfolios/personal',
      )
      expect(screen.getAllByText('Concentrated personal capital').length).toBeGreaterThan(0)
      expect(screen.queryByText('Value investing at its best')).not.toBeInTheDocument()
      expect(screen.getAllByTestId('portfolio-detail')).toHaveLength(1)
    })

    it('opens a portfolio directly from its canonical URL', async () => {
      renderSvenPage(makeDefaultFetch(), '/sven-carlin/portfolios/personal')

      await waitFor(() =>
        expect(screen.getByRole('heading', { name: 'Personal Portfolio' })).toBeInTheDocument(),
      )
      expect(screen.getByTestId('route-location')).toHaveTextContent(
        '/sven-carlin/portfolios/personal',
      )
      expect(screen.getAllByText('Concentrated personal capital').length).toBeGreaterThan(0)
    })

    it('shows performance note in the selected portfolio detail', async () => {
      renderSvenPage()

      fireEvent.click(screen.getByRole('button', { name: 'Portfolios' }))

      await waitFor(() =>
        expect(screen.getByText('16%/yr over 8 years')).toBeInTheDocument(),
      )
    })

    it('uses labeled dividers to separate the selected portfolio story', async () => {
      renderSvenPage()

      fireEvent.click(screen.getByRole('button', { name: 'Portfolios' }))
      await waitFor(() => expect(screen.getByTestId('portfolio-detail')).toBeInTheDocument())

      for (const label of ['Current snapshot', 'Status', 'Mandate and evidence']) {
        expect(screen.getByText(label)).toBeInTheDocument()
      }
      expect(screen.getAllByRole('separator')).toHaveLength(3)
    })

    it('shows latest snapshot value when available', async () => {
      renderSvenPage()

      fireEvent.click(screen.getByRole('button', { name: 'Portfolios' }))

      await waitFor(() =>
        expect(screen.getByText(/54,974|54974/)).toBeInTheDocument(),
      )
    })

    it('renders holdings chart when latest snapshot has positions with valueEUR', async () => {
      renderSvenPage()

      fireEvent.click(screen.getByRole('button', { name: 'Portfolios' }))

      await waitFor(() =>
        expect(screen.getByTestId('holdings-chart')).toBeInTheDocument(),
      )
    })

    it('renders value-over-time chart when portfolio has 2+ snapshots', async () => {
      renderSvenPage()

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
      renderSvenPage(
        vi.fn().mockImplementation((url: string) => {
          if (String(url).includes('/api/sven-carlin/portfolios')) {
            return Promise.resolve({ ok: true, status: 200, json: async () => noValueResponse })
          }
          return Promise.resolve({ ok: true, status: 200, json: async () => ({ items: [] }) })
        }),
      )
      fireEvent.click(screen.getByRole('button', { name: 'Portfolios' }))

      await waitFor(() => expect(screen.getByTestId('portfolios-view')).toBeInTheDocument())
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
      renderSvenPage(
        vi.fn().mockImplementation((url: string) => {
          if (String(url).includes('/api/sven-carlin/portfolios')) {
            return Promise.resolve({ ok: true, status: 200, json: async () => oneSnapResponse })
          }
          return Promise.resolve({ ok: true, status: 200, json: async () => ({ items: [] }) })
        }),
      )
      fireEvent.click(screen.getByRole('button', { name: 'Portfolios' }))

      await waitFor(() => expect(screen.getByTestId('portfolios-view')).toBeInTheDocument())
      expect(screen.queryByTestId('value-history-chart')).not.toBeInTheDocument()
    })
  })

  // ── (e) Timeline tab ───────────────────────────────────────────────────────
  describe('Timeline tab', () => {
    it('switches to Timeline tab and renders events', async () => {
      renderSvenPage()

      fireEvent.click(screen.getByRole('button', { name: 'Timeline' }))

      await waitFor(() =>
        expect(screen.getByTestId('timeline-list')).toBeInTheDocument(),
      )
      expect(screen.getByTestId('route-location')).toHaveTextContent(
        '/sven-carlin/timeline',
      )
      expect(screen.getByText('FLOW Analysis Update')).toBeInTheDocument()
      expect(screen.getByText('Model Portfolio Update')).toBeInTheDocument()
    })

    it('sorts timeline events descending by date (2026-01-08 before 2026-01-05)', async () => {
      renderSvenPage()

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
      renderSvenPage()

      fireEvent.click(screen.getByRole('button', { name: 'Philosophy' }))

      await waitFor(() =>
        expect(screen.getByTestId('philosophy-content')).toBeInTheDocument(),
      )
      expect(screen.getByTestId('route-location')).toHaveTextContent(
        '/sven-carlin/philosophy',
      )
      expect(
        screen.getByText(/huge bubble from a risk and reward perspective/i),
      ).toBeInTheDocument()
    })

    it('renders philosophy rules grouped by portfolio', async () => {
      renderSvenPage()

      fireEvent.click(screen.getByRole('button', { name: 'Philosophy' }))

      await waitFor(() =>
        expect(screen.getByText(/Enter only at 10% annual return/)).toBeInTheDocument(),
      )
      expect(screen.getByText(/Never invest money you will need/)).toBeInTheDocument()
    })

    it('renders philosophy quotes', async () => {
      renderSvenPage()

      fireEvent.click(screen.getByRole('button', { name: 'Philosophy' }))

      await waitFor(() =>
        expect(
          screen.getByText(/Risk is first and foremost a function of price paid/i),
        ).toBeInTheDocument(),
      )
    })

    it('does not duplicate the stock quadrant in Philosophy', async () => {
      renderSvenPage()

      fireEvent.click(screen.getByRole('button', { name: 'Philosophy' }))

      await waitFor(() => expect(screen.getByTestId('philosophy-content')).toBeInTheDocument())
      expect(screen.queryByTestId('quadrant-scatter')).not.toBeInTheDocument()
      expect(screen.queryByRole('heading', { name: 'Stock Quadrant' })).not.toBeInTheDocument()
    })

    it('does not render the research quadrant when the source has no points', async () => {
      const noPointsResponse = {
        ...PHILOSOPHY_RESPONSE,
        quadrant: { points: [] },
      }
      const defaultFetch = makeDefaultFetch()
      renderSvenPage(
        vi.fn().mockImplementation((url: string) => {
          if (String(url).includes('/api/sven-carlin/philosophy')) {
            return Promise.resolve({ ok: true, status: 200, json: async () => noPointsResponse })
          }
          return defaultFetch(url)
        }),
      )

      await waitFor(() => expect(screen.getByTestId('research-index')).toBeInTheDocument())
      expect(screen.queryByTestId('quadrant-scatter')).not.toBeInTheDocument()
    })
  })
})
