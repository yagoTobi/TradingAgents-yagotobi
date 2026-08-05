// PortfolioHoldingDetail — compact peek: sparkline, key metadata, subcategory selector, full-details link.
// Lot table REMOVED (T25) — lives in InstrumentLots.tsx (T24). Navigate to /portfolio/instrument/:key for full view.
// Manages its own assign loading/error state so error text is scoped inside detail-{symbol}.

import { useState, type ChangeEvent } from 'react'
import { Link } from 'react-router-dom'
import { PortfolioSparkline } from './PortfolioSparkline'
import { SEMANTIC_COLOR_CSS_VARIABLES } from '../../theme/semanticColors'
import type { Position, SubcatBucket } from './portfolioTypes'

function sixMonthsAgoIso(): string {
  const d = new Date()
  d.setMonth(d.getMonth() - 6)
  return d.toISOString().slice(0, 10)
}

interface Props {
  position: Position
  taxonomy: SubcatBucket[]
  onAssign: (instrumentKey: string, subcategoryId: number) => Promise<void>
}

export function PortfolioHoldingDetail({ position: p, taxonomy, onAssign }: Props) {
  const [assigning, setAssigning] = useState(false)
  const [assignError, setAssignError] = useState<string | null>(null)

  async function handleLocalAssign(e: ChangeEvent<HTMLSelectElement>) {
    const id = Number(e.target.value)
    if (!p.instrument_key) return
    setAssigning(true)
    setAssignError(null)
    try {
      await onAssign(p.instrument_key, id)
    } catch {
      setAssignError('Could not assign subcategory')
    } finally {
      setAssigning(false)
    }
  }

  const buyPrices = (p.lots ?? []).map((l) => l.price_native)
  const unrealizedPositive = p.unrealized_pnl_base != null && p.unrealized_pnl_base >= 0

  return (
    <div
      data-testid={`detail-${p.symbol}`}
      className="flex flex-col md:flex-row gap-4 text-xs"
    >
      {/* Chart column */}
      <div className="md:w-3/5 min-w-0">
        <PortfolioSparkline
          analystTicker={p.analyst_ticker}
          from={sixMonthsAgoIso()}
          isin={p.isin}
          buyPrices={buyPrices}
        />
      </div>

      {/* Metadata + actions column */}
      <div className="md:w-2/5 flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
          <span className="text-muted">
            First bought: <span className="text-fg">{p.first_bought ?? '—'}</span>
          </span>
          <span className="text-muted">
            Unrealized P&amp;L:{' '}
            {p.unrealized_pnl_base == null
              ? <span className="text-fg">— (cost basis)</span>
              : <span style={{ color: unrealizedPositive ? SEMANTIC_COLOR_CSS_VARIABLES.positive : SEMANTIC_COLOR_CSS_VARIABLES.negative }}>
                  {unrealizedPositive ? '+' : ''}
                  {p.unrealized_pnl_base.toLocaleString(undefined, { maximumFractionDigits: 2 })}
                </span>
            }
          </span>
        </div>

        {/* Subcategory assign selector — kept exactly as-is (locked by PortfolioSubcategories tests) */}
        {taxonomy.length > 0 && p.instrument_key && (
          <div className="flex items-center gap-2 flex-wrap mt-1">
            <label className="text-muted">Subcategory:</label>
            <select
              className="text-xs bg-surface border border-border rounded px-1.5 py-0.5 text-fg"
              value={p.subcategory?.id ?? 0}
              disabled={assigning}
              onChange={handleLocalAssign}
            >
              {taxonomy.map((b) => (
                <option key={b.id} value={b.id}>{b.label}</option>
              ))}
            </select>
            {assigning && <span className="text-xs text-muted">Saving…</span>}
            {assignError && <span className="text-xs text-negative">{assignError}</span>}
          </div>
        )}

        {/* Full-details navigation — lot table and transaction history live on the instrument page */}
        {p.instrument_key && (
          <Link
            to={`/portfolio/instrument/${encodeURIComponent(p.instrument_key)}`}
            data-testid="view-full-details"
            className="inline-flex items-center gap-1 text-xs text-accent hover:underline mt-1 self-start"
          >
            View full details →
          </Link>
        )}
      </div>
    </div>
  )
}
