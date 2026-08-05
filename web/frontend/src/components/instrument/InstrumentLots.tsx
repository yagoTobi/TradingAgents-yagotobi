// InstrumentLots — lot-detail table grouped by trade date.
// Skeleton: T24 will promote the lot table from PortfolioHoldingDetail and
// render it here as a standalone panel.

import type { Position } from '../portfolio/portfolioTypes'

interface Props {
  readonly position: Position
}

export function InstrumentLots({ position: _position }: Props) {
  return (
    <section
      data-testid="instrument-lots"
      aria-label="Lot detail"
      className="flex flex-col gap-2"
    >
      <h2 className="text-xs font-semibold uppercase tracking-wider text-muted">
        Lots
      </h2>
      <p className="text-sm text-muted">Lot detail — populated in T24.</p>
    </section>
  )
}
