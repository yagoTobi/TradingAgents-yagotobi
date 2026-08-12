// ClosedPositionsTable — closed-position history grouped by subcategory (T27).
// Dense-table pattern mirroring PortfolioHoldingsTable.tsx.
// Since-exit figures are counterfactual percentages — NEVER money, visually distinct from realised P&L.

import { Fragment, useState } from 'react'
import { AlertTriangle, ChevronDown, ChevronRight } from 'lucide-react'
import { ClosedPositionSinceExitChart } from './ClosedPositionSinceExitChart'
import { DenseTable } from '../common/DenseTable'
import {
  CLOSED_POSITIONS_COLS,
  ClosedPositionsHeader,
  formatAggregatePnl,
  formatHoldingPeriod,
  formatMoney,
} from './ClosedPositionsColumns'
import type {
  ClosedPosition,
  ClosedPositionsPayload,
} from './portfolioTypes'

export type { ClosedPosition, ClosedPositionsPayload } from './portfolioTypes'

interface Props {
  payload: ClosedPositionsPayload | null
}

export function ClosedPositionsTable({ payload }: Props) {
  const [collapsedGroups, setCollapsedGroups] = useState<Set<string>>(() => new Set())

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
  for (const group of grouped.values()) {
    group.rows.sort((a, b) => {
      const byExitDate = b.exit_date.localeCompare(a.exit_date)
      if (byExitDate !== 0) return byExitDate
      return b.episode_index - a.episode_index
    })
  }

  function toggleGroup(key: string) {
    setCollapsedGroups((current) => {
      const next = new Set(current)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })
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

      <DenseTable
        cols={CLOSED_POSITIONS_COLS}
        aria-label="Closed positions"
        preserveFixedWidths
      >
        <thead>
          <ClosedPositionsHeader />
        </thead>
        <tbody>
          {[...grouped.values()].map(({ subcat, rows }) => (
            <Fragment key={subcat.id}>
              <tr data-testid={`section-header-${subcat.id}`}>
                <td
                  colSpan={3}
                  className="p-0 bg-surface border-b border-border"
                >
                  <button
                    type="button"
                    aria-expanded={!collapsedGroups.has(String(subcat.id))}
                    onClick={() => toggleGroup(String(subcat.id))}
                    className="flex h-8 w-full items-center gap-2 px-2 text-xs text-left hover:bg-fg/5"
                  >
                    {collapsedGroups.has(String(subcat.id))
                      ? <ChevronRight size={14} aria-hidden="true" />
                      : <ChevronDown size={14} aria-hidden="true" />}
                    <span
                      aria-hidden="true"
                      className="w-2.5 h-2.5 rounded-full shrink-0"
                      style={{ backgroundColor: subcat.color_hex }}
                    />
                    <span className="font-medium text-fg">{subcat.label}</span>
                    <span className="text-muted">({rows.length})</span>
                  </button>
                </td>
                <td className="h-8 px-2 text-right text-xs tabular-nums text-muted bg-surface border-b border-border">
                  {formatAggregatePnl(rows)}
                </td>
                <td
                  colSpan={2}
                  aria-hidden="true"
                  className="bg-surface border-b border-border"
                />
              </tr>
              {!collapsedGroups.has(String(subcat.id)) && rows.map((cp) => {
                const rowKey = `${cp.symbol}:${cp.episode_index}`
                const pnl = cp.realized_pnl_base
                return (
                  <tr
                    key={rowKey}
                    className="group hover:bg-fg/5"
                    data-testid={`closed-position-row-${cp.symbol}-${cp.episode_index}`}
                  >
                    <td className="sticky left-0 z-20 h-12 px-2 bg-bg border-r border-b border-border/60 group-hover:bg-surface">
                      <div className="truncate font-medium text-fg" title={cp.name ?? cp.symbol}>
                        {cp.name ?? cp.symbol}
                        {cp.episode_index > 1 && (
                          <span className="ml-1 text-xs text-muted">#{cp.episode_index}</span>
                        )}
                      </div>
                      {cp.name && <div className="truncate text-xs text-muted">{cp.symbol}</div>}
                    </td>
                    <td className="h-12 px-2 text-xs tabular-nums border-b border-border/60">
                      <div className="text-fg">{cp.entry_date}</div>
                      <div className="text-muted">
                        {formatMoney(cp.entry_avg_price_native, cp.currency, 2)}
                      </div>
                    </td>
                    <td className="h-12 px-2 text-xs tabular-nums border-b border-border/60">
                      <div className="text-fg">{cp.exit_date}</div>
                      <div className="text-muted">
                        {formatMoney(cp.exit_avg_price_native, cp.currency, 2)}
                      </div>
                    </td>
                    <td
                      className={`h-12 px-2 text-right text-sm font-medium tabular-nums border-b border-border/60 ${
                        pnl > 0 ? 'text-positive' : pnl < 0 ? 'text-negative' : 'text-muted'
                      }`}
                    >
                      {formatMoney(pnl, cp.base_currency, 0, true)}
                    </td>
                    <td className="h-12 px-2 text-right text-xs text-muted tabular-nums border-b border-border/60">
                      {formatHoldingPeriod(cp.holding_period_days)}
                    </td>
                    <td className="h-12 px-2 text-right border-b border-border/60">
                      <ClosedPositionSinceExitChart
                        symbol={cp.symbol}
                        exitDate={cp.exit_date}
                        exitPrice={cp.exit_avg_price_native}
                        isin={cp.isin}
                        se={cp.since_exit}
                      />
                    </td>
                  </tr>
                )
              })}
            </Fragment>
          ))}
        </tbody>
      </DenseTable>
    </div>
  )
}
