/// <reference types="@testing-library/jest-dom" />
import { render, screen, waitFor } from '@testing-library/react'
import { ThemeProvider } from '../../../context/ThemeContext'
import { InstrumentReturnWindows } from '../InstrumentReturnWindows'
import { InstrumentLots } from '../InstrumentLots'
import { InstrumentTransactions } from '../InstrumentTransactions'
import type { Position } from '../../portfolio/portfolioTypes'

vi.mock('recharts', () => ({
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => <>{children}</>,
  LineChart: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  Line: () => null,
  XAxis: () => null,
  YAxis: () => null,
  Tooltip: () => null,
  ReferenceLine: () => null,
}))

beforeEach(() => {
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
afterEach(() => { vi.restoreAllMocks() })

function Wrap({ children }: { children: React.ReactNode }) {
  return <ThemeProvider>{children}</ThemeProvider>
}

const NULL_WINDOWS = { '5d': null, '2w': null, '1m': null, '3m': null, '6m': null, '1y': null, '3y': null, '5y': null }

const SAMPLE_POSITION: Position = {
  symbol: 'AAPL', asset_class: 'STK', quantity: 10, avg_cost_base: 150,
  value: 1800, value_basis: 'market', weight_pct: 100, realized_pnl_ytd_base: 0,
  analyst_ticker: 'AAPL', ticker_unverified: false, isin: 'US0378331005',
  instrument_key: 'US0378331005',
  lots: [
    { trade_dt: '2025-06-01', quantity: 10, price_native: 150.0, currency: 'USD' },
  ],
}

// ── InstrumentReturnWindows ───────────────────────────────────────────────────

describe('InstrumentReturnWindows', () => {
  it('renders 8 window cells while loading', () => {
    vi.stubGlobal('fetch', vi.fn().mockReturnValue(new Promise(() => {})))
    render(
      <Wrap>
        <InstrumentReturnWindows instrumentKey="US0378331005" ticker="AAPL" isin="US0378331005" />
      </Wrap>,
    )
    expect(screen.getByTestId('instrument-return-windows')).toBeInTheDocument()
    for (const key of ['5d', '2w', '1m', '3m', '6m', '1y', '3y', '5y']) {
      expect(screen.getByTestId(`return-window-${key}`)).toBeInTheDocument()
    }
  })

  it('null windows render as "—" never "0"', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        ticker: 'AAPL', as_of: '2026-08-05', latest_close: 200, windows: NULL_WINDOWS,
      }),
    } as Response))
    render(
      <Wrap>
        <InstrumentReturnWindows instrumentKey="US0378331005" ticker="AAPL" />
      </Wrap>,
    )
    await waitFor(() => expect(screen.getAllByText('—').length).toBeGreaterThanOrEqual(8))
    expect(screen.queryByText('0')).not.toBeInTheDocument()
    expect(screen.queryByText('0.00%')).not.toBeInTheDocument()
  })

  it('positive pct shows a "+" prefix', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        ticker: 'AAPL', as_of: '2026-08-05', latest_close: 200,
        windows: { ...NULL_WINDOWS, '5d': { pct: 2.5, start_date: '2026-07-29', start_close: 195 } },
      }),
    } as Response))
    render(<Wrap><InstrumentReturnWindows instrumentKey="US0378331005" ticker="AAPL" /></Wrap>)
    await waitFor(() => expect(screen.getByText('+2.50%')).toBeInTheDocument())
  })

  it('negative pct shows no "+" prefix', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        ticker: 'AAPL', as_of: '2026-08-05', latest_close: 200,
        windows: { ...NULL_WINDOWS, '1m': { pct: -1.23, start_date: '2026-07-05', start_close: 202.5 } },
      }),
    } as Response))
    render(<Wrap><InstrumentReturnWindows instrumentKey="US0378331005" ticker="AAPL" /></Wrap>)
    await waitFor(() => expect(screen.getByText('-1.23%')).toBeInTheDocument())
  })

  it('fetch failure shows degraded state not a crash', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('network error')))
    render(<Wrap><InstrumentReturnWindows instrumentKey="US0378331005" ticker="AAPL" /></Wrap>)
    await waitFor(() => expect(screen.getByTestId('return-windows-failed')).toBeInTheDocument())
    expect(screen.getByTestId('instrument-return-windows')).toBeInTheDocument()
  })

  it('labels clearly state "Instrument price return"', () => {
    vi.stubGlobal('fetch', vi.fn().mockReturnValue(new Promise(() => {})))
    render(<Wrap><InstrumentReturnWindows instrumentKey="US0378331005" ticker="AAPL" /></Wrap>)
    expect(screen.getByText(/instrument price return/i)).toBeInTheDocument()
  })
})

// ── InstrumentLots ───────────────────────────────────────────────────────────

