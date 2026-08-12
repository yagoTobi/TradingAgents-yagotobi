import { Fragment } from 'react'
import { ArrowRight, ChevronDown, ChevronRight } from 'lucide-react'
import { PortfolioHoldingDetail } from './PortfolioHoldingDetail'
import {
  EUR_PRICE,
  EUR_WHOLE,
  formatSignedCurrency,
  PerformanceCell,
  QUANTITY,
  valueTone,
} from './PortfolioHoldingsColumns'
import type {
  Position,
  PriceReturns,
  SubcatBucket,
} from './portfolioTypes'

interface Props {
  position: Position
  rowKey: string
  isExpanded: boolean
  returns?: PriceReturns
  taxonomy: SubcatBucket[]
  onToggleExpand: (rowKey: string) => void
  onAssign: (instrumentKey: string, subcategoryId: number) => Promise<void>
  onAnalyse: (ticker: string) => void
}

function unrealizedPct(position: Position): number | null {
  const pnl = position.unrealized_pnl_base
  if (pnl == null) return null
  const cost = position.value - pnl
  if (Math.abs(cost) < 0.005) return null
  return (pnl / cost) * 100
}

export function PortfolioHoldingRow({
  position,
  rowKey,
  isExpanded,
  returns,
  taxonomy,
  onToggleExpand,
  onAssign,
  onAnalyse,
}: Props) {
  const pnl = position.unrealized_pnl_base
  const pnlPct = unrealizedPct(position)

  return (
    <Fragment>
      <tr className="group hover:bg-surface">
        <td className="sticky left-0 z-10 h-10 px-2 bg-bg border-b border-border/60 group-hover:bg-surface">
          <button
            type="button"
            onClick={() => onToggleExpand(rowKey)}
            aria-label={`Toggle ${position.symbol} details`}
            className="flex items-center justify-center text-muted hover:text-fg transition-colors"
          >
            {isExpanded
              ? <ChevronDown size={14} />
              : <ChevronRight size={14} />}
          </button>
        </td>
        <td className="sticky left-10 z-10 h-10 px-2 bg-bg border-r border-b border-border/60 group-hover:bg-surface">
          <span className="flex min-w-0 items-baseline gap-2 whitespace-nowrap">
            <span className="font-semibold text-fg shrink-0">{position.symbol}</span>
            {position.name && (
              <span className="truncate text-xs text-muted" title={position.name}>
                {position.name}
              </span>
            )}
          </span>
        </td>
        <td className="h-10 px-2 text-right text-fg border-b border-border/60">
          {QUANTITY.format(position.quantity)}
        </td>
        <td className="h-10 px-2 text-right text-fg border-b border-border/60">
          {EUR_PRICE.format(position.avg_cost_base)}
        </td>
        <td className="h-10 px-2 text-right font-medium text-fg border-b border-border/60">
          {EUR_WHOLE.format(position.value)}
        </td>
        <td className="h-10 px-2 text-right text-fg border-b border-border/60">
          {position.weight_pct.toFixed(1)}%
        </td>
        <td className={`h-10 px-2 text-right border-b border-border/60 ${valueTone(pnl)}`}>
          {pnl == null ? (
            '—'
          ) : (
            <span className="flex flex-col items-end leading-tight">
              <span className="font-medium">{formatSignedCurrency(pnl)}</span>
              <span className="text-xs opacity-80">
                {pnlPct == null
                  ? '—'
                  : `${pnlPct > 0 ? '+' : ''}${pnlPct.toFixed(1)}%`}
              </span>
            </span>
          )}
        </td>
        <PerformanceCell window={returns?.windows['5d']} first />
        <PerformanceCell window={returns?.windows['1m']} />
        <PerformanceCell window={returns?.windows['3m']} />
        <PerformanceCell window={returns?.windows['6m']} />
        <td className="h-10 px-2 text-right border-b border-border/60">
          <button
            type="button"
            onClick={() => onAnalyse(position.analyst_ticker)}
            title={position.ticker_unverified ? `Unverified ticker: ${position.analyst_ticker}` : undefined}
            aria-label={`Analyse ${position.symbol}`}
            className="inline-flex items-center gap-1 px-2 py-1 text-xs rounded border border-border text-muted hover:border-accent hover:text-accent transition-colors whitespace-nowrap"
          >
            Analyse
            <ArrowRight size={12} />
          </button>
        </td>
      </tr>

      {isExpanded && (
        <tr>
          <td colSpan={12} className="py-3 px-4 bg-surface/60 border-b border-border/60">
            <PortfolioHoldingDetail
              position={position}
              taxonomy={taxonomy}
              onAssign={onAssign}
            />
          </td>
        </tr>
      )}
    </Fragment>
  )
}
