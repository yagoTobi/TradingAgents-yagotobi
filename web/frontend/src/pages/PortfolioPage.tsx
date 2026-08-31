// PortfolioPage — thin composition root: calls usePortfolioData, wires UI state, renders layout.
// Data-fetching extracted to hooks/usePortfolioData.ts; header cluster to PortfolioHeader.tsx.

import { useState, useEffect, useCallback, useMemo } from 'react'
import { BarChart2, AlertTriangle } from 'lucide-react'
import { Banner } from '@astryxdesign/core/Banner'
import { Grid } from '@astryxdesign/core/Grid'
import { Tab, TabList } from '@astryxdesign/core/TabList'
import { PortfolioAllocation } from '../components/portfolio/PortfolioAllocation'
import { PortfolioPerformanceHeatmap } from '../components/portfolio/PortfolioPerformanceHeatmap'
import { PortfolioHoldingsTable } from '../components/portfolio/PortfolioHoldingsTable'
import { PortfolioBucketManager } from '../components/portfolio/PortfolioBucketManager'
import { PortfolioHeader } from '../components/portfolio/PortfolioHeader'
import { ClosedPositionsTable } from '../components/portfolio/ClosedPositionsTable'
import { WatchlistTab } from '../components/portfolio/WatchlistTab'
import { usePortfolioData, __resetPortfolioDataCache } from '../hooks/usePortfolioData'
import {
  usePortfolioReturns,
  __resetPortfolioReturnsCache,
} from '../hooks/usePortfolioReturns'
import { compareBy, allocationWithCash } from '../components/portfolio/portfolioTypes'
import type { SortKey, SortState, GroupedSection, PieSlice } from '../components/portfolio/portfolioTypes'

type PortfolioTab = 'holdings' | 'closed' | 'watchlist'
const TAB_LABELS: Record<PortfolioTab, string> = {
  holdings: 'Holdings',
  closed: 'Closed Positions',
  watchlist: 'Watchlist',
}

let sortCache: SortState | null = null
let expandedCache: ReadonlySet<string> = new Set()

export function __resetPortfolioPageCache() {
  __resetPortfolioDataCache()
  __resetPortfolioReturnsCache()
  sortCache = null
  expandedCache = new Set()
}

