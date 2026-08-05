// InstrumentHeader — identity block: name, symbol, ISIN, exchange, subcategory badge.
// Skeleton: T24 will add sparkline, unrealised P&L, first-bought, and market stats.

import type { Position } from '../portfolio/portfolioTypes'

interface Props {
  readonly position: Position
}

export function InstrumentHeader({ position }: Props) {
  const label = position.name ?? position.symbol

  return (
    <header data-testid="instrument-header" className="flex flex-col gap-1.5">
      <h1 className="text-lg font-semibold text-fg leading-snug">{label}</h1>

      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted">
        <span>{position.symbol}</span>

        {position.analyst_ticker && position.analyst_ticker !== position.symbol && (
          <span>Ticker: <span className="text-fg">{position.analyst_ticker}</span></span>
        )}

        {position.isin && (
          <span>ISIN: <span className="text-fg">{position.isin}</span></span>
        )}

        {position.listing_exchange && (
          <span>Exchange: <span className="text-fg">{position.listing_exchange}</span></span>
        )}

        <span>
          {position.quantity.toLocaleString(undefined, { maximumFractionDigits: 4 })} shares
        </span>
      </div>

      {position.subcategory && (
        <span
          data-testid="instrument-subcategory-badge"
          className="inline-flex items-center text-xs px-2 py-0.5 rounded-full w-fit"
          style={{
            backgroundColor: position.subcategory.color_hex + '22',
            color: position.subcategory.color_hex,
          }}
        >
          {position.subcategory.label}
        </span>
      )}
    </header>
  )
}
