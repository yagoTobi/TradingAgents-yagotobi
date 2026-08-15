/// <reference types="@testing-library/jest-dom" />
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { ThemeProvider } from '../../context/ThemeContext'
import SuperinvestorPage from '../SuperinvestorPage'

function installMatchMedia(narrow = false) {
  Object.defineProperty(window, 'matchMedia', {
    writable: true,
    value: vi.fn().mockImplementation((query: string) => ({
      matches: narrow && query === '(max-width: 1100px)',
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })),
  })
}

beforeEach(() => {
  installMatchMedia()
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

const OVERVIEW = {
  opportunities: [
    {
      symbol: 'DPZ',
      company_name: 'Dominos Pizza Inc.',
      score: 84,
      manager_count: 2,
      managers: ['BRK', 'SAM'],
      action_counts: { bought: 2 },
      latest_at: '2026-08-12T14:00:00+00:00',
      filing_quarter: '2026Q2',
      owned: false,
      watchlisted: false,
      sec_manager_count: 1,
      rationale: ['2 new-buy signals', '2 managers agree'],
    },
    {
      symbol: 'AAPL',
      company_name: 'Apple Inc.',
      score: 60,
      manager_count: 1,
      managers: ['BRK'],
      action_counts: { added: 1 },
      latest_at: '2026-08-12T14:00:00+00:00',
      filing_quarter: '2026Q2',
      owned: true,
      watchlisted: false,
      sec_manager_count: 1,
      rationale: ['1 add signal', 'Already owned'],
    },
  ],
  portfolio_signals: [
    {
      symbol: 'AAPL',
      company_name: 'Apple Inc.',
      score: 60,
      manager_count: 1,
      managers: ['BRK'],
      action_counts: { added: 1 },
      latest_at: '2026-08-12T14:00:00+00:00',
      filing_quarter: '2026Q2',
      owned: true,
      watchlisted: false,
      sec_manager_count: 1,
      rationale: ['1 add signal', 'Already owned'],
    },
  ],
  recent_activity: [
    {
      guid: 'brk-2026q2',
      manager_code: 'BRK',
      manager_name: 'Berkshire Hathaway',
      filing_quarter: '2026Q2',
      published_at: '2026-08-12T14:00:00+00:00',
      source_url: 'https://www.dataroma.com/m/holdings.php?m=BRK',
      actions: { bought: ['DPZ'], added: ['AAPL'] },
    },
  ],
  managers: [
    {
      manager_code: 'BRK',
      display_name: 'Berkshire Hathaway',
      cik_configured: true,
      enabled: true,
      priority: 100,
      source_url: 'https://www.dataroma.com/m/holdings.php?m=BRK',
      last_activity_at: '2026-08-12T14:00:00+00:00',
      latest_quarter: '2026Q2',
    },
  ],
  stats: {
    candidate_count: 1,
    portfolio_signal_count: 1,
    active_manager_count: 1,
    latest_quarter: '2026Q2',
    sec_manager_count: 1,
  },
  lag_note: 'Quarterly filing data is delayed.',
  generated_at: '2026-08-13T10:00:00+00:00',
}

function mockFetch() {
  return vi.fn().mockImplementation((url: string, init?: { method?: string }) => {
    const value = String(url)
    if (value.includes('/api/superinvestors/overview')) {
      return Promise.resolve({ ok: true, status: 200, json: async () => OVERVIEW })
    }
    if (init?.method === 'POST' && value.includes('/api/superinvestors/refresh')) {
      return Promise.resolve({
        ok: true,
        status: 200,
        json: async () => ({ available: true, job_id: 'super-job', status: 'queued' }),
      })
    }
    if (value.includes('/api/digest/refresh/super-job')) {
      return Promise.resolve({
        ok: true,
        status: 200,
        json: async () => ({
          job_id: 'super-job',
          pipeline: 'superinvestors',
          status: 'done',
          sources: ['dataroma_rss', 'sec13f'],
          counts: {},
          errors: {},
          generated_at: '2026-08-13T10:00:00+00:00',
        }),
      })
    }
    return Promise.reject(new Error(`Unhandled fetch: ${url}`))
  })
}

describe('SuperinvestorPage', () => {
  it('explains ranked filing signals in retail-investor language', async () => {
    vi.stubGlobal('fetch', mockFetch())
    render(<SuperinvestorPage />, { wrapper: Wrapper })

    expect(await screen.findByText('DPZ')).toBeInTheDocument()
    expect(screen.getByText('Dominos Pizza Inc.')).toBeInTheDocument()
    expect(screen.getAllByText('Quarterly filing context')).toHaveLength(1)
    expect(screen.getByTestId('superinvestor-opportunity-table')).toBeInTheDocument()
    expect(screen.getByText('Quick signal guide')).toBeInTheDocument()
    expect(screen.getByText('Bought / added')).toBeInTheDocument()
    expect(screen.getByText('Filing recency')).toBeInTheDocument()
    expect(screen.getAllByText('Manager agreement').length).toBeGreaterThan(0)
    expect(screen.getAllByText('SEC confirmed').length).toBeGreaterThan(0)
    expect(screen.getAllByText('New idea').length).toBeGreaterThan(0)
    expect(screen.getAllByText('Q2 2026').length).toBeGreaterThan(0)
    expect(screen.getByText('2 managers agree')).toBeInTheDocument()
    expect(screen.getByText('1 of 2 SEC confirmed')).toBeInTheDocument()
    expect(screen.queryByText('2 new-buy signals · 2 managers agree')).not.toBeInTheDocument()

    const content = screen.getByTestId('superinvestor-content')
    expect(content.closest('[style*="max-width: 1100px"]')).toBeNull()
  })

  it('uses readable divided opportunity rows on narrower screens', async () => {
    installMatchMedia(true)
    vi.stubGlobal('fetch', mockFetch())
    render(<SuperinvestorPage />, { wrapper: Wrapper })

    const list = await screen.findByTestId('superinvestor-opportunity-list')
    expect(screen.queryByTestId('superinvestor-opportunity-table')).not.toBeInTheDocument()

    const dpz = within(list).getByTestId('superinvestor-opportunity-DPZ')
    expect(within(dpz).getByText('Dominos Pizza Inc.')).toBeInTheDocument()
    expect(within(dpz).getByText('84 / 100')).toBeInTheDocument()
    expect(within(dpz).getByText('2 new positions')).toBeInTheDocument()
    expect(within(dpz).getByText('2 managers agree')).toBeInTheDocument()
    expect(within(dpz).getByText('New idea')).toBeInTheDocument()
    expect(within(dpz).getByText('1 of 2 SEC confirmed')).toBeInTheDocument()
  })

  it('switches to portfolio overlap without hiding external opportunities from the product', async () => {
    vi.stubGlobal('fetch', mockFetch())
    render(<SuperinvestorPage />, { wrapper: Wrapper })
    await screen.findByText('DPZ')

    fireEvent.click(screen.getByRole('button', { name: 'My Portfolio' }))

    expect(await screen.findByText('Apple Inc.')).toBeInTheDocument()
    expect(screen.queryByText('Dominos Pizza Inc.')).not.toBeInTheDocument()
  })

  it('makes manager tracking and source coverage understandable', async () => {
    vi.stubGlobal('fetch', mockFetch())
    render(<SuperinvestorPage />, { wrapper: Wrapper })
    await screen.findByText('DPZ')

    fireEvent.click(screen.getByRole('button', { name: 'Managers' }))

    expect(await screen.findByText('Tracked manager sources')).toBeInTheDocument()
    expect(screen.getByText('Included')).toBeInTheDocument()
    expect(screen.getByText('Dataroma + SEC 13F')).toBeInTheDocument()
    expect(screen.getByText('Official filing checks available')).toBeInTheDocument()
    expect(screen.getByText('Signal tie-breaker')).toBeInTheDocument()
  })

  it('refreshes the independent Superinvestor pipeline', async () => {
    const fetchMock = mockFetch()
    vi.stubGlobal('fetch', fetchMock)
    render(<SuperinvestorPage />, { wrapper: Wrapper })
    await screen.findByText('DPZ')

    fireEvent.click(screen.getByTestId('superinvestor-refresh'))

    await waitFor(() =>
      expect(screen.getByText('Superinvestor sources refreshed')).toBeInTheDocument(),
    )
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining('/api/superinvestors/refresh'),
      expect.objectContaining({ method: 'POST' }),
    )
  })
})
