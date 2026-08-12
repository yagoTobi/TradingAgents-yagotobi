import { ArrowDown, ArrowUp } from 'lucide-react'
import type { ColSpec } from '../common/DenseTable'
import type {
  PriceReturnWindow,
  SortKey,
  SortState,
} from './portfolioTypes'

export const HOLDINGS_COLS: readonly ColSpec[] = [
  { width: '2.5rem', align: 'center' },
  { width: '17rem', align: 'left' },
  { width: '5.5rem', align: 'right' },
  { width: '7rem', align: 'right' },
  { width: '7.5rem', align: 'right' },
  { width: '5.5rem', align: 'right' },
  { width: '9rem', align: 'right' },
  { width: '4.75rem', align: 'right' },
  { width: '4.75rem', align: 'right' },
  { width: '4.75rem', align: 'right' },
  { width: '4.75rem', align: 'right' },
  { width: '5.5rem', align: 'right' },
]

export const EUR_WHOLE = new Intl.NumberFormat(undefined, {
  style: 'currency',
  currency: 'EUR',
  currencyDisplay: 'narrowSymbol',
  maximumFractionDigits: 0,
})

export const EUR_PRICE = new Intl.NumberFormat(undefined, {
  style: 'currency',
  currency: 'EUR',
  currencyDisplay: 'narrowSymbol',
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})

export const QUANTITY = new Intl.NumberFormat(undefined, {
  maximumFractionDigits: 4,
})

export function valueTone(value: number | null | undefined): string {
  if (value == null || value === 0) return 'text-muted'
  return value > 0 ? 'text-positive' : 'text-negative'
}

export function formatSignedCurrency(value: number): string {
  if (value === 0) return EUR_WHOLE.format(0)
  return `${value > 0 ? '+' : '-'}${EUR_WHOLE.format(Math.abs(value))}`
}

function SortableTh({
  label,
  sortKey,
  sort,
  onSort,
  align = 'left',
  cls = '',
}: {
  label: string
  sortKey: SortKey
  sort: SortState | null
  onSort: (key: SortKey) => void
  align?: 'left' | 'right' | 'center'
  cls?: string
}) {
  const active = sort?.key === sortKey
  const alignment = align === 'right'
    ? 'text-right'
    : align === 'center'
      ? 'text-center'
      : 'text-left'
  const justification = align === 'right'
    ? 'justify-end'
    : align === 'center'
      ? 'justify-center'
      : 'justify-start'

  return (
    <th
      scope="col"
      className={`sticky top-0 z-30 h-9 px-2 bg-surface border-b border-border ${alignment} ${cls}`}
    >
      <button
        type="button"
        onClick={() => onSort(sortKey)}
        aria-label={`Sort by ${label}`}
        className={`inline-flex h-full w-full items-center gap-1 uppercase ${justification} transition-colors ${active ? 'text-accent' : 'text-fg hover:text-accent'}`}
      >
        {label}
        {active && (
          sort.dir === 'desc'
            ? <ArrowDown size={11} className="shrink-0" />
            : <ArrowUp size={11} className="shrink-0" />
        )}
      </button>
    </th>
  )
}

function PerformanceTh({ label, title, first = false }: {
  label: string
  title: string
  first?: boolean
}) {
  return (
    <th
      scope="col"
      title={title}
      className={`sticky top-0 z-30 h-9 px-2 text-right uppercase text-fg bg-surface border-b border-border ${first ? 'border-l' : ''}`}
    >
      {label}
    </th>
  )
}

export function HoldingsHeader({
  sort,
  onSort,
}: {
  sort: SortState | null
  onSort: (key: SortKey) => void
}) {
  return (
    <tr className="sticky top-0 z-30">
      <th
        scope="col"
        aria-hidden="true"
        className="sticky top-0 left-0 z-40 h-9 bg-surface border-b border-border"
      />
      <SortableTh
        label="Instrument"
        sortKey="instrument"
        sort={sort}
        onSort={onSort}
        cls="left-10 z-40 border-r"
      />
      <SortableTh label="Qty" sortKey="quantity" sort={sort} onSort={onSort} align="right" />
      <SortableTh label="Avg cost" sortKey="avg_cost_base" sort={sort} onSort={onSort} align="right" />
      <SortableTh label="Value" sortKey="value" sort={sort} onSort={onSort} align="right" />
      <SortableTh label="Weight" sortKey="weight_pct" sort={sort} onSort={onSort} align="right" />
      <SortableTh label="P&L" sortKey="unrealized_pnl_base" sort={sort} onSort={onSort} align="right" />
      <PerformanceTh label="1W" title="Instrument price return over one week" first />
      <PerformanceTh label="1M" title="Instrument price return over one month" />
      <PerformanceTh label="3M" title="Instrument price return over three months" />
      <PerformanceTh label="6M" title="Instrument price return over six months" />
      <th
        scope="col"
        aria-label="Actions"
        className="sticky top-0 z-30 h-9 bg-surface border-b border-border"
      />
    </tr>
  )
}

export function PerformanceCell({ window, first = false }: {
  window: PriceReturnWindow | null | undefined
  first?: boolean
}) {
  const pct = window?.pct
  return (
    <td
      className={`h-10 px-2 text-right tabular-nums border-b border-border/60 ${valueTone(pct)} ${first ? 'border-l border-border' : ''}`}
    >
      <span title={window ? `From ${window.start_date}` : 'Return unavailable'}>
        {pct == null ? '—' : `${pct > 0 ? '+' : ''}${pct.toFixed(1)}%`}
      </span>
    </td>
  )
}
