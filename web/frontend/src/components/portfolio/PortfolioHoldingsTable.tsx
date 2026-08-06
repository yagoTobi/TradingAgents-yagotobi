// PortfolioHoldingsTable — holdings grouped by subcategory (table-grouped pattern).
// Uses DenseTable shell so tests can query thead tr with sticky/top-0 classes.
// Group headers are collapsible with data-testid="section-header-{id}".

import { Fragment, useLayoutEffect, useRef, useState } from 'react'
import { ArrowUp, ArrowDown, ChevronRight, ChevronDown, ArrowRight } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { PortfolioHoldingDetail } from './PortfolioHoldingDetail'
import type { GroupedSection, SortKey, SortState, SubcatBucket, Position } from './portfolioTypes'
import { DenseTable } from '../common/DenseTable'
import type { ColSpec } from '../common/DenseTable'

const HOLDINGS_COLS: readonly ColSpec[] = [
  { width: '2.5rem', align: 'center' },
  { width: '26%',   align: 'left' },
  { width: '9%',    align: 'left' },
  { width: '10%',   align: 'right' },
  { width: '12%',   align: 'right' },
  { width: '13%',   align: 'right' },
  { width: '7%',    align: 'center' },
  { width: '10%',   align: 'right' },
  { width: '13%',   align: 'right' },
  { width: '5.5rem', align: 'right' },
]

interface Props {
  grouped: GroupedSection[]
  sort: SortState | null
  onSort: (key: SortKey) => void
  expanded: Set<string>
  onToggleExpand: (rowKey: string) => void
  collapsedSections: Set<number>
  onToggleSection: (id: number) => void
  taxonomy: SubcatBucket[]
  onAssign: (instrumentKey: string, subcategoryId: number) => Promise<void>
}

function SortableTh({ label, sortKey, sort, onSort, align = 'left', cls = '' }: {
  label: string; sortKey: SortKey; sort: SortState | null
  onSort: (k: SortKey) => void; align?: 'left' | 'right' | 'center'; cls?: string
}) {
  const active = sort?.key === sortKey
  const alignCls = align === 'right' ? 'text-right' : align === 'center' ? 'text-center' : ''
  const justifyCls = align === 'right' ? 'justify-end' : align === 'center' ? 'justify-center' : 'justify-start'
  return (
    <th scope="col" className={`sticky top-0 z-30 py-2 bg-bg ${alignCls} ${cls}`}>
      <button
        onClick={() => onSort(sortKey)}
        aria-label={`Sort by ${label}`}
        className={`inline-flex items-center gap-1 uppercase tracking-wider w-full ${justifyCls} transition-colors ${active ? 'text-accent' : 'text-fg hover:text-fg'}`}
      >
        {label}
        {active && (sort!.dir === 'desc' ? <ArrowDown size={11} className="shrink-0" /> : <ArrowUp size={11} className="shrink-0" />)}
      </button>
    </th>
  )
}

