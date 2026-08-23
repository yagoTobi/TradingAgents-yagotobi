import { AlertTriangle } from 'lucide-react'
import type { CashSummary } from './portfolioTypes'

const CURRENCY_SYMBOL: Record<string, string> = {
  EUR: '\u20ac',
  USD: '$',
  GBP: '\u00a3',
  CHF: 'CHF\u00a0',
  JPY: '\u00a5',
}

function formatAmount(currency: string | null, amount: number): string {
  const symbol = currency ? CURRENCY_SYMBOL[currency] ?? `${currency}\u00a0` : ''
  return `${symbol}${amount.toLocaleString(undefined, { maximumFractionDigits: 0 })}`
}

interface Props {
  cash: CashSummary
  compact?: boolean
}

export function PortfolioCashSummary({ cash, compact = false }: Props) {
  const degraded = cash.basis === 'degraded'
  const chips = cash.by_currency.filter((c) => c.amount !== 0)
  const totalPrefix = degraded ? '\u2265\u00a0' : ''

  return (
    <div
      data-testid="cash-summary"
      className={compact
        ? 'flex flex-wrap items-center gap-x-3 gap-y-1 text-sm'
        : 'flex flex-wrap items-center gap-x-4 gap-y-2 px-6 py-3 border-b border-border text-sm'}
    >
      <span className="text-xs text-muted uppercase tracking-wider">Cash</span>

      <span className="text-fg tabular-nums">
        {chips.map((c, i) => (
          <span key={c.currency}>
            {i > 0 && <span className="text-muted">{'\u00a0\u00b7\u00a0'}</span>}
            {formatAmount(c.currency, c.amount)}
          </span>
        ))}
      </span>

      <span className="text-muted">
        <span className="text-fg font-semibold tabular-nums">
          {totalPrefix}
          {formatAmount(cash.base_currency, cash.total_base)}
        </span>
        {degraded ? ' base (at least)' : ' base'}
      </span>

      {degraded && (
        <span
          role="status"
          className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-medium bg-warning/10 text-warning border border-warning/40"
        >
          <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
          Estimate — missing FX for {cash.degraded_currencies.join(', ')}
        </span>
      )}
    </div>
  )
}
