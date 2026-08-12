// InstrumentTransactions — chronological trade + corporate action history.
// Fetches from GET /api/portfolio/instrument/{key}/transactions (T24 new endpoint).
// This data (ledger_trades / ledger_corporate_actions) has never been surfaced
// in the UI before. A fetch error shows a degraded panel — not a broken page.
// The two sub-tables are only rendered when they contain rows (no empty-section noise).

import { useState, useEffect } from 'react'
import type {
  InstrumentTransactionHistory,
  InstrumentTrade,
  InstrumentCorporateAction,
} from '../portfolio/portfolioTypes'
import { requestJson } from '../../api/client'
import { DenseTable } from '../common/DenseTable'
import type { ColSpec } from '../common/DenseTable'

const TRADES_COLS: readonly ColSpec[] = [
  { width: '18%', align: 'left' },
  { width: '10%', align: 'left' },
  { width: '14%', align: 'right' },
  { width: '16%', align: 'right' },
  { width: '21%', align: 'right' },
  { width: '21%', align: 'right' },
]

const CORP_ACTIONS_COLS: readonly ColSpec[] = [
  { width: '16%', align: 'left' },
  { width: '16%', align: 'left' },
  { width: '36%', align: 'left' },
  { width: '16%', align: 'right' },
  { width: '16%', align: 'right' },
]

interface Props {
  readonly instrumentKey: string
}

function TradesTable({ trades }: { readonly trades: InstrumentTrade[] }) {
  const numFmt = (n: number, dp = 2) => n.toLocaleString(undefined, { maximumFractionDigits: dp })
  return (
    <div>
      <h3 className="text-xs text-muted uppercase tracking-wide mb-1">Trades</h3>
      <DenseTable cols={TRADES_COLS} aria-label="Trades" data-testid="trades-table">
        <thead>
          <tr className="text-left uppercase tracking-wider text-muted [&>th]:border-b [&>th]:border-border">
            <th className="py-1 pr-3 font-medium">Date</th>
            <th className="py-1 pr-3 font-medium">Side</th>
            <th className="py-1 pr-3 font-medium text-right">Qty</th>
            <th className="py-1 pr-3 font-medium text-right">Price</th>
            <th className="py-1 pr-3 font-medium text-right">Proceeds</th>
            <th className="py-1 font-medium text-right">Commission</th>
          </tr>
        </thead>
        <tbody>
          {trades.map((t, i) => (
            <tr key={i} className="[&>td]:border-b [&>td]:border-border/40">
              <td className="py-1 pr-3 text-fg">{t.trade_dt}</td>
              <td
                className="py-1 pr-3 font-medium"
                style={{ color: t.buy_sell === 'BUY' ? 'var(--color-text-success)' : 'var(--color-text-danger)' }}
              >
                {t.buy_sell}
              </td>
              <td className="py-1 pr-3 text-right text-fg">{numFmt(Math.abs(t.quantity_signed), 4)}</td>
              <td className="py-1 pr-3 text-right text-fg">{numFmt(t.trade_price, 4)} {t.currency}</td>
              <td className="py-1 pr-3 text-right text-fg">{numFmt(t.proceeds, 2)}</td>
              <td className="py-1 text-right text-fg">{numFmt(t.ib_commission, 2)}</td>
            </tr>
          ))}
        </tbody>
      </DenseTable>
    </div>
  )
}

function CorporateActionsTable({ actions }: { readonly actions: InstrumentCorporateAction[] }) {
  const numFmt = (n: number | null | undefined) =>
    n == null ? '—' : n.toLocaleString(undefined, { maximumFractionDigits: 4 })
  return (
    <div>
      <h3 className="text-xs text-muted uppercase tracking-wide mb-1">Corporate actions</h3>
      <DenseTable cols={CORP_ACTIONS_COLS} aria-label="Corporate actions" data-testid="corporate-actions-table">
        <thead>
          <tr className="text-left uppercase tracking-wider text-muted [&>th]:border-b [&>th]:border-border">
            <th className="py-1 pr-3 font-medium">Ex-Date</th>
            <th className="py-1 pr-3 font-medium">Type</th>
            <th className="py-1 pr-3 font-medium">Description</th>
            <th className="py-1 pr-3 font-medium text-right">Qty Δ</th>
            <th className="py-1 font-medium text-right">Cash Δ</th>
          </tr>
        </thead>
        <tbody>
          {actions.map((a, i) => (
            <tr key={i} className="[&>td]:border-b [&>td]:border-border/40">
              <td className="py-1 pr-3 text-fg">{a.ex_date}</td>
              <td className="py-1 pr-3 text-fg">{a.action_type}</td>
              <td className="py-1 pr-3 text-muted max-w-[16rem] truncate">{a.description ?? '—'}</td>
              <td className="py-1 pr-3 text-right text-fg">{numFmt(a.quantity_delta)}</td>
              <td className="py-1 text-right text-fg">
                {numFmt(a.cash_delta)}{a.currency ? ` ${a.currency}` : ''}
              </td>
            </tr>
          ))}
        </tbody>
      </DenseTable>
    </div>
  )
}

export function InstrumentTransactions({ instrumentKey }: Props) {
  const [data, setData] = useState<InstrumentTransactionHistory | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    setData(null)
    setFailed(false)
    const safeKey = encodeURIComponent(instrumentKey)
    requestJson<InstrumentTransactionHistory>(
      `/api/portfolio/instrument/${safeKey}/transactions`,
      { signal: controller.signal },
    )
      .then(setData)
      .catch((error: unknown) => {
        if (error instanceof Error && error.name === 'AbortError') return
        setFailed(true)
      })
    return () => controller.abort()
  }, [instrumentKey])

  const hasTrades = (data?.trades?.length ?? 0) > 0
  const hasActions = (data?.corporate_actions?.length ?? 0) > 0
  const loaded = data !== null
  const empty = loaded && !hasTrades && !hasActions

  return (
    <section
      data-testid="instrument-transactions"
      aria-label="Transactions"
      className="flex flex-col gap-3"
    >
      <h2 className="text-xs font-semibold uppercase tracking-wider text-muted">Transactions</h2>

      {failed && (
        <p className="text-xs text-muted" data-testid="transactions-failed">
          Transaction history unavailable.
        </p>
      )}

      {!failed && data === null && (
        <p className="text-xs text-muted" data-testid="transactions-loading">Loading…</p>
      )}

      {empty && (
        <p className="text-xs text-muted" data-testid="transactions-empty">
          No transaction history.
        </p>
      )}

      {hasTrades && <TradesTable trades={data!.trades} />}
      {hasActions && <CorporateActionsTable actions={data!.corporate_actions} />}
    </section>
  )
}
