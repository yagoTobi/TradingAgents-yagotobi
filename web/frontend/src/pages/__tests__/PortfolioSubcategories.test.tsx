/// <reference types="@testing-library/jest-dom" />
import { render, screen, waitFor, fireEvent, within } from '@testing-library/react'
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

// ── Shared test data ──────────────────────────────────────────────────────────

const TAXONOMY = [
  { id: 1, label: 'Global Core Equity', color_hex: '#3b82f6', sort_order: 1, is_seed: 1, deletable: 0 },
  { id: 2, label: 'Bonds', color_hex: '#10b981', sort_order: 2, is_seed: 1, deletable: 1 },
]

const BASE_POS = {
  symbol: 'VWCE',
  name: 'VANGUARD FTSE ALL-WORLD',
  asset_class: 'ETF',
  quantity: 100,
  avg_cost_base: 100,
  value: 82000,
  value_basis: 'market',
  weight_pct: 82.0,
  realized_pnl_ytd_base: 200,
  analyst_ticker: 'VWCE.DE',
  ticker_unverified: false,
  instrument_key: 'IE00B3RBWM25',
  subcategory: { id: 1, label: 'Global Core Equity', color_hex: '#3b82f6' },
}

const BASE_PORTFOLIO = {
  reconciled: true,
  as_of_date: '2026-07-18',
  nav_eur: 100000,
  nav_basis: 'market',
  positions: [BASE_POS],
  allocation_by_subcategory: [
    { id: 1, label: 'Global Core Equity', color_hex: '#3b82f6', value: 82000, weight_pct: 82.0 },
  ],
  allocation_by_sector: [
    { sector: 'Equity', value: 82000, weight_pct: 82.0 },
  ],
}

// ── Mock factory ──────────────────────────────────────────────────────────────

interface MockOpts {
  portfolio?: object
  taxonomy?: typeof TAXONOMY
  putStatus?: number
  patchStatus?: number
  postStatus?: number
}

function makeFetch({
  portfolio = BASE_PORTFOLIO,
  taxonomy = TAXONOMY,
  putStatus = 200,
  patchStatus = 200,
  postStatus = 201,
}: MockOpts = {}) {
  const mockFn = vi.fn().mockImplementation((url: string, opts?: RequestInit) => {
    const u = String(url)
    const method = (opts?.method ?? 'GET').toUpperCase()

    // PATCH /api/portfolio/subcategories/{id}
    if (u.match(/\/api\/portfolio\/subcategories\/\d+/) && method === 'PATCH') {
      const ok = patchStatus < 400
      return Promise.resolve({
        ok, status: patchStatus,
        json: async () => ({ id: 1, label: 'Updated' }),
      })
    }
    // DELETE /api/portfolio/subcategories/{id}
    if (u.match(/\/api\/portfolio\/subcategories\/\d+/) && method === 'DELETE') {
      return Promise.resolve({ ok: true, status: 200, json: async () => ({ ok: true }) })
    }
    // POST /api/portfolio/subcategories
    if (u.includes('/api/portfolio/subcategories') && method === 'POST') {
      const ok = postStatus < 400
      return Promise.resolve({
        ok, status: postStatus,
        json: async () => ({ id: 3, label: 'New' }),
      })
    }
    // GET /api/portfolio/subcategories
    if (u.includes('/api/portfolio/subcategories')) {
      return Promise.resolve({ ok: true, json: async () => ({ subcategories: taxonomy }) })
    }
    // PUT /api/portfolio/holdings/{key}/subcategory
    if (u.includes('/api/portfolio/holdings') && method === 'PUT') {
      const ok = putStatus < 400
      return Promise.resolve({ ok, status: putStatus, json: async () => ({ ok }) })
    }
    // GET /api/portfolio/history
    if (u.includes('/api/portfolio/history')) {
      return Promise.resolve({ ok: true, json: async () => ({ points: [] }) })
    }
    // GET /api/portfolio/refresh
    if (u.includes('/api/portfolio/refresh')) {
      return Promise.resolve({ ok: true, json: async () => ({ available: false }) })
    }
    // GET /api/portfolio
    if (u.includes('/api/portfolio')) {
      return Promise.resolve({ ok: true, json: async () => portfolio })
    }
    return Promise.reject(new Error(`Unhandled: ${method} ${u}`))
  })
  vi.stubGlobal('fetch', mockFn)
  return mockFn
}