export function PortfolioHoldingsTable({
  grouped, sort, onSort, expanded, onToggleExpand,
  collapsedSections, onToggleSection, taxonomy, onAssign,
}: Props) {
  const navigate = useNavigate()
  const theadRef = useRef<HTMLTableSectionElement>(null)
  const [headerH, setHeaderH] = useState(0)

  useLayoutEffect(() => {
    const el = theadRef.current
    if (!el) return
    const measure = () => {
      const cell = el.querySelector('th')
      setHeaderH(cell ? cell.getBoundingClientRect().height : el.getBoundingClientRect().height)
    }
    measure()
    if (typeof ResizeObserver === 'undefined') return
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  return (
    <DenseTable cols={HOLDINGS_COLS} aria-label="Portfolio holdings">
      <thead ref={theadRef}>
        <tr className="sticky top-0 z-30 bg-bg [&>th]:border-b [&>th]:border-border text-left text-xs text-muted">
          {/* Decorative expand-toggle column — hidden from AT */}
          <th scope="col" aria-hidden="true" className="sticky top-0 z-30 py-2 w-6 bg-bg" />
          <SortableTh label="Instrument" sortKey="instrument" sort={sort} onSort={onSort} cls="pr-4" />
          <SortableTh label="Class" sortKey="asset_class" sort={sort} onSort={onSort} cls="pr-4" />
          <SortableTh label="Qty" sortKey="quantity" sort={sort} onSort={onSort} align="right" cls="pr-4" />
          <SortableTh label="Avg Cost" sortKey="avg_cost_base" sort={sort} onSort={onSort} align="right" cls="pr-4" />
          <SortableTh label="Value (€)" sortKey="value" sort={sort} onSort={onSort} align="right" cls="pr-4" />
          <th scope="col" className="sticky top-0 z-30 py-2 pr-2 text-center bg-bg uppercase tracking-wider text-fg">Basis</th>
          <SortableTh label="Weight" sortKey="weight_pct" sort={sort} onSort={onSort} align="right" cls="pr-4" />
          <SortableTh label="YTD P&L" sortKey="realized_pnl_ytd_base" sort={sort} onSort={onSort} align="right" />
          {/* Actions column — hidden from AT as no sortable header text */}
          <th scope="col" aria-label="Actions" className="sticky top-0 z-30 py-2 pl-4 bg-bg" />
        </tr>
      </thead>
      <tbody>
        {grouped.map(({ subcat, rows }) => {
          const isCollapsed = collapsedSections.has(subcat.id)
          const groupValue = rows.reduce((s, p) => s + p.value, 0)
          const groupWeight = rows.reduce((s, p) => s + p.weight_pct, 0)
          return (
            <Fragment key={subcat.id}>
              {/* Section header row — tr retains row semantics; interactive cell
                  contains a button so keyboard users can collapse/expand the group */}
              <tr
                className="select-none"
                data-testid={`section-header-${subcat.id}`}
              >
                <td
                  colSpan={10}
                  className="sticky z-20 py-0 px-0 bg-surface border-y border-border"
                  style={{ top: headerH || 48 }}
                >
                  <button
                    type="button"
                    onClick={() => onToggleSection(subcat.id)}
                    aria-expanded={!isCollapsed}
                    aria-label={`${isCollapsed ? 'Expand' : 'Collapse'} ${subcat.label} section`}
                    className="flex items-center gap-2 w-full text-xs py-1.5 px-3 cursor-pointer bg-transparent border-0 text-left"
                  >
                    <span aria-hidden="true" className="inline-block w-2.5 h-2.5 rounded-full shrink-0" style={{ backgroundColor: subcat.color_hex }} />
                    <span className="font-medium text-fg">{subcat.label}</span>
                    <span className="text-muted">({rows.length})</span>
                    <span className="ml-auto text-muted">
                      €{groupValue.toLocaleString(undefined, { maximumFractionDigits: 0 })}
                      <span className="ml-2">{groupWeight.toFixed(1)}%</span>
                    </span>
                    <span aria-hidden="true">
                      {isCollapsed
                        ? <ChevronRight size={12} className="text-muted shrink-0" />
                        : <ChevronDown size={12} className="text-muted shrink-0" />
                      }
                    </span>
                  </button>
                </td>
              </tr>

              {!isCollapsed && rows.map((p: Position, idx: number) => {
                const rowKey = `${p.symbol}:${p.listing_exchange ?? idx}`
                const isExpanded = expanded.has(rowKey)
                return (
                  <Fragment key={rowKey}>
                    <tr className="[&>td]:border-b [&>td]:border-border/60 hover:bg-fg/5">
                      <td className="py-2 w-6">
                        <button
                          onClick={() => onToggleExpand(rowKey)}
                          aria-label={`Toggle ${p.symbol} details`}
                          className="text-muted hover:text-fg transition-colors"
                        >
                          {isExpanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                        </button>
                      </td>
                      <td className="py-2 pr-4">
                        <div className="font-medium text-fg">{p.name ?? p.symbol}</div>
                        {p.name && <div className="text-xs text-muted">{p.symbol}</div>}
                      </td>
                      <td className="py-2 pr-4 text-muted">{p.asset_class}</td>
                      <td className="py-2 pr-4 text-right text-fg">{p.quantity}</td>
                      <td className="py-2 pr-4 text-right text-fg">
                        {p.avg_cost_base?.toLocaleString(undefined, { maximumFractionDigits: 2 })}
                      </td>
                      <td className="py-2 pr-4 text-right text-fg">
                        {p.value?.toLocaleString(undefined, { maximumFractionDigits: 0 })}
                      </td>
                      <td className="py-2 pr-2 text-center">
                        <span
                          aria-label={p.value_basis === 'market' ? 'Market price' : 'Cost basis'}
                          className={`text-xs px-1 rounded ${p.value_basis === 'market' ? 'bg-accent/15 text-accent' : 'bg-surface text-muted'}`}
                        >
                          {p.value_basis === 'market' ? 'M' : 'C'}
                        </span>
                      </td>
                      <td className="py-2 pr-4 text-right text-fg">{p.weight_pct?.toFixed(1)}%</td>
                      <td className={`py-2 text-right text-sm ${p.realized_pnl_ytd_base >= 0 ? 'text-positive' : 'text-negative'}`}>
                        {p.realized_pnl_ytd_base >= 0 ? '+' : ''}
                        {p.realized_pnl_ytd_base?.toLocaleString(undefined, { maximumFractionDigits: 0 })}
                      </td>
                      <td className="py-2 pl-4">
                        <button
                          onClick={() => navigate(`/tradingagents?ticker=${encodeURIComponent(p.analyst_ticker)}`)}
                          title={p.ticker_unverified ? `Unverified ticker: ${p.analyst_ticker}` : undefined}
                          aria-label={`Analyse ${p.symbol}`}
                          className="inline-flex items-center gap-1 px-2 py-1 text-xs rounded border border-border text-muted hover:border-accent hover:text-accent transition-colors whitespace-nowrap"
                        >
                          Analyse <ArrowRight size={12} />
                        </button>
                      </td>
                    </tr>

                    {isExpanded && (
                      <tr className="[&>td]:border-b [&>td]:border-border/60">
                        <td colSpan={10} className="py-3 px-4 bg-surface/60">
                          <PortfolioHoldingDetail
                            position={p}
                            taxonomy={taxonomy}
                            onAssign={onAssign}
                          />
                        </td>
                      </tr>
                    )}
                  </Fragment>
                )
              })}
            </Fragment>
          )
        })}
      </tbody>
    </DenseTable>
  )
}
