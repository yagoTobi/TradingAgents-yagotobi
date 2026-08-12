import { Fragment, useLayoutEffect, useRef, useState } from 'react'
import { ChevronDown, ChevronRight } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { DenseTable } from '../common/DenseTable'
import { PortfolioHoldingRow } from './PortfolioHoldingRow'
import {
  EUR_WHOLE,
  formatSignedCurrency,
  HOLDINGS_COLS,
  HoldingsHeader,
  valueTone,
} from './PortfolioHoldingsColumns'
import {
  portfolioPositionKey,
  type GroupedSection,
  type PriceReturns,
  type SortKey,
  type SortState,
  type SubcatBucket,
} from './portfolioTypes'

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
  returnsByKey: ReadonlyMap<string, PriceReturns>
}

export function PortfolioHoldingsTable({
  grouped,
  sort,
  onSort,
  expanded,
  onToggleExpand,
  collapsedSections,
  onToggleSection,
  taxonomy,
  onAssign,
  returnsByKey,
}: Props) {
  const navigate = useNavigate()
  const theadRef = useRef<HTMLTableSectionElement>(null)
  const [headerH, setHeaderH] = useState(0)

  useLayoutEffect(() => {
    const element = theadRef.current
    if (!element) return
    const measure = () => setHeaderH(element.getBoundingClientRect().height)
    measure()
    if (typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(measure)
    observer.observe(element)
    return () => observer.disconnect()
  }, [])

  return (
    <DenseTable
      cols={HOLDINGS_COLS}
      aria-label="Portfolio holdings"
      className="tabular-nums"
      preserveFixedWidths
    >
      <thead ref={theadRef} className="text-xs">
        <HoldingsHeader sort={sort} onSort={onSort} />
      </thead>
      <tbody>
        {grouped.map(({ subcat, rows }) => {
          const isCollapsed = collapsedSections.has(subcat.id)
          const groupValue = rows.reduce((sum, position) => sum + position.value, 0)
          const groupWeight = rows.reduce((sum, position) => sum + position.weight_pct, 0)
          const groupPnl = rows.reduce(
            (sum, position) => sum + (position.unrealized_pnl_base ?? 0),
            0,
          )

          return (
            <Fragment key={subcat.id}>
              <tr className="select-none" data-testid={`section-header-${subcat.id}`}>
                <td
                  colSpan={12}
                  className="sticky z-20 p-0 bg-surface border-y border-border"
                  style={{ top: headerH || 36 }}
                >
                  <button
                    type="button"
                    onClick={() => onToggleSection(subcat.id)}
                    aria-expanded={!isCollapsed}
                    aria-label={`${isCollapsed ? 'Expand' : 'Collapse'} ${subcat.label} section`}
                    className="flex h-8 w-full items-center gap-2 px-3 text-xs text-left bg-transparent"
                  >
                    <span
                      aria-hidden="true"
                      className="inline-block w-2.5 h-2.5 rounded-full shrink-0"
                      style={{ backgroundColor: subcat.color_hex }}
                    />
                    <span className="font-medium text-fg">{subcat.label}</span>
                    <span className="text-muted">({rows.length})</span>
                    <span className="ml-auto text-muted">{EUR_WHOLE.format(groupValue)}</span>
                    <span className="text-muted">{groupWeight.toFixed(1)}%</span>
                    <span className={valueTone(groupPnl)}>
                      {formatSignedCurrency(groupPnl)}
                    </span>
                    {isCollapsed
                      ? <ChevronRight size={12} className="text-muted shrink-0" />
                      : <ChevronDown size={12} className="text-muted shrink-0" />}
                  </button>
                </td>
              </tr>

              {!isCollapsed && rows.map((position, index) => {
                const rowKey = `${position.symbol}:${position.listing_exchange ?? index}`
                return (
                  <PortfolioHoldingRow
                    key={rowKey}
                    position={position}
                    rowKey={rowKey}
                    isExpanded={expanded.has(rowKey)}
                    returns={returnsByKey.get(portfolioPositionKey(position))}
                    taxonomy={taxonomy}
                    onToggleExpand={onToggleExpand}
                    onAssign={onAssign}
                    onAnalyse={(ticker) => navigate(`/tradingagents?ticker=${encodeURIComponent(ticker)}`)}
                  />
                )
              })}
            </Fragment>
          )
        })}
      </tbody>
    </DenseTable>
  )
}
