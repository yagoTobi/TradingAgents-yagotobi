// ClosedPositionsTable — closed-position history grouped by subcategory (T27).
// Dense-table pattern mirroring PortfolioHoldingsTable.tsx.
// Since-exit figures are counterfactual percentages — NEVER money, visually distinct from realised P&L.

import { Fragment } from 'react'
import { AlertTriangle } from 'lucide-react'
import { SEMANTIC_COLOR_CSS_VARIABLES } from '../../theme/semanticColors'

interface SinceExit {
  pct_change: number | null
  as_of: string | null
}

export interface ClosedPosition {
  symbol: string
  asset_class: string
  episode_index: number
  entry_date: string
  entry_avg_price_native: number
  exit_date: string
  exit_avg_price_native: number
  realized_pnl_base: number
  holding_period_days: number
  since_exit?: SinceExit | null
  subcategory?: { id: number; label: string; color_hex: string } | null
}

export interface ClosedPositionsPayload {
  matching_rule: string
  view: string
  closed_positions: ClosedPosition[]
  unmatched_count: number
  available?: boolean
}

interface Props {
  payload: ClosedPositionsPayload | null
}

function fmtPeriod(days: number): string {
  if (days < 30) return `${days}d`
  if (days < 365) return `${Math.round(days / 30)}mo`
  return `${(days / 365).toFixed(1)}y`
}

function SinceExitCell({ se }: { se?: SinceExit | null }) {
  if (!se || se.pct_change == null) {
    return <span className="text-muted">—</span>
  }
  const pct = se.pct_change
  const sign = pct >= 0 ? '+' : ''
  const note = pct >= 0 ? 'missed gain' : 'avoided loss'
  return (
    <span
      className="text-xs text-muted"
      title={`As of ${se.as_of ?? '?'} — counterfactual price move since exit, not realised`}
    >
      {sign}{pct.toFixed(1)}%{' '}
      <span className="opacity-70">({note})</span>
    </span>
  )
}

export function ClosedPositionsTable({ payload }: Props) {
  if (!payload) {
    return (
      <p role="status" className="text-muted text-sm py-8 text-center">
        Loading closed positions…
      </p>
    )
  }

  if (payload.available === false) {
    return (
      <p role="status" className="text-muted text-sm py-8 text-center">
        Closed-position history is not available in cloud mode.
      </p>
    )
  }

  const positions = payload.closed_positions

  if (positions.length === 0) {
    return (
      <div className="py-12 text-center">
        <p className="text-muted text-sm">No closed positions found.</p>
        <p className="text-muted text-xs mt-1">
          Run a Flex pull and ensure there are fully-closed round-trips in the ledger.
        </p>
      </div>
    )
  }

  const grouped = new Map<
    string,
    { subcat: { id: number; label: string; color_hex: string }; rows: ClosedPosition[] }
  >()
  for (const cp of positions) {
    const sc = cp.subcategory ?? { id: 0, label: 'Unassigned', color_hex: 'var(--color-text-secondary)' }
    const key = String(sc.id)
    if (!grouped.has(key)) grouped.set(key, { subcat: sc, rows: [] })
    grouped.get(key)!.rows.push(cp)
  }

  return (
    <div>
      <div className="flex items-center gap-3 mb-3 flex-wrap">
        <span className="text-xs text-muted px-2 py-0.5 rounded border border-border bg-surface">
          {payload.matching_rule} · {payload.view} view · not tax reporting
        </span>
        {payload.unmatched_count > 0 && (
          <span role="alert" className="flex items-center gap-1 text-xs text-warning">
            <AlertTriangle size={12} />
            {payload.unmatched_count} unmatched trade{payload.unmatched_count !== 1 ? 's' : ''} excluded from history
          </span>
        )}
      </div>

      <table
        className="w-full text-sm border-separate border-spacing-0"
        aria-label="Closed positions"
      >
        <thead>
          <tr className="text-left text-xs text-muted [&>th]:border-b [&>th]:border-border">
            <th className="py-2 pr-4">Instrument</th>
            <th className="py-2 pr-4">Entry</th>
            <th className="py-2 pr-4">Exit</th>
            <th className="py-2 pr-4 text-right">Realised P&amp;L</th>
            <th className="py-2 pr-4 text-right">Period</th>
            <th
              className="py-2 text-right"
              title="Counterfactual price move since you exited — not realised P&L"
            >
              Since Exit
            </th>
          </tr>
        </thead>
        <tbody>
          {[...grouped.values()].map(({ subcat, rows }) => (
            <Fragment key={subcat.id}>
              <tr data-testid={`section-header-${subcat.id}`}>
                <td
                  colSpan={6}
                  className="py-0 px-0 bg-surface border-y border-border"
                >
                  <span className="flex items-center gap-2 px-3 py-1.5 text-xs">
                    <span
                      aria-hidden="true"
                      className="w-2.5 h-2.5 rounded-full shrink-0"
                      style={{ backgroundColor: subcat.color_hex }}
                    />
                    <span className="font-medium text-fg">{subcat.label}</span>
                    <span className="text-muted">({rows.length})</span>
                  </span>
                </td>
              </tr>
              {rows.map((cp) => {
                const rowKey = `${cp.symbol}:${cp.episode_index}`
                const pnl = cp.realized_pnl_base
                const pnlColor =
                  pnl >= 0
                    ? SEMANTIC_COLOR_CSS_VARIABLES.positive
                    : SEMANTIC_COLOR_CSS_VARIABLES.negative
                return (
                  <tr
                    key={rowKey}
                    className="[&>td]:border-b [&>td]:border-border/60 hover:bg-fg/5"
                  >
                    <td className="py-2 pr-4">
                      <span className="font-medium text-fg">{cp.symbol}</span>
                      {cp.episode_index > 1 && (
                        <span className="ml-1 text-xs text-muted">#{cp.episode_index}</span>
                      )}
                      <div className="text-xs text-muted">{cp.asset_class}</div>
                    </td>
                    <td className="py-2 pr-4 text-xs">
                      <div className="text-fg">{cp.entry_date}</div>
                      <div className="text-muted">{cp.entry_avg_price_native.toFixed(2)}</div>
                    </td>
                    <td className="py-2 pr-4 text-xs">
                      <div className="text-fg">{cp.exit_date}</div>
                      <div className="text-muted">{cp.exit_avg_price_native.toFixed(2)}</div>
                    </td>
                    <td
                      className="py-2 pr-4 text-right text-sm font-medium"
                      style={{ color: pnlColor }}
                    >
                      {pnl >= 0 ? '+' : ''}
                      {pnl.toLocaleString(undefined, { maximumFractionDigits: 0 })}
                    </td>
                    <td className="py-2 pr-4 text-right text-xs text-muted">
                      {fmtPeriod(cp.holding_period_days)}
                    </td>
                    <td className="py-2 text-right">
                      <SinceExitCell se={cp.since_exit} />
                    </td>
                  </tr>
                )
              })}
            </Fragment>
          ))}
        </tbody>
      </table>
    </div>
  )
}
