// InstrumentLots — lot-detail table grouped by trade date.
// Logic adapted from PortfolioHoldingDetail.tsx (READ ONLY — T25 demotes it).
// Groups individual lots by trade date; shows Date / Qty / Avg Price / Cost.
// Renders nothing (no empty-section noise) when there are no lots.

import type { Position, LotGroup, Lot } from '../portfolio/portfolioTypes'
import { DenseTable } from '../common/DenseTable'
import type { ColSpec } from '../common/DenseTable'

const LOTS_COLS: readonly ColSpec[] = [
  { width: '28%', align: 'left' },
  { width: '22%', align: 'right' },
  { width: '25%', align: 'right' },
  { width: '25%', align: 'right' },
]

function groupLotsByDate(lots: Lot[]): LotGroup[] {
  const byDate = new Map<string, { qty: number; cost: number; currency: string }>()
  for (const lot of lots) {
    const key = lot.trade_dt || '—'
    const currency = lot.currency ?? ''
    const acc = byDate.get(key) ?? { qty: 0, cost: 0, currency }
    acc.qty += lot.quantity
    acc.cost += lot.quantity * lot.price_native
    acc.currency = currency
    byDate.set(key, acc)
  }
  return [...byDate.entries()]
    .map(([date, a]) => ({
      date,
      quantity: a.qty,
      avgPrice: a.qty ? a.cost / a.qty : 0,
      currency: a.currency,
    }))
    .sort((a, b) => a.date.localeCompare(b.date))
}

interface Props {
  readonly position: Position
}

export function InstrumentLots({ position }: Props) {
  const lots = position.lots ?? []
  const groups = lots.length > 0 ? groupLotsByDate(lots) : []

  const qtyFmt = (n: number) => n.toLocaleString(undefined, { maximumFractionDigits: 4 })
  const priceFmt = (n: number) => n.toLocaleString(undefined, { maximumFractionDigits: 4 })
  const costFmt = (n: number) => n.toLocaleString(undefined, { maximumFractionDigits: 2 })

  const totalQty = groups.reduce((s, g) => s + g.quantity, 0)
  const totalCost = groups.reduce((s, g) => s + g.quantity * g.avgPrice, 0)
  const ccy = groups[0]?.currency ?? ''

  return (
    <section
      data-testid="instrument-lots"
      aria-label="Lot detail"
      className="flex flex-col gap-2"
    >
      <h2 className="text-xs font-semibold uppercase tracking-wider text-muted">Lots</h2>

      {groups.length === 0 ? (
        <span className="text-xs text-muted">No lot detail available.</span>
      ) : (
        <DenseTable cols={LOTS_COLS} aria-label="Lot detail">
          <thead>
            <tr className="text-left uppercase tracking-wider text-muted [&>th]:border-b [&>th]:border-border">
              <th className="py-1 pr-3 font-medium">Date</th>
              <th className="py-1 pr-3 font-medium text-right">Qty</th>
              <th className="py-1 pr-3 font-medium text-right">Avg Price</th>
              <th className="py-1 font-medium text-right">Cost</th>
            </tr>
          </thead>
          <tbody>
            {groups.map((g) => (
              <tr key={g.date} className="[&>td]:border-b [&>td]:border-border/40">
                <td className="py-1 pr-3 text-fg">{g.date}</td>
                <td className="py-1 pr-3 text-right text-fg">{qtyFmt(g.quantity)}</td>
                <td className="py-1 pr-3 text-right text-fg">{priceFmt(g.avgPrice)}</td>
                <td className="py-1 text-right text-fg">
                  {costFmt(g.quantity * g.avgPrice)} {g.currency}
                </td>
              </tr>
            ))}
          </tbody>
          {groups.length > 1 && (
            <tfoot>
              <tr className="text-fg font-semibold [&>td]:border-t [&>td]:border-border">
                <td className="py-1 pr-3">Total</td>
                <td className="py-1 pr-3 text-right">{qtyFmt(totalQty)}</td>
                <td className="py-1 pr-3 text-right">
                  {priceFmt(totalQty ? totalCost / totalQty : 0)}
                </td>
                <td className="py-1 text-right">{costFmt(totalCost)} {ccy}</td>
              </tr>
            </tfoot>
          )}
        </DenseTable>
      )}
    </section>
  )
}
