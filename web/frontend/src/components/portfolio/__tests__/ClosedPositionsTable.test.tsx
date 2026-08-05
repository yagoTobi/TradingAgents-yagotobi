/// <reference types="@testing-library/jest-dom" />
import { render, screen } from '@testing-library/react'
import { ClosedPositionsTable, type ClosedPositionsPayload } from '../ClosedPositionsTable'

const AAPL_ROW = {
  symbol: 'AAPL',
  asset_class: 'STK',
  episode_index: 1,
  entry_date: '2024-01-02',
  entry_avg_price_native: 150.0,
  exit_date: '2024-06-01',
  exit_avg_price_native: 180.0,
  realized_pnl_base: 300.0,
  holding_period_days: 150,
  since_exit: null,
  subcategory: { id: 1, label: 'US Equities', color_hex: '#4f8ef7' },
}

const MSFT_ROW = {
  symbol: 'MSFT',
  asset_class: 'STK',
  episode_index: 1,
  entry_date: '2023-03-01',
  entry_avg_price_native: 250.0,
  exit_date: '2023-09-01',
  exit_avg_price_native: 320.0,
  realized_pnl_base: 700.0,
  holding_period_days: 184,
  since_exit: { pct_change: 15.3, as_of: '2024-12-01' },
  subcategory: { id: 2, label: 'Tech', color_hex: '#f7954f' },
}

const SAMPLE: ClosedPositionsPayload = {
  matching_rule: 'FIFO',
  view: 'management',
  unmatched_count: 0,
  closed_positions: [AAPL_ROW, MSFT_ROW],
}

describe('ClosedPositionsTable', () => {
  it('renders all six required fields for each row', () => {
    render(<ClosedPositionsTable payload={SAMPLE} />)

    expect(screen.getByText('AAPL')).toBeInTheDocument()
    expect(screen.getByText('2024-01-02')).toBeInTheDocument()
    expect(screen.getByText('150.00')).toBeInTheDocument()
    expect(screen.getByText('2024-06-01')).toBeInTheDocument()
    expect(screen.getByText('180.00')).toBeInTheDocument()
    expect(screen.getByText('5mo')).toBeInTheDocument()
  })

  it('groups rows by subcategory bucket with section header per bucket', () => {
    render(<ClosedPositionsTable payload={SAMPLE} />)

    expect(screen.getByTestId('section-header-1')).toBeInTheDocument()
    expect(screen.getByTestId('section-header-2')).toBeInTheDocument()
    expect(screen.getByText('US Equities')).toBeInTheDocument()
    expect(screen.getByText('Tech')).toBeInTheDocument()
  })

  it('shows FIFO and management-view label sourced from payload fields', () => {
    render(<ClosedPositionsTable payload={SAMPLE} />)
    const disclaimer = screen.getByText(/FIFO.*management view.*not tax reporting/i)
    expect(disclaimer).toBeInTheDocument()
  })

  it('shows empty state — not a broken table — when closed_positions is empty', () => {
    render(<ClosedPositionsTable payload={{ ...SAMPLE, closed_positions: [] }} />)
    expect(screen.getByText(/no closed positions/i)).toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })

  it('shows unmatched-trade warning when unmatched_count is non-zero', () => {
    render(<ClosedPositionsTable payload={{ ...SAMPLE, unmatched_count: 30 }} />)
    expect(screen.getByRole('alert')).toBeInTheDocument()
    expect(screen.getByText(/30 unmatched/i)).toBeInTheDocument()
  })

  it('does not show unmatched warning when count is zero', () => {
    render(<ClosedPositionsTable payload={SAMPLE} />)
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('shows — for since-exit when pct_change is null (not rendered as 0%)', () => {
    render(<ClosedPositionsTable payload={SAMPLE} />)
    const dashes = screen.getAllByText('—')
    expect(dashes.length).toBeGreaterThan(0)
    expect(screen.queryByText('0%')).not.toBeInTheDocument()
  })

  it('renders counterfactual framing for since-exit (not money)', () => {
    render(<ClosedPositionsTable payload={SAMPLE} />)
    expect(screen.getByText(/missed gain|avoided loss/i)).toBeInTheDocument()
    expect(screen.queryByText(/€15|€0\.15/)).not.toBeInTheDocument()
  })

  it('shows cloud-unavailable message when available is false', () => {
    render(
      <ClosedPositionsTable payload={{ ...SAMPLE, available: false, closed_positions: [] }} />,
    )
    expect(screen.getByText(/not available in cloud mode/i)).toBeInTheDocument()
  })

  it('does not render a symbol absent from closed_positions', () => {
    render(<ClosedPositionsTable payload={SAMPLE} />)
    expect(screen.queryByText('TSLA')).not.toBeInTheDocument()
  })

  it('renders loading state when payload is null', () => {
    render(<ClosedPositionsTable payload={null} />)
    expect(screen.getByRole('status')).toBeInTheDocument()
    expect(screen.getByText(/loading closed positions/i)).toBeInTheDocument()
  })
})
