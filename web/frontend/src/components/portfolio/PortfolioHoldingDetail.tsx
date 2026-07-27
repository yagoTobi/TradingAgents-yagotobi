// PortfolioHoldingDetail — expanded row: sparkline + lot table + subcategory selector.
// Manages its own assign loading/error state so error text is scoped inside detail-{symbol}.

import { useState, type ChangeEvent } from 'react'
import { PortfolioSparkline } from './PortfolioSparkline'
import { SEMANTIC_COLOR_CSS_VARIABLES } from '../../theme/semanticColors'
import type { Position, SubcatBucket, LotGroup, Lot } from './portfolioTypes'

function groupLotsByDate(lots: Lot[]): LotGroup[] {
  const byDate = new Map<string, { qty: number; cost: number; currency: string }>()
  for (const lot of lots) {
    const key = lot.trade_dt || '—'
    const acc = byDate.get(key) ?? { qty: 0, cost: 0, currency: lot.currency }
    acc.qty += lot.quantity
    acc.cost += lot.quantity * lot.price_native
    acc.currency = lot.currency
    byDate.set(key, acc)
  }
  return [...byDate.entries()]
    .map(([date, a]) => ({ date, quantity: a.qty, avgPrice: a.qty ? a.cost / a.qty : 0, currency: a.currency }))
    .sort((a, b) => a.date.localeCompare(b.date))
}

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

  const lots = p.lots ?? []
  const lotGroups = lots.length > 0 ? groupLotsByDate(lots) : []
  const buyPrices = lots.map((l) => l.price_native)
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

      {/* Metadata + lots column */}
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

        {/* Subcategory assign selector */}
        {taxonomy.length > 0 && p.instrument_key && (
          <div className="flex items-center gap-2 flex-wrap mt-1">
            <label className="text-muted">Subcategory:</label>
            <select
              className="text-xs bg-surface border border-border-neutral rounded px-1.5 py-0.5 text-fg"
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

        {/* Lot detail table */}
        {lotGroups.length === 0 ? (
          <span className="text-muted">No lot detail available.</span>
        ) : (() => {
          const totalQty = lotGroups.reduce((s, g) => s + g.quantity, 0)
          const totalCost = lotGroups.reduce((s, g) => s + g.quantity * g.avgPrice, 0)
          const ccy = lotGroups[0]?.currency ?? ''
          const qtyFmt = (n: number) => n.toLocaleString(undefined, { maximumFractionDigits: 4 })
          const priceFmt = (n: number) => n.toLocaleString(undefined, { maximumFractionDigits: 4 })
          const costFmt = (n: number) => n.toLocaleString(undefined, { maximumFractionDigits: 2 })
          return (
            <table className="w-full border-collapse">
              <thead>
                <tr className="text-left text-xs uppercase tracking-wider text-muted border-b border-border-neutral">
                  <th className="py-1 pr-3 font-medium">Date</th>
                  <th className="py-1 pr-3 font-medium text-right">Qty</th>
                  <th className="py-1 pr-3 font-medium text-right">Avg Price</th>
                  <th className="py-1 font-medium text-right">Cost</th>
                </tr>
              </thead>
              <tbody>
                {lotGroups.map((g) => (
                  <tr key={g.date} className="border-b border-border-neutral/40">
                    <td className="py-1 pr-3 text-fg">{g.date}</td>
                    <td className="py-1 pr-3 text-right text-fg">{qtyFmt(g.quantity)}</td>
                    <td className="py-1 pr-3 text-right text-fg">{priceFmt(g.avgPrice)}</td>
                    <td className="py-1 text-right text-fg">{costFmt(g.quantity * g.avgPrice)} {g.currency}</td>
                  </tr>
                ))}
              </tbody>
              {lotGroups.length > 1 && (
                <tfoot>
                  <tr className="text-fg font-semibold">
                    <td className="py-1 pr-3">Total</td>
                    <td className="py-1 pr-3 text-right">{qtyFmt(totalQty)}</td>
                    <td className="py-1 pr-3 text-right">{priceFmt(totalQty ? totalCost / totalQty : 0)}</td>
                    <td className="py-1 text-right">{costFmt(totalCost)} {ccy}</td>
                  </tr>
                </tfoot>
              )}
            </table>
          )
        })()}
      </div>
    </div>
  )
}
