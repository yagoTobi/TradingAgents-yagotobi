/// <reference types="@testing-library/jest-dom" />
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { WatchlistTab } from '../WatchlistTab'
import type { WatchlistEntry } from '../../../hooks/useWatchlist'
import type { SubcatBucket, Position } from '../portfolioTypes'

const TAXONOMY: SubcatBucket[] = [
  { id: 1, label: 'Tech', color_hex: '#aabb00', sort_order: 0, is_seed: 0, deletable: 1 },
]

function makeEntry(id: number, overrides: Partial<WatchlistEntry> = {}): WatchlistEntry {
  return {
    watchlist_id: id, instrument_key: `ek::E${id}`, symbol: `SYM${id}`,
    isin: null, subcategory_id: 1, thesis_note: 'Default thesis',
    trigger_price: null, trigger_direction: null,
    created_at: 1_700_000_000, updated_at: 1_700_000_000, archived_at: null,
    ...overrides,
  }
}

function okJson(data: unknown): Promise<Response> {
  return Promise.resolve({ ok: true, json: () => Promise.resolve(data) } as Response)
}

type MockOpts = { entries?: WatchlistEntry[]; latestClose?: number | null; returnsFail?: boolean }

function setupFetch({ entries = [], latestClose = 100, returnsFail = false }: MockOpts = {}) {
  return vi.spyOn(global, 'fetch').mockImplementation((url: unknown, init?: RequestInit) => {
    const u = String(url)
    const method = ((init as RequestInit | undefined)?.method ?? 'GET').toUpperCase()
    if (u.match(/\/api\/portfolio\/watchlist\/\d+/)) {
      if (method === 'DELETE') return okJson({ ok: true })
      return okJson(entries[0] ?? makeEntry(1))
    }
    if (u.includes('/api/portfolio/watchlist')) {
      if (method === 'POST') return okJson({ ...makeEntry(99), ...(entries[0] ?? {}) })
      return okJson({ entries, total: entries.length })
    }
    if (u.includes('/api/portfolio/returns')) {
      if (returnsFail) return Promise.resolve({ ok: false, json: () => Promise.resolve({}) } as Response)
      return okJson({
        ticker: 'T', as_of: '2026-08-05', latest_close: latestClose,
        windows: {
          '1m': latestClose != null ? { pct: 1.0, start_date: '2026-07-05', start_close: 99 } : null,
          '3m': null, '1y': null,
        },
      })
    }
    return okJson({})
  })
}

function renderTab(positions: Position[] = []) {
  return render(
    <MemoryRouter>
      <WatchlistTab taxonomy={TAXONOMY} positions={positions} />
    </MemoryRouter>
  )
}

async function waitForLoad() {
  await waitFor(() => expect(screen.queryByRole('status')).not.toBeInTheDocument())
}

afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals() })

