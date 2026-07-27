/// <reference types="@testing-library/jest-dom" />
import { render, screen, waitFor, fireEvent } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { ThemeProvider } from '../../context/ThemeContext'
import PortfolioPage, { __resetPortfolioPageCache } from '../PortfolioPage'

type ChartChildrenProps = { readonly children?: React.ReactNode }
type PieProps = ChartChildrenProps & { readonly stroke?: string }
type CellProps = { readonly fill?: string }
type LineProps = { readonly stroke?: string }
type ReferenceLineProps = { readonly stroke?: string }

const SVG_PAINT_ATTRIBUTES = ['fill', 'stroke'] as const

vi.mock('recharts', () => ({
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => <>{children}</>,
  PieChart: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="pie-chart">{children}</div>
  ),
  Pie: ({ children, stroke }: PieProps) => (
    <svg data-testid="allocation-svg">
      <g data-testid="allocation-pie" stroke={stroke}>{children}</g>
    </svg>
  ),
  Cell: ({ fill }: CellProps) => <path data-testid="allocation-cell" fill={fill} />,
  Tooltip: () => null,
  Legend: () => null,
  LineChart: ({ children }: { children: React.ReactNode }) => <svg data-testid="sparkline-svg">{children}</svg>,
  Line: ({ stroke }: LineProps) => <path data-testid="sparkline-line" stroke={stroke} />,
  XAxis: () => null,
  YAxis: () => null,
  ReferenceLine: ({ stroke }: ReferenceLineProps) => <line data-testid="reference-line" stroke={stroke} />,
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

function Wrapper({ children }: { children: React.ReactNode }) {
  return <ThemeProvider><MemoryRouter>{children}</MemoryRouter></ThemeProvider>
}

function svgPaintAttributeValues(container: HTMLElement): string[] {
  return Array.from(container.querySelectorAll('svg *')).flatMap((element) =>
    SVG_PAINT_ATTRIBUTES.flatMap((attribute) => {
      const value = element.getAttribute(attribute)
      return value === null ? [] : [value]
    }),
  )
}

function expectNoUnresolvedSvgPaintVariables(container: HTMLElement) {
  const unresolvedValues = svgPaintAttributeValues(container).filter((value) => /^var\(/.test(value))
  expect(unresolvedValues).toEqual([])
}

const CHART_PORTFOLIO = {
  reconciled: true,
  account_id: 'U999',
  as_of_date: '2026-07-18',
  nav_eur: 50000,
  nav_basis: 'market',
  positions: [
    {
      symbol: 'MSFT',
      name: 'MICROSOFT CORP',
      listing_exchange: 'NASDAQ',
      asset_class: 'STK',
      quantity: 10,
      avg_cost_base: 420,
      value: 45000,
      value_basis: 'market',
      weight_pct: 90.0,
      realized_pnl_ytd_base: 200,
      analyst_ticker: 'MSFT',
      ticker_unverified: false,
      unrealized_pnl_base: 800,
      first_bought: '2025-11-18',
      lots: [],
    },
    {
      symbol: 'XMK9',
      name: 'SOME GETTEX FUND',
      listing_exchange: 'GETTEX',
      asset_class: 'ETF',
      quantity: 5,
      avg_cost_base: 100,
      value: 5000,
      value_basis: 'market',
      weight_pct: 10.0,
      realized_pnl_ytd_base: 0,
      analyst_ticker: 'XMK9',
      ticker_unverified: false,
      unrealized_pnl_base: null,
      first_bought: null,
      lots: [],
    },
  ],
  allocation_by_asset_class: [
    { asset_class: 'STK', value: 45000, weight_pct: 90.0 },
    { asset_class: 'ETF', value: 5000, weight_pct: 10.0 },
  ],
}

function stubFetch(
  portfolio = CHART_PORTFOLIO,
  historyPoints: { date: string; close: number }[] = [
    { date: '2025-11-18', close: 420 },
    { date: '2026-07-18', close: 450 },
  ],
) {
  vi.stubGlobal('fetch', vi.fn().mockImplementation((url: string) => {
    const u = String(url)
    if (u.includes('/api/portfolio/history')) {
      return Promise.resolve({ ok: true, json: async () => ({ ticker: '', points: historyPoints }) })
    }
    if (u.includes('/api/portfolio/refresh')) {
      return Promise.resolve({ ok: true, json: async () => ({ available: false }) })
    }
    if (u.includes('/api/portfolio')) {
      return Promise.resolve({ ok: true, json: async () => portfolio })
    }
    return Promise.reject(new Error(`Unhandled fetch: ${url}`))
  }))
}

describe('PortfolioChart', () => {
  it('sticky header present', async () => {
    stubFetch()
    const { container } = render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText('MICROSOFT CORP')).toBeInTheDocument())
    const holdingsTable = container.querySelector('table[aria-label="Portfolio holdings"]')!
    expect(holdingsTable).not.toBeNull()
    const theadRow = holdingsTable.querySelector('thead tr')!
    expect(theadRow).not.toBeNull()
    expect(theadRow.className).toContain('sticky')
    expect(theadRow.className).toContain('top-0')
  })

  it('no sparkline when collapsed', async () => {
    stubFetch()
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText('MICROSOFT CORP')).toBeInTheDocument())
    expect(screen.queryByTestId('sparkline')).toBeNull()
    expect(screen.queryByTestId('sparkline-loading')).toBeNull()
    expect(screen.queryByTestId('sparkline-empty')).toBeNull()
  })

  it('sparkline renders on expand for mapped symbol', async () => {
    stubFetch()
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText('MICROSOFT CORP')).toBeInTheDocument())

    fireEvent.click(screen.getByRole('button', { name: /toggle msft details/i }))

    await waitFor(() => expect(screen.getByTestId('sparkline')).toBeInTheDocument())
  })

  it('renders chart SVG paint attributes as concrete colour values', async () => {
    stubFetch()
    const { container } = render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText('MICROSOFT CORP')).toBeInTheDocument())

    fireEvent.click(screen.getByRole('button', { name: /toggle msft details/i }))

    await waitFor(() => expect(screen.getByTestId('sparkline')).toBeInTheDocument())
    expectNoUnresolvedSvgPaintVariables(container)
  })

  it('sparkline empty state for unmapped exchange with no history', async () => {
    stubFetch(CHART_PORTFOLIO, [])
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText('SOME GETTEX FUND')).toBeInTheDocument())

    fireEvent.click(screen.getByRole('button', { name: /toggle xmk9 details/i }))

    await waitFor(() => expect(screen.getByTestId('detail-XMK9')).toBeInTheDocument())
    await waitFor(() => expect(screen.getByTestId('sparkline-empty')).toBeInTheDocument())
    expect(screen.queryByTestId('tv-chart')).toBeNull()
    expect(screen.queryByText('Chart unavailable for this listing.')).toBeNull()
  })

  it('sparkline unmounts on collapse', async () => {
    stubFetch()
    render(<PortfolioPage />, { wrapper: Wrapper })
    await waitFor(() => expect(screen.getByText('MICROSOFT CORP')).toBeInTheDocument())

    const toggleBtn = screen.getByRole('button', { name: /toggle msft details/i })
    fireEvent.click(toggleBtn)
    await waitFor(() => expect(screen.getByTestId('sparkline')).toBeInTheDocument())

    fireEvent.click(toggleBtn)
    await waitFor(() => expect(screen.queryByTestId('sparkline')).toBeNull())
  })
})
