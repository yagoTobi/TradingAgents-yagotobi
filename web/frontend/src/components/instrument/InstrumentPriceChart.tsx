// InstrumentPriceChart — 6-month price chart with buy-price overlays.
// Skeleton: T24 will promote the sparkline from PortfolioHoldingDetail and
// replace this placeholder with a full interactive chart.

import type { Position } from '../portfolio/portfolioTypes'

interface Props {
  readonly position: Position
}

export function InstrumentPriceChart({ position: _position }: Props) {
  return (
    <section
      data-testid="instrument-price-chart"
      aria-label="Price chart"
      className="flex flex-col gap-2"
    >
      <h2 className="text-xs font-semibold uppercase tracking-wider text-muted">
        Price history
      </h2>
      <p className="text-sm text-muted">Price chart — populated in T24.</p>
    </section>
  )
}
