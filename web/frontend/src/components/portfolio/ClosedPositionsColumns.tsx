import type { ColSpec } from '../common/DenseTable'
import type { ClosedPosition } from './portfolioTypes'

export const CLOSED_POSITIONS_COLS: readonly ColSpec[] = [
  { width: '16rem', align: 'left' },
  { width: '9rem', align: 'left' },
  { width: '9rem', align: 'left' },
  { width: '10rem', align: 'right' },
  { width: '5.5rem', align: 'right' },
  { width: '11.5rem', align: 'right' },
]

export function formatHoldingPeriod(days: number): string {
  if (days < 30) return `${days}d`
  if (days < 365) return `${Math.round(days / 30)}mo`
  return `${(days / 365).toFixed(1)}y`
}

export function formatMoney(
  value: number,
  currency: string | null | undefined,
  maximumFractionDigits = 0,
  signed = false,
): string {
  const normalized = Object.is(value, -0) ? 0 : value
  const sign = signed && normalized !== 0 ? (normalized > 0 ? '+' : '-') : ''
  const amount = Math.abs(normalized).toLocaleString(undefined, {
    minimumFractionDigits: maximumFractionDigits,
    maximumFractionDigits,
  })
  return `${sign}${currency ?? 'N/A'} ${amount}`
}

export function formatAggregatePnl(rows: readonly ClosedPosition[]): string {
  const totals = new Map<string, number>()
  for (const row of rows) {
    const currency = row.base_currency ?? 'N/A'
    totals.set(
      currency,
      (totals.get(currency) ?? 0) + row.realized_pnl_base,
    )
  }
  return [...totals.entries()]
    .map(([currency, value]) => formatMoney(value, currency, 0, true))
    .join(' / ')
}

export function ClosedPositionsHeader() {
  const shared = 'sticky top-0 z-30 h-9 px-2 uppercase text-fg bg-surface border-b border-border'
  return (
    <tr className="sticky top-0 z-30 text-xs">
      <th
        scope="col"
        className={`${shared} left-0 z-40 text-left border-r`}
      >
        Instrument
      </th>
      <th scope="col" className={`${shared} text-left`}>Entry</th>
      <th scope="col" className={`${shared} text-left`}>Exit</th>
      <th scope="col" className={`${shared} text-right`}>Realised P&amp;L</th>
      <th scope="col" className={`${shared} text-right`}>Period</th>
      <th
        scope="col"
        className={`${shared} text-right`}
        title="Counterfactual price move since exit, not realised P&L"
      >
        Since Exit
      </th>
    </tr>
  )
}