describe('WatchlistTab', () => {
  it('shows empty state when watchlist has no entries', async () => {
    setupFetch({ entries: [] })
    renderTab()
    await waitForLoad()
    expect(screen.getByText(/your watchlist is empty/i)).toBeInTheDocument()
  })

  it('renders row with thesis note and trigger price', async () => {
    const entry = makeEntry(1, { thesis_note: 'AI moat play', trigger_price: 150, trigger_direction: 'above' })
    setupFetch({ entries: [entry], latestClose: 130 })
    renderTab()
    await waitForLoad()
    expect(screen.getByText('AI moat play')).toBeInTheDocument()
    expect(screen.getByTestId('trigger-1')).toBeInTheDocument()
  })

  it('renders "held" badge when symbol matches a held position', async () => {
    const entry = makeEntry(1, { symbol: 'AAPL' })
    setupFetch({ entries: [entry] })
    const positions: Position[] = [
      { symbol: 'AAPL', asset_class: 'STK', currency: 'USD', listing_exchange: 'NASDAQ',
        quantity: 5, avg_cost_base: 150,
        value: 800, value_basis: 'market', weight_pct: 3.0, realized_pnl_ytd_base: 50,
        analyst_ticker: 'AAPL', ticker_unverified: false, name: 'Apple Inc.',
        sector: 'Technology', unrealized_pnl_base: 50, first_bought: '2026-01-01',
        lots: [], isin: 'US0378331005', instrument_key: 'US0378331005',
        subcategory: { id: 1, label: 'Tech', color_hex: '#aabb00' } },
    ]
    renderTab(positions)
    await waitForLoad()
    expect(screen.getByTestId('held-badge-1')).toBeInTheDocument()
  })

  it('does not show "held" badge when symbol is not in positions', async () => {
    const entry = makeEntry(1, { symbol: 'NVDA' })
    setupFetch({ entries: [entry] })
    renderTab([])
    await waitForLoad()
    expect(screen.queryByTestId('held-badge-1')).not.toBeInTheDocument()
  })

  it('shows crossed indicator when above-trigger price is breached', async () => {
    const entry = makeEntry(1, { trigger_price: 100, trigger_direction: 'above' })
    setupFetch({ entries: [entry], latestClose: 110 })
    renderTab()
    await waitForLoad()
    expect(screen.getByTestId('trigger-crossed-1')).toBeInTheDocument()
  })

  it('does not show crossed indicator when price is below the above-trigger', async () => {
    const entry = makeEntry(1, { trigger_price: 100, trigger_direction: 'above' })
    setupFetch({ entries: [entry], latestClose: 90 })
    renderTab()
    await waitForLoad()
    expect(screen.queryByTestId('trigger-crossed-1')).not.toBeInTheDocument()
  })

  it('shows no crossed state when trigger_price is null (no phantom crossed state)', async () => {
    const entry = makeEntry(1, { trigger_price: null, trigger_direction: null })
    setupFetch({ entries: [entry], latestClose: 9999 })
    renderTab()
    await waitForLoad()
    expect(screen.queryByTestId('trigger-1')).not.toBeInTheDocument()
    expect(screen.queryByTestId('trigger-crossed-1')).not.toBeInTheDocument()
  })

  it('shows — for price and no crossed state when price fetch fails', async () => {
    const entry = makeEntry(1, { trigger_price: 100, trigger_direction: 'above' })
    setupFetch({ entries: [entry], returnsFail: true })
    renderTab()
    await waitForLoad()
    expect(screen.queryByTestId('trigger-crossed-1')).not.toBeInTheDocument()
    const row = screen.getByTestId('watchlist-row-1')
    expect(row.textContent).toContain('—')
  })

  it('add calls POST /api/portfolio/watchlist with correct params', async () => {
    const spy = setupFetch({ entries: [] })
    const user = userEvent.setup()
    renderTab()
    await waitForLoad()

    await user.click(screen.getByRole('button', { name: /add to watchlist/i }))
    await user.type(screen.getByPlaceholderText('e.g. AAPL'), 'NVDA')
    await user.type(screen.getByPlaceholderText(/your thesis/i), 'AI chips leader')
    await user.click(screen.getByRole('button', { name: 'Save' }))

    await waitFor(() => {
      const postCall = spy.mock.calls.find(
        ([u, opts]) =>
          String(u).includes('/api/portfolio/watchlist') &&
          !String(u).match(/\/watchlist\/\d+/) &&
          (opts as RequestInit)?.method === 'POST',
      )
      expect(postCall).toBeTruthy()
      const body = JSON.parse((postCall![1] as RequestInit).body as string)
      expect(body.symbol).toBe('NVDA')
      expect(body.thesis_note).toBe('AI chips leader')
    })
  })

  it('edit calls PATCH /api/portfolio/watchlist/:id with updated fields', async () => {
    const entry = makeEntry(5, { thesis_note: 'Old thesis' })
    const spy = setupFetch({ entries: [entry] })
    const user = userEvent.setup()
    renderTab()
    await waitForLoad()

    await user.click(screen.getByRole('button', { name: 'Edit SYM5' }))
    const noteField = screen.getByPlaceholderText(/your thesis/i)
    await user.clear(noteField)
    await user.type(noteField, 'New thesis')
    await user.click(screen.getByRole('button', { name: 'Save' }))

    await waitFor(() => {
      const patchCall = spy.mock.calls.find(
        ([u, opts]) =>
          String(u).match(/\/api\/portfolio\/watchlist\/5/) &&
          (opts as RequestInit)?.method === 'PATCH',
      )
      expect(patchCall).toBeTruthy()
      const body = JSON.parse((patchCall![1] as RequestInit).body as string)
      expect(body.thesis_note).toBe('New thesis')
    })
  })

  it('delete calls DELETE /api/portfolio/watchlist/:id', async () => {
    const entry = makeEntry(7)
    const spy = setupFetch({ entries: [entry] })
    vi.stubGlobal('confirm', () => true)
    const user = userEvent.setup()
    renderTab()
    await waitForLoad()

    await user.click(screen.getByRole('button', { name: 'Delete SYM7' }))

    await waitFor(() => {
      const deleteCall = spy.mock.calls.find(
        ([u, opts]) =>
          String(u).match(/\/api\/portfolio\/watchlist\/7/) &&
          (opts as RequestInit)?.method === 'DELETE',
      )
      expect(deleteCall).toBeTruthy()
    })
  })

  it('archive calls PATCH /api/portfolio/watchlist/:id with {archived: true}', async () => {
    const entry = makeEntry(3)
    const spy = setupFetch({ entries: [entry] })
    const user = userEvent.setup()
    renderTab()
    await waitForLoad()

    await user.click(screen.getByRole('button', { name: 'Archive SYM3' }))

    await waitFor(() => {
      const patchCall = spy.mock.calls.find(
        ([u, opts]) =>
          String(u).match(/\/api\/portfolio\/watchlist\/3/) &&
          (opts as RequestInit)?.method === 'PATCH',
      )
      expect(patchCall).toBeTruthy()
      const body = JSON.parse((patchCall![1] as RequestInit).body as string)
      expect(body.archived).toBe(true)
    })
  })
})
