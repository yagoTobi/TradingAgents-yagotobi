// PortfolioFreshness — snapshot age indicator + dismissible data-quality explainer.
// Shows age in human terms (reuses relativeTime), a warning badge when stale (>48 h),
// and a dismissible Banner listing the five reasons numbers may differ from IBKR.
//
// Intentionally does NOT touch or replace:
//   • the existing unreconciled warning in PortfolioPage.tsx
//   • PortfolioCashSummary (T18)
//   • any T19/T21-T24 files

import { useState } from 'react'
import { AlertTriangle } from 'lucide-react'
import { Banner } from '@astryxdesign/core/Banner'
import { relativeTime } from './portfolioTypes'

// 48 h — Flex data is end-of-day; beyond this the snapshot is meaningfully stale.
export const STALE_THRESHOLD_MS = 48 * 60 * 60 * 1000

interface Props {
  asOf: string | undefined
}

export function PortfolioFreshness({ asOf }: Props) {
  const [dismissed, setDismissed] = useState(false)

  if (!asOf) return null

  const ageMs = Date.now() - new Date(asOf).getTime()
  const isStale = ageMs > STALE_THRESHOLD_MS

  return (
    <div data-testid="portfolio-freshness" className="border-b border-border">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 px-6 py-2 text-sm">
        <span className="text-xs text-muted uppercase tracking-wider">Snapshot</span>
        <span className="text-muted tabular-nums">{relativeTime(asOf)}</span>
        {isStale && (
          <span
            data-testid="freshness-stale-warning"
            className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-medium bg-warning/10 text-warning border border-warning/40"
          >
            <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
            Snapshot may be outdated
          </span>
        )}
      </div>
      {!dismissed && (
        <div className="px-6 pb-3">
          <Banner
            status={isStale ? 'warning' : 'info'}
            title="Numbers may differ from the IBKR app"
            description="End-of-day snapshot — not a real-time feed."
            isDismissable
            onDismiss={() => setDismissed(true)}
            defaultIsExpanded
          >
            <ul className="text-xs space-y-1.5 py-1">
              <li>
                <strong>Flex statements are end-of-day</strong>
                {' — prices reflect market close, not the current quote'}
              </li>
              <li>
                <strong>Market prices are cached</strong>
                {' — up to 15 minutes stale; recent moves may not yet appear'}
              </li>
              <li>
                <strong>Cost basis fallback</strong>
                {' — positions show average cost when no market price is available (value_basis: cost)'}
              </li>
              <li>
                <strong>Ledger history can drift</strong>
                {' — current holdings use IBKR OpenPositions when available;'
                + ' historical lots and realized P&L may remain incomplete'}
              </li>
              <li>
                <strong>Cash total may be a lower bound</strong>
                {' — FX rates can be absent for some currencies;'
                + ' the EUR total is shown as \u2265 when degraded'}
              </li>
            </ul>
          </Banner>
        </div>
      )}
    </div>
  )
}
