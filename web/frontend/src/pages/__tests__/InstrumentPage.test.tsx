/// <reference types="@testing-library/jest-dom" />
import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Routes, Route } from 'react-router-dom'
import { ThemeProvider } from '../../context/ThemeContext'
import InstrumentPage from '../InstrumentPage'
import { __resetPortfolioDataCache } from '../../hooks/usePortfolioData'

vi.mock('recharts', () => ({
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => <>{children}</>,
  LineChart: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  Line: () => null,
  XAxis: () => null,
  YAxis: () => null,
  Tooltip: () => null,
  CartesianGrid: () => null,
  ReferenceLine: () => null,
}))

beforeEach(() => {
  __resetPortfolioDataCache()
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

function Wrapper({ path }: { readonly path: string }) {
  return (
    <ThemeProvider>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/portfolio/instrument/:key" element={<InstrumentPage />} />
          <Route path="/" element={<div data-testid="portfolio-page" />} />
        </Routes>
      </MemoryRouter>
    </ThemeProvider>
  )
}

const POSITION = {
  symbol: 'AAPL',
  asset_class: 'STK',
  quantity: 10,
  avg_cost_base: 150,
  value: 1800,
  value_basis: 'market',
  weight_pct: 100,
  realized_pnl_ytd_base: 0,
  analyst_ticker: 'AAPL',
  ticker_unverified: false,
  instrument_key: 'US0378331005',
  name: 'Apple Inc.',
}

type PositionShape = typeof POSITION

function stubPortfolioFetch(positions: PositionShape[] = [POSITION]) {
  vi.stubGlobal(
    'fetch',
    vi.fn().mockImplementation((url: string) => {
      const u = String(url)
      if (u.includes('/api/portfolio/refresh')) {
        return Promise.resolve({ ok: true, json: async () => ({ available: false }) } as Response)
      }
      if (u.includes('/api/portfolio/returns')) {
        return Promise.resolve({
          ok: true,
          json: async () => ({
            ticker: 'AAPL', as_of: '2026-08-05', latest_close: 200,
            windows: { '5d': null, '2w': null, '1m': null, '3m': null, '6m': null, '1y': null, '3y': null, '5y': null },
          }),
        } as Response)
      }
      if (u.includes('/api/portfolio/history')) {
        return Promise.resolve({ ok: true, json: async () => ({ ticker: 'AAPL', points: [] }) } as Response)
      }
      if (u.includes('/api/portfolio/instrument') && u.includes('/transactions')) {
        return Promise.resolve({
          ok: true,
          json: async () => ({ instrument_key: 'US0378331005', trades: [], corporate_actions: [] }),
        } as Response)
      }
      if (u.includes('/api/portfolio')) {
        return Promise.resolve({
          ok: true,
          json: async () => ({
            reconciled: true, positions, nav_eur: 1800, as_of_date: '2026-01-01',
            account_id: 'U123', allocation_by_asset_class: [],
          }),
        } as Response)
      }
      return Promise.reject(new Error(`Unhandled fetch: ${u}`))
    }),
  )
}

describe('InstrumentPage — malicious key / path-traversal rejection', () => {
  it('shows invalid state for a key containing a forward slash (%2F)', () => {
    stubPortfolioFetch()
    render(<Wrapper path="/portfolio/instrument/..%2Fetc" />)
    expect(screen.getByTestId('instrument-invalid')).toBeInTheDocument()
    expect(screen.queryByTestId('instrument-page')).not.toBeInTheDocument()
  })

  it('shows invalid state for a dot-only key (%2E%2E)', () => {
    stubPortfolioFetch()
    render(<Wrapper path="/portfolio/instrument/%2E%2E" />)
    expect(screen.getByTestId('instrument-invalid')).toBeInTheDocument()
  })

  it('shows invalid state for a key containing a space (%20)', () => {
    stubPortfolioFetch()
    render(<Wrapper path="/portfolio/instrument/AAPL%20MSFT" />)
    expect(screen.getByTestId('instrument-invalid')).toBeInTheDocument()
  })

  it('shows invalid state for a key containing a null byte (%00)', () => {
    stubPortfolioFetch()
    render(<Wrapper path="/portfolio/instrument/AAPL%00" />)
    expect(screen.getByTestId('instrument-invalid')).toBeInTheDocument()
  })

  it('malicious key never reaches a fetch URL unescaped', () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ available: false }),
    } as Response)
    vi.stubGlobal('fetch', fetchMock)
    render(<Wrapper path="/portfolio/instrument/..%2Fetc%2Fpasswd" />)
    expect(screen.getByTestId('instrument-invalid')).toBeInTheDocument()
    for (const call of fetchMock.mock.calls) {
      expect(String(call[0])).not.toContain('../etc/passwd')
    }
  })
})