describe('InstrumentLots', () => {
  it('renders data-testid and lot rows', () => {
    render(<Wrap><InstrumentLots position={SAMPLE_POSITION} /></Wrap>)
    expect(screen.getByTestId('instrument-lots')).toBeInTheDocument()
    expect(screen.getByText('2025-06-01')).toBeInTheDocument()
  })

  it('shows no-lot message when lots are empty', () => {
    const noLots: Position = { ...SAMPLE_POSITION, lots: [] }
    render(<Wrap><InstrumentLots position={noLots} /></Wrap>)
    expect(screen.getByText(/no lot detail available/i)).toBeInTheDocument()
  })

  it('shows no-lot message when lots field is undefined', () => {
    const noLots: Position = { ...SAMPLE_POSITION, lots: undefined }
    render(<Wrap><InstrumentLots position={noLots} /></Wrap>)
    expect(screen.getByText(/no lot detail available/i)).toBeInTheDocument()
  })

  it('two lots on different dates show a total row', () => {
    const twoLots: Position = {
      ...SAMPLE_POSITION,
      lots: [
        { trade_dt: '2025-01-10', quantity: 5, price_native: 140.0, currency: 'USD' },
        { trade_dt: '2025-06-01', quantity: 5, price_native: 160.0, currency: 'USD' },
      ],
    }
    render(<Wrap><InstrumentLots position={twoLots} /></Wrap>)
    expect(screen.getByText('Total')).toBeInTheDocument()
  })

  it('single lot does not show a total row', () => {
    render(<Wrap><InstrumentLots position={SAMPLE_POSITION} /></Wrap>)
    expect(screen.queryByText('Total')).not.toBeInTheDocument()
  })
})

// ── InstrumentTransactions ────────────────────────────────────────────────────

describe('InstrumentTransactions', () => {
  it('shows loading indicator while fetching', async () => {
    vi.stubGlobal('fetch', vi.fn().mockReturnValue(new Promise(() => {})))
    render(<Wrap><InstrumentTransactions instrumentKey="US0378331005" /></Wrap>)
    expect(screen.getByTestId('transactions-loading')).toBeInTheDocument()
  })

  it('shows empty message when no trades or actions exist', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ instrument_key: 'US0378331005', trades: [], corporate_actions: [] }),
    } as Response))
    render(<Wrap><InstrumentTransactions instrumentKey="US0378331005" /></Wrap>)
    await waitFor(() => expect(screen.getByTestId('transactions-empty')).toBeInTheDocument())
  })

  it('renders trades table when trades are present', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        instrument_key: 'US0378331005',
        trades: [
          { trade_dt: '2025-06-01', buy_sell: 'BUY', quantity_signed: 10,
            trade_price: 150, currency: 'USD', proceeds: 1500, ib_commission: -1.5 },
        ],
        corporate_actions: [],
      }),
    } as Response))
    render(<Wrap><InstrumentTransactions instrumentKey="US0378331005" /></Wrap>)
    await waitFor(() => expect(screen.getByTestId('trades-table')).toBeInTheDocument())
    expect(screen.getByText('2025-06-01')).toBeInTheDocument()
    expect(screen.getByText('BUY')).toBeInTheDocument()
  })

  it('renders corporate actions table when actions are present', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        instrument_key: 'US0378331005',
        trades: [],
        corporate_actions: [
          { ex_date: '2025-09-15', action_type: 'DIV', description: 'Cash dividend',
            quantity_delta: null, cash_delta: 25.0, currency: 'USD' },
        ],
      }),
    } as Response))
    render(<Wrap><InstrumentTransactions instrumentKey="US0378331005" /></Wrap>)
    await waitFor(() => expect(screen.getByTestId('corporate-actions-table')).toBeInTheDocument())
    expect(screen.getByText('DIV')).toBeInTheDocument()
    expect(screen.getByText('Cash dividend')).toBeInTheDocument()
  })

  it('shows degraded panel on fetch failure — not a broken page', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('timeout')))
    render(<Wrap><InstrumentTransactions instrumentKey="US0378331005" /></Wrap>)
    await waitFor(() => expect(screen.getByTestId('transactions-failed')).toBeInTheDocument())
    expect(screen.getByTestId('instrument-transactions')).toBeInTheDocument()
    expect(screen.queryByTestId('trades-table')).not.toBeInTheDocument()
  })

  it('URL-encodes the instrument key with colon in the fetch', () => {
    const calls: string[] = []
    vi.stubGlobal('fetch', vi.fn().mockImplementation((url: string) => {
      calls.push(String(url))
      return new Promise(() => {})
    }))
    render(<Wrap><InstrumentTransactions instrumentKey="SYM:AAPL" /></Wrap>)
    expect(calls.some((u) => u.includes('SYM%3AAAPL'))).toBe(true)
    expect(calls.some((u) => u.includes('SYM:AAPL') && !u.includes('%3A'))).toBe(false)
  })
})