export default function PortfolioPage() {
  const {
    portfolio, portfolioLoading, portfolioError,
    refreshAvailable, refreshReason, refreshing, refreshError,
    taxonomy, taxonomyError, subcatOrder,
    handleRefresh, handleAssign, handleBucketRefresh,
  } = usePortfolioData()

  const [expanded, setExpanded] = useState<Set<string>>(() => new Set(expandedCache))
  const [sort, setSort] = useState<SortState | null>(sortCache)
  const [collapsedSections, setCollapsedSections] = useState<Set<number>>(new Set())
  const [showManage, setShowManage] = useState(false)
  const [activeTab, setActiveTab] = useState<PortfolioTab>('holdings')

  useEffect(() => { sortCache = sort }, [sort])
  useEffect(() => { expandedCache = expanded }, [expanded])

  const toggleExpand = useCallback((rowKey: string) => {
    setExpanded((prev) => { const n = new Set(prev); n.has(rowKey) ? n.delete(rowKey) : n.add(rowKey); return n })
  }, [])

  const toggleSection = useCallback((id: number) => {
    setCollapsedSections((prev) => { const n = new Set(prev); n.has(id) ? n.delete(id) : n.add(id); return n })
  }, [])

  const handleSort = useCallback((key: SortKey) => {
    setSort((prev) => {
      if (!prev || prev.key !== key) return { key, dir: 'desc' }
      if (prev.dir === 'desc') return { key, dir: 'asc' }
      return null
    })
  }, [])

  const positions = useMemo(() => portfolio?.positions ?? [], [portfolio])
  const closedData = portfolio?.closed_history ?? null
  const asOf = portfolio?.as_of_date
  const returnsByKey = usePortfolioReturns(positions, activeTab === 'holdings')

  const sortedPositions = useMemo(() => {
    if (!sort) return positions
    return [...positions].sort((a, b) => compareBy(a, b, sort))
  }, [positions, sort])

  const grouped = useMemo<GroupedSection[]>(() => {
    const map = new Map<number, GroupedSection>()
    for (const p of sortedPositions) {
      const sc = p.subcategory ?? { id: 0, label: 'Unassigned', color_hex: 'var(--color-text-secondary)' }
      if (!map.has(sc.id)) map.set(sc.id, { subcat: sc, rows: [] })
      map.get(sc.id)!.rows.push(p)
    }
    return [...map.values()].sort((a, b) => (subcatOrder.get(a.subcat.id) ?? 999) - (subcatOrder.get(b.subcat.id) ?? 999))
  }, [sortedPositions, subcatOrder])

  const subcatPieData = useMemo<PieSlice[] | null>(() => {
    if ((portfolio?.allocation_by_subcategory?.length ?? 0) === 0) return null
    return portfolio!.allocation_by_subcategory!.map((slice) => ({
      name: slice.label,
      value: slice.value,
      color_hex: slice.color_hex,
      children: positions
        .filter((position) => position.subcategory?.label === slice.label)
        .map((position) => ({
          name: position.analyst_ticker || position.symbol || position.name,
          value: position.value,
        })),
    }))
  }, [portfolio?.allocation_by_subcategory, positions])
  const sectorFallback: PieSlice[] = (portfolio?.allocation_by_sector?.length ?? 0) > 0
    ? (portfolio?.allocation_by_sector ?? []).map((s) => ({ name: s.sector, value: s.value }))
    : (portfolio?.allocation_by_asset_class ?? []).map((s) => ({ name: s.asset_class, value: s.value }))
  const pieData = allocationWithCash(subcatPieData ?? sectorFallback, portfolio?.cash?.total_base)
  const pieHeading = subcatPieData ? 'Allocation by subcategory' : ((portfolio?.allocation_by_sector?.length ?? 0) > 0 ? 'Allocation by sector' : 'Allocation')
  return (
    <div data-testid="portfolio-page" className="flex flex-col h-full">
      <PortfolioHeader
        asOf={asOf ?? undefined}
        portfolio={portfolio}
        positions={positions}
        refreshAvailable={refreshAvailable}
        refreshReason={refreshReason}
        refreshing={refreshing}
        refreshError={refreshError}
        showManage={showManage}
        onShowManageToggle={() => setShowManage((v) => !v)}
        onRefresh={handleRefresh}
      />

      {showManage && <PortfolioBucketManager taxonomy={taxonomy} onRefresh={handleBucketRefresh} />}
      {showManage && taxonomyError && (
        <Banner status="error" title="Portfolio buckets could not be loaded" description={taxonomyError} />
      )}

      <div className="px-6 pt-2">
        <TabList
          value={activeTab}
          onChange={(value) => setActiveTab(value as PortfolioTab)}
          size="sm"
          hasDivider
          aria-label="Portfolio views"
        >
          {(['holdings', 'closed', 'watchlist'] as PortfolioTab[]).map((tab) => (
            <Tab
              key={tab}
              value={tab}
              label={TAB_LABELS[tab]}
              data-testid={`tab-${tab}`}
            />
          ))}
        </TabList>
      </div>

      <div data-testid="portfolio-content" className="w-full min-w-0 flex-1 overflow-auto px-6 pb-4">
        {activeTab === 'watchlist' ? (
          <WatchlistTab taxonomy={taxonomy} positions={positions} />
        ) : activeTab === 'closed' ? (
          <div className="pt-4">
            <ClosedPositionsTable payload={closedData} />
          </div>
        ) : (
          <>
            {portfolioLoading && !portfolio && (
              <p role="status" aria-live="polite" className="text-muted text-sm flex items-center gap-2">
                Loading portfolio…
              </p>
            )}
            {portfolioError && !portfolioLoading && !portfolio && (
              <p role="alert" className="text-negative text-sm">
                Failed to load portfolio: {portfolioError}
              </p>
            )}
            {portfolio && (
              positions.length === 0 ? (
                <div className="flex flex-col items-center justify-center h-full text-center py-16">
                  <BarChart2 className="w-8 h-8 text-muted mb-4" />
                  <p className="text-muted text-sm">No positions found. Run a Flex pull to populate your portfolio.</p>
                </div>
              ) : (
                <div className="pt-4">
                  <section aria-label="Portfolio overview" className="mb-6">
                    <Grid columns={{ minWidth: 520, max: 2, repeat: 'fit' }} gap={6}>
                      {pieData.length > 0 && (
                        <PortfolioAllocation
                          data={pieData}
                          heading={pieHeading}
                        />
                      )}
                      <PortfolioPerformanceHeatmap
                        positions={positions}
                        returnsByKey={returnsByKey}
                      />
                    </Grid>
                  </section>
                  {!portfolio.reconciled && (
                    <div className="mb-4 flex items-center gap-2 px-3 py-2 bg-warning/10 border border-warning/40 text-warning text-sm rounded">
                      <AlertTriangle className="w-4 h-4 shrink-0" />
                      <span>
                        {portfolio.holdings_basis === 'broker'
                          ? `Holdings match the IBKR snapshot as of ${portfolio.as_of_date}; ledger history differs, so lots and realized P&L may be incomplete.`
                          : `Positions shown may be unreconciled as of ${portfolio.as_of_date}.`}
                      </span>
                    </div>
                  )}
                  <PortfolioHoldingsTable
                    grouped={grouped}
                    sort={sort}
                    onSort={handleSort}
                    expanded={expanded}
                    onToggleExpand={toggleExpand}
                    collapsedSections={collapsedSections}
                    onToggleSection={toggleSection}
                    taxonomy={taxonomy}
                    onAssign={handleAssign}
                    returnsByKey={returnsByKey}
                  />
                </div>
              )
            )}
          </>
        )}
      </div>
    </div>
  )
}