describe('InstrumentPage — loading state', () => {
  it('shows loading indicator while portfolio data is being fetched', async () => {
    vi.stubGlobal('fetch', vi.fn().mockReturnValue(new Promise(() => {})))
    render(<Wrapper path="/portfolio/instrument/US0378331005" />)
    await waitFor(() =>
      expect(screen.getByTestId('instrument-loading')).toBeInTheDocument(),
    )
    expect(screen.getByRole('status')).toBeInTheDocument()
    expect(screen.queryByTestId('instrument-page')).not.toBeInTheDocument()
  })
})

describe('InstrumentPage — empty / not-found state', () => {
  it('shows not-found when portfolio loads with no positions', async () => {
    stubPortfolioFetch([])
    render(<Wrapper path="/portfolio/instrument/US0378331005" />)
    await waitFor(() =>
      expect(screen.getByTestId('instrument-not-found')).toBeInTheDocument(),
    )
    expect(screen.queryByTestId('instrument-page')).not.toBeInTheDocument()
  })

  it('shows not-found when portfolio loads but key has no match', async () => {
    stubPortfolioFetch()
    render(<Wrapper path="/portfolio/instrument/UNKNOWN-ISIN-000" />)
    await waitFor(() =>
      expect(screen.getByTestId('instrument-not-found')).toBeInTheDocument(),
    )
  })

  it('not-found state has a back link to the portfolio root', async () => {
    stubPortfolioFetch([])
    render(<Wrapper path="/portfolio/instrument/US0378331005" />)
    await waitFor(() => screen.getByTestId('instrument-not-found'))
    expect(screen.getByRole('link', { name: /back to portfolio/i })).toBeInTheDocument()
  })
})

describe('InstrumentPage — loaded state', () => {
  it('renders the full page when the key matches a position', async () => {
    stubPortfolioFetch()
    render(<Wrapper path="/portfolio/instrument/US0378331005" />)
    await waitFor(() =>
      expect(screen.getByTestId('instrument-page')).toBeInTheDocument(),
    )
    expect(screen.getByTestId('instrument-header')).toBeInTheDocument()
  })

  it('shows the instrument name when present', async () => {
    stubPortfolioFetch()
    render(<Wrapper path="/portfolio/instrument/US0378331005" />)
    await waitFor(() => screen.getByTestId('instrument-page'))
    expect(screen.getByText('Apple Inc.')).toBeInTheDocument()
  })

  it('falls back to symbol when name is absent', async () => {
    const noName = { ...POSITION, name: undefined as unknown as string }
    stubPortfolioFetch([noName])
    render(<Wrapper path="/portfolio/instrument/US0378331005" />)
    await waitFor(() => screen.getByTestId('instrument-page'))
    expect(screen.getAllByText('AAPL').length).toBeGreaterThan(0)
  })

  it('renders all seven skeleton child panel sections', async () => {
    stubPortfolioFetch()
    render(<Wrapper path="/portfolio/instrument/US0378331005" />)
    await waitFor(() => screen.getByTestId('instrument-page'))
    for (const id of [
      'instrument-header',
      'instrument-price-chart',
      'instrument-return-windows',
      'instrument-lots',
      'instrument-transactions',
      'instrument-events',
      'instrument-notes',
    ]) {
      expect(screen.getByTestId(id)).toBeInTheDocument()
    }
  })

  it('renders a back-to-portfolio link', async () => {
    stubPortfolioFetch()
    render(<Wrapper path="/portfolio/instrument/US0378331005" />)
    await waitFor(() => screen.getByTestId('instrument-page'))
    expect(screen.getByRole('link', { name: /portfolio/i })).toBeInTheDocument()
  })

  it('resolves SYM: prefixed instrument keys', async () => {
    const symPos = { ...POSITION, instrument_key: 'SYM:AAPL' }
    stubPortfolioFetch([symPos])
    render(<Wrapper path="/portfolio/instrument/SYM%3AAAPL" />)
    await waitFor(() =>
      expect(screen.getByTestId('instrument-page')).toBeInTheDocument(),
    )
  })
})
