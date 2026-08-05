/// <reference types="@testing-library/jest-dom" />
import { render, screen } from '@testing-library/react'
import { PortfolioCashSummary } from '../PortfolioCashSummary'
import type { CashSummary } from '../portfolioTypes'

const CONFIDENT: CashSummary = {
  by_currency: [
    { currency: 'EUR', amount: 1000 },
    { currency: 'USD', amount: 500 },
  ],
  base_currency: 'EUR',
  total_base: 1450,
  basis: 'confident',
  degraded_currencies: [],
}

const DEGRADED: CashSummary = {
  by_currency: [
    { currency: 'EUR', amount: 3169398.42 },
    { currency: 'USD', amount: 397022.77 },
  ],
  base_currency: 'EUR',
  total_base: 3239111.54,
  basis: 'degraded',
  degraded_currencies: ['USD'],
}

describe('PortfolioCashSummary', () => {
  it('renders native per-currency figures and the base total (confident)', () => {
    render(<PortfolioCashSummary cash={CONFIDENT} />)
    const card = screen.getByTestId('cash-summary')
    expect(card.textContent).toContain('\u20ac1,000')
    expect(card.textContent).toContain('$500')
    expect(card.textContent).toContain('base')
  })

  it('does not flag confident cash: no warning badge and no >= prefix', () => {
    render(<PortfolioCashSummary cash={CONFIDENT} />)
    const card = screen.getByTestId('cash-summary')
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
    expect(card.textContent).not.toContain('\u2265')
  })

  it('renders degraded cash distinctly: >= prefix and a warning badge naming the currency', () => {
    render(<PortfolioCashSummary cash={DEGRADED} />)
    const card = screen.getByTestId('cash-summary')
    expect(screen.getByRole('status')).toBeInTheDocument()
    expect(card.textContent).toContain('\u2265')
    expect(card.textContent).toMatch(/missing FX/i)
    expect(card.textContent).toContain('USD')
    expect(card.textContent).toContain('\u20ac3,169,398')
  })

  it('makes a degraded (unknown) figure look different from a confident zero', () => {
    const { unmount } = render(<PortfolioCashSummary cash={DEGRADED} />)
    expect(screen.getByRole('status')).toBeInTheDocument()
    unmount()

    render(
      <PortfolioCashSummary
        cash={{ ...CONFIDENT, by_currency: [{ currency: 'EUR', amount: 0 }], total_base: 0 }}
      />,
    )
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
    expect(screen.getByTestId('cash-summary').textContent).not.toContain('\u2265')
  })
})
