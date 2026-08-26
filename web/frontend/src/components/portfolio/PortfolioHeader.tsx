// PortfolioHeader — presentational cluster: title bar, NAV summary, and refresh-control.
// Extracted from PortfolioPage.tsx to keep that file under the 250 pure-LOC cap.

import { BarChart2, RefreshCw, Settings } from 'lucide-react'
import { relativeTime } from './portfolioTypes'
import type { PortfolioData, Position } from './portfolioTypes'
import { PortfolioCashSummary } from './PortfolioCashSummary'
import { PortfolioFreshness } from './PortfolioFreshness'

interface PortfolioHeaderProps {
  asOf: string | undefined
  portfolio: PortfolioData | null
  positions: Position[]
  refreshAvailable: boolean
  refreshReason: string
  refreshing: boolean
  refreshError: string | null
  showManage: boolean
  onShowManageToggle: () => void
  onRefresh: () => void
}

export function PortfolioHeader({
  asOf, portfolio, positions,
  refreshAvailable, refreshReason, refreshing, refreshError,
  showManage, onShowManageToggle, onRefresh,
}: PortfolioHeaderProps) {
  const summaryPortfolio = portfolio && positions.length > 0 ? portfolio : null

  return (
    <>
      <div
        data-testid="portfolio-summary-header"
        className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 px-6 py-3 border-b border-border"
      >
        <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-2">
          <div className="flex items-center gap-3">
            <BarChart2 className="w-5 h-5 text-accent" />
            <h1 className="text-lg font-semibold text-fg">Portfolio</h1>
            {asOf && <span className="text-xs text-muted">Last pulled: {relativeTime(asOf)}</span>}
          </div>

          {summaryPortfolio && (
            <div
              data-testid="portfolio-nav-summary"
              className="flex flex-wrap items-center gap-x-3 gap-y-1 border-l border-border pl-3 text-sm"
            >
              <span className="text-fg font-semibold tabular-nums">
                {summaryPortfolio.nav_degraded ? '\u2265\u00a0' : ''}
                €{summaryPortfolio.nav_eur?.toLocaleString(undefined, { maximumFractionDigits: 0 })}
              </span>
              <span className="text-muted capitalize">{summaryPortfolio.nav_basis}</span>
              {asOf && <span className="text-muted">as of {asOf}</span>}
              <span className="text-muted">
                {positions.length} position{positions.length !== 1 ? 's' : ''}
              </span>
              {summaryPortfolio.reconciled && (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-medium bg-positive/10 text-positive border border-positive/30">
                  Reconciled ✓
                </span>
              )}
              {!summaryPortfolio.reconciled && summaryPortfolio.holdings_basis === 'broker' && (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-medium bg-warning/10 text-warning border border-warning/40">
                  Ledger drift
                </span>
              )}
            </div>
          )}

          {summaryPortfolio?.cash && (
            <div className="border-l border-border pl-3">
              <PortfolioCashSummary cash={summaryPortfolio.cash} compact />
            </div>
          )}
        </div>

        <div className="flex items-center gap-2">
          <button onClick={onShowManageToggle}
            className="inline-flex items-center gap-2 px-3 py-1.5 text-sm rounded border border-border text-fg hover:border-accent hover:text-accent transition-colors">
            <Settings size={14} />
            {showManage ? 'Done' : 'Manage buckets'}
          </button>
          <button onClick={onRefresh} disabled={!refreshAvailable || refreshing}
            title={!refreshAvailable ? refreshReason || 'IBKR Flex not configured' : undefined}
            className="inline-flex items-center gap-2 px-3 py-1.5 text-sm rounded border border-border text-fg hover:border-accent hover:text-accent disabled:opacity-40 disabled:cursor-not-allowed transition-colors">
            <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? 'animate-spin' : ''}`} />
            {refreshing ? 'Refreshing…' : 'Refresh from IBKR'}
          </button>
        </div>
      </div>

      <PortfolioFreshness asOf={asOf} />

      {refreshError && (
        <div
          role="alert"
          className="mx-6 mt-3 px-3 py-2 bg-negative/10 border border-negative/40 text-negative text-sm rounded"
        >
          Refresh failed: {refreshError}
        </div>
      )}
    </>
  )
}