// ── Tests ─────────────────────────────────────────────────────────────────────

describe('PortfolioSubcategories', () => {
  // 1. T5 — pie heading driven by subcategory data
  it('pie uses subcategory heading and falls back to sector', async () => {
    // With allocation_by_subcategory → "Allocation by subcategory"
    makeFetch({ portfolio: BASE_PORTFOLIO })
    const { unmount } = render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() =>
      expect(screen.getByText(/allocation by subcategory/i)).toBeInTheDocument()
    )
    unmount()
    __resetPortfolioPageCache()

    // Without allocation_by_subcategory → falls back to "Allocation by sector"
    const portfolioNoSubcat = { ...BASE_PORTFOLIO, allocation_by_subcategory: undefined }
    makeFetch({ portfolio: portfolioNoSubcat })
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() =>
      expect(screen.getByText(/allocation by sector/i)).toBeInTheDocument()
    )
  })

  // 2. T6 — section headers appear for each subcategory
  it('grouped table renders section headers for each subcategory', async () => {
    const portfolio = {
      ...BASE_PORTFOLIO,
      positions: [
        {
          ...BASE_POS,
          symbol: 'VWCE',
          name: 'VANGUARD FTSE ALL-WORLD',
          instrument_key: 'IE00B3RBWM25',
          subcategory: { id: 1, label: 'Global Core Equity', color_hex: '#3b82f6' },
        },
        {
          ...BASE_POS,
          symbol: 'AGGH',
          name: 'ISHARES CORE GLOBAL AGG',
          analyst_ticker: 'AGGH',
          instrument_key: 'IE00BDBRDM35',
          subcategory: { id: 2, label: 'Bonds', color_hex: '#10b981' },
        },
      ],
    }
    makeFetch({ portfolio })
    render(<PortfolioPage />, { wrapper: Wrapper })

    await waitFor(() => {
      expect(screen.getByTestId('section-header-1')).toBeInTheDocument()
      expect(screen.getByTestId('section-header-2')).toBeInTheDocument()
    })
    // Labels visible within the headers
    expect(screen.getAllByText('Global Core Equity').length).toBeGreaterThanOrEqual(1)
    expect(screen.getAllByText('Bonds').length).toBeGreaterThanOrEqual(1)
    // Both position names visible (sections not collapsed)
    expect(screen.getByText('VANGUARD FTSE ALL-WORLD')).toBeInTheDocument()
    expect(screen.getByText('ISHARES CORE GLOBAL AGG')).toBeInTheDocument()
  })

  // 3. T6 — subtotals in section header
  it('group subtotals correct', async () => {
    const portfolio = {
      ...BASE_PORTFOLIO,
      positions: [
        {
          ...BASE_POS,
          symbol: 'VWCE',
          name: 'VANGUARD FTSE ALL-WORLD',
          value: 2000,
          weight_pct: 68.0,
          subcategory: { id: 1, label: 'Global Core Equity', color_hex: '#3b82f6' },
        },
        {
          ...BASE_POS,
          symbol: 'SPXL',
          name: 'DIREXION SP500 BULL',
          analyst_ticker: 'SPXL',
          instrument_key: 'US25460G8416',
          value: 500,
          weight_pct: 17.0,
          subcategory: { id: 1, label: 'Global Core Equity', color_hex: '#3b82f6' },
        },
      ],
    }
    makeFetch({ portfolio })
    render(<PortfolioPage />, { wrapper: Wrapper })

    await waitFor(() => expect(screen.getByTestId('section-header-1')).toBeInTheDocument())
    const header = screen.getByTestId('section-header-1')
    // Combined value: 2000 + 500 = 2500
    expect(header.textContent).toContain('2,500')
    // Combined weight: 68 + 17 = 85.0%
    expect(header.textContent).toContain('85.0%')
  })

  // 4. T6 — click header collapses / re-expands section
  it('collapsed section hides rows and re-click shows them', async () => {
    makeFetch()
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText('VANGUARD FTSE ALL-WORLD')).toBeInTheDocument())

    const header = screen.getByTestId('section-header-1')
    const toggleButton = within(header).getByRole('button')

    // Collapse
    fireEvent.click(toggleButton)
    await waitFor(() =>
      expect(screen.queryByText('VANGUARD FTSE ALL-WORLD')).not.toBeInTheDocument()
    )

    // Re-expand
    fireEvent.click(toggleButton)
    await waitFor(() =>
      expect(screen.getByText('VANGUARD FTSE ALL-WORLD')).toBeInTheDocument()
    )
  })

  // 5. T7 — assign dropdown fires PUT with correct subcategory_id
  it('assign dropdown fires PUT with subcategory_id', async () => {
    const mockFn = makeFetch()
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText('VANGUARD FTSE ALL-WORLD')).toBeInTheDocument())

    // Expand the row
    fireEvent.click(screen.getByRole('button', { name: /toggle vwce details/i }))
    await waitFor(() => expect(screen.getByTestId('detail-VWCE')).toBeInTheDocument())

    // Wait for taxonomy to load so dropdown appears (listbox / combobox)
    await waitFor(() => expect(screen.getByRole('combobox')).toBeInTheDocument())

    // Change to Bonds (id: 2)
    fireEvent.change(screen.getByRole('combobox'), { target: { value: '2' } })

    // PUT should be called with correct body
    await waitFor(() => {
      const putCalls = mockFn.mock.calls.filter((args) =>
        String(args[0]).includes('/api/portfolio/holdings') &&
        (args[1] as RequestInit | undefined)?.method === 'PUT'
      )
      expect(putCalls.length).toBeGreaterThan(0)
      const body = JSON.parse((putCalls[0][1] as RequestInit).body as string)
      expect(body.subcategory_id).toBe(2)
    })
    const portfolioCalls = mockFn.mock.calls.filter((args) => {
      const u = String(args[0])
      const o = args[1] as RequestInit | undefined
      return u.includes('/api/portfolio') &&
        !u.includes('/subcategories') &&
        !u.includes('/history') &&
        !u.includes('/refresh') &&
        !u.includes('/holdings') &&
        (!o?.method || o.method === 'GET')
    })
    expect(portfolioCalls.length).toBeGreaterThanOrEqual(1)
  })

  // 6. T7 — PUT 404 shows inline error in the row
  it('assign error shown inline when PUT returns 404', async () => {
    makeFetch({ putStatus: 404 })
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText('VANGUARD FTSE ALL-WORLD')).toBeInTheDocument())

    // Expand
    fireEvent.click(screen.getByRole('button', { name: /toggle vwce details/i }))
    await waitFor(() => expect(screen.getByTestId('detail-VWCE')).toBeInTheDocument())

    // Wait for dropdown
    await waitFor(() => expect(screen.getByRole('combobox')).toBeInTheDocument())

    // Trigger failing assign
    fireEvent.change(screen.getByRole('combobox'), { target: { value: '2' } })

    // Error message appears inside the expanded detail row (not a global banner)
    await waitFor(() =>
      expect(screen.getByText(/could not assign subcategory/i)).toBeInTheDocument()
    )
    const detail = screen.getByTestId('detail-VWCE')
    expect(detail.textContent).toContain('Could not assign subcategory')
  })

  // 7. T8 — manage panel opens and lists taxonomy buckets
  it('manage panel shows buckets on open', async () => {
    makeFetch()
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText('VANGUARD FTSE ALL-WORLD')).toBeInTheDocument())

    // Open the panel
    fireEvent.click(screen.getByRole('button', { name: /manage buckets/i }))

    // Panel header
    await waitFor(() => expect(screen.getByText('Subcategory buckets')).toBeInTheDocument())

    // Both taxonomy labels visible in the panel
    await waitFor(() => {
      expect(screen.getAllByText('Global Core Equity').length).toBeGreaterThanOrEqual(1)
      // 'Bonds' only appears in the manage panel (no position in Bonds section)
      expect(screen.getByText('Bonds')).toBeInTheDocument()
    })
  })

  // 8. T8 — Add bucket fires POST with label + color
  it('add bucket fires POST with correct body', async () => {
    const mockFn = makeFetch()
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText('VANGUARD FTSE ALL-WORLD')).toBeInTheDocument())

    // Open manage panel
    fireEvent.click(screen.getByRole('button', { name: /manage buckets/i }))
    await waitFor(() => expect(screen.getByPlaceholderText(/new bucket name/i)).toBeInTheDocument())

    // Fill in name
    fireEvent.change(screen.getByPlaceholderText(/new bucket name/i), {
      target: { value: 'Tech Growth' },
    })

    // Click Add
    fireEvent.click(screen.getByRole('button', { name: /^add$/i }))

    // POST should fire with correct body
    await waitFor(() => {
      const postCalls = mockFn.mock.calls.filter((args) =>
        String(args[0]).includes('/api/portfolio/subcategories') &&
        (args[1] as RequestInit | undefined)?.method === 'POST'
      )
      expect(postCalls.length).toBeGreaterThan(0)
      const body = JSON.parse((postCalls[0][1] as RequestInit).body as string)
      expect(body.label).toBe('Tech Growth')
      expect(typeof body.color_hex).toBe('string')
    })
  })

  // 9. T8 — Edit bucket fires PATCH with updated label
  it('edit bucket fires PATCH with updated label', async () => {
    const mockFn = makeFetch()
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText('VANGUARD FTSE ALL-WORLD')).toBeInTheDocument())

    // Open manage panel
    fireEvent.click(screen.getByRole('button', { name: /manage buckets/i }))
    await waitFor(() => expect(screen.getByText('Subcategory buckets')).toBeInTheDocument())

    // Wait for Edit buttons (one per taxonomy bucket)
    await waitFor(() =>
      expect(screen.getAllByRole('button', { name: /edit/i }).length).toBeGreaterThan(0)
    )

    // Click Edit on first bucket (Global Core Equity, id:1)
    fireEvent.click(screen.getAllByRole('button', { name: /edit/i })[0])

    // Label input appears
    await waitFor(() =>
      expect(screen.getByDisplayValue('Global Core Equity')).toBeInTheDocument()
    )

    // Change label
    fireEvent.change(screen.getByDisplayValue('Global Core Equity'), {
      target: { value: 'Updated Equity' },
    })

    // Save
    fireEvent.click(screen.getByRole('button', { name: /save/i }))

    // PATCH should fire with updated label
    await waitFor(() => {
      const patchCalls = mockFn.mock.calls.filter((args) =>
        String(args[0]).match(/\/api\/portfolio\/subcategories\/\d+/) &&
        (args[1] as RequestInit | undefined)?.method === 'PATCH'
      )
      expect(patchCalls.length).toBeGreaterThan(0)
      const body = JSON.parse((patchCalls[0][1] as RequestInit).body as string)
      expect(body.label).toBe('Updated Equity')
    })
  })

  // 10. T8 — Delete bucket fires DELETE after confirm
  it('delete bucket fires DELETE after confirmation', async () => {
    vi.stubGlobal('confirm', () => true)
    const mockFn = makeFetch()
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText('VANGUARD FTSE ALL-WORLD')).toBeInTheDocument())

    // Open manage panel
    fireEvent.click(screen.getByRole('button', { name: /manage buckets/i }))
    await waitFor(() => expect(screen.getByText('Subcategory buckets')).toBeInTheDocument())

    // Wait for Delete button (only 'Bonds', id:2, is deletable)
    await waitFor(() =>
      expect(screen.getByRole('button', { name: /delete/i })).toBeInTheDocument()
    )

    // Click Delete
    fireEvent.click(screen.getByRole('button', { name: /delete/i }))

    // DELETE should fire
    await waitFor(() => {
      const deleteCalls = mockFn.mock.calls.filter((args) =>
        String(args[0]).match(/\/api\/portfolio\/subcategories\/\d+/) &&
        (args[1] as RequestInit | undefined)?.method === 'DELETE'
      )
      expect(deleteCalls.length).toBeGreaterThan(0)
    })
  })
})
