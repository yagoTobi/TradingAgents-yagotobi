/// <reference types="@testing-library/jest-dom" />
import { render, screen, fireEvent } from '@testing-library/react'
import { PortfolioFreshness, STALE_THRESHOLD_MS } from '../PortfolioFreshness'

// Fix "now" so every age computation in relativeTime() is deterministic.
const FIXED_NOW = new Date('2025-06-15T12:00:00Z').getTime()

beforeAll(() => {
  Object.defineProperty(window, 'matchMedia', {
    writable: true,
    value: (query: string) => ({
      matches: false,
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    }),
  })
})

beforeEach(() => {
  vi.useFakeTimers()
  vi.setSystemTime(FIXED_NOW)
})

afterEach(() => {
  vi.useRealTimers()
})

describe('PortfolioFreshness', () => {
  it('renders nothing when asOf is undefined', () => {
    const { container } = render(<PortfolioFreshness asOf={undefined} />)
    expect(container).toBeEmptyDOMElement()
  })

  it('fresh snapshot: renders relativeTime age string with no stale warning', () => {
    // 6 hours ago — well inside the 48 h threshold
    const sixHoursAgo = new Date(FIXED_NOW - 6 * 60 * 60 * 1000).toISOString()
    render(<PortfolioFreshness asOf={sixHoursAgo} />)
    expect(screen.getByText('6 hr ago')).toBeInTheDocument()
    // stale-warning badge absent for a fresh snapshot
    expect(screen.queryByTestId('freshness-stale-warning')).not.toBeInTheDocument()
  })

  it('stale snapshot: renders warning badge once age exceeds STALE_THRESHOLD_MS', () => {
    // 1 minute past the 48 h threshold
    const staleIso = new Date(FIXED_NOW - STALE_THRESHOLD_MS - 60_000).toISOString()
    render(<PortfolioFreshness asOf={staleIso} />)
    const badge = screen.getByTestId('freshness-stale-warning')
    expect(badge).toBeInTheDocument()
    expect(badge.textContent).toMatch(/outdated/i)
  })

  it('explainer panel lists all five documented causes of IBKR discrepancy', () => {
    const asOf = new Date(FIXED_NOW - 30 * 60 * 1000).toISOString()
    render(<PortfolioFreshness asOf={asOf} />)
    const container = screen.getByTestId('portfolio-freshness')
    const text = container.textContent ?? ''
    expect(text).toMatch(/end-of-day/i)
    expect(text).toMatch(/market prices are cached/i)
    expect(text).toMatch(/cost basis fallback/i)
    expect(text).toMatch(/ledger history can drift/i)
    expect(text).toMatch(/lower bound/i)
  })

  it('explainer does not claim data is live', () => {
    const asOf = new Date(FIXED_NOW - 30 * 60 * 1000).toISOString()
    render(<PortfolioFreshness asOf={asOf} />)
    const container = screen.getByTestId('portfolio-freshness')
    // "live" as a standalone word must not appear — we must not claim real-time data
    expect(container.textContent).not.toMatch(/\blive\b/i)
  })

  it('explainer is dismissible: clicking the dismiss button removes the cause list', () => {
    const asOf = new Date(FIXED_NOW - 30 * 60 * 1000).toISOString()
    render(<PortfolioFreshness asOf={asOf} />)
    expect(screen.getByText(/numbers may differ from the IBKR app/i)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /dismiss/i }))
    expect(screen.queryByText(/numbers may differ from the IBKR app/i)).not.toBeInTheDocument()
    expect(screen.queryByText(/Flex statements are end-of-day/i)).not.toBeInTheDocument()
  })

  it('freshness row remains visible after the explainer is dismissed', () => {
    const asOf = new Date(FIXED_NOW - 30 * 60 * 1000).toISOString()
    render(<PortfolioFreshness asOf={asOf} />)
    fireEvent.click(screen.getByRole('button', { name: /dismiss/i }))
    expect(screen.getByTestId('portfolio-freshness')).toBeInTheDocument()
    expect(screen.getByText('30 min ago')).toBeInTheDocument()
  })

  it('unreconciled payload: PortfolioFreshness renders alongside the existing unreconciled banner without hiding it', () => {
    const asOf = new Date(FIXED_NOW - 30 * 60 * 1000).toISOString()
    render(
      <div>
        <PortfolioFreshness asOf={asOf} />
        {/* Simulates the existing unreconciled warning from PortfolioPage.tsx (lines 118-123) */}
        <div role="alert">Holdings match the IBKR snapshot; ledger history differs.</div>
      </div>,
    )
    expect(screen.getByTestId('portfolio-freshness')).toBeInTheDocument()
    // The existing unreconciled alert is not suppressed
    expect(screen.getByRole('alert')).toBeInTheDocument()
    expect(screen.getByRole('alert').textContent).toMatch(/ledger history differs/i)
  })
})
