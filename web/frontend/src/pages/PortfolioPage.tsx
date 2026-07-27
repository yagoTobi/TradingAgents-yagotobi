// PortfolioPage — orchestrator: state, data fetch, refresh, top-level layout.
// Sub-components: PortfolioAllocation, PortfolioHoldingsTable, PortfolioBucketManager.

import { useState, useEffect, useCallback, useMemo } from 'react'
import { BarChart2, RefreshCw, AlertTriangle, Settings } from 'lucide-react'
import { PortfolioAllocation } from '../components/portfolio/PortfolioAllocation'
import { PortfolioHoldingsTable } from '../components/portfolio/PortfolioHoldingsTable'
import { PortfolioBucketManager } from '../components/portfolio/PortfolioBucketManager'
import { clearSparklineCache } from '../components/portfolio/PortfolioSparkline'
import {
  relativeTime, compareBy,
} from '../components/portfolio/portfolioTypes'
import type {
  PortfolioData, SubcatBucket, PieSlice, SortKey, SortState, GroupedSection,
} from '../components/portfolio/portfolioTypes'

const API_BASE = import.meta.env.VITE_API_BASE ?? ''
const POLL_INTERVAL_MS = 2000

let portfolioCache: PortfolioData | null = null
let sortCache: SortState | null = null
let expandedCache: ReadonlySet<string> = new Set()

export function __resetPortfolioPageCache() {
  portfolioCache = null
  sortCache = null
  expandedCache = new Set()
  clearSparklineCache()
}

export default function PortfolioPage() {
  const [portfolio, setPortfolio] = useState<PortfolioData | null>(portfolioCache)
  const [portfolioLoading, setPortfolioLoading] = useState(portfolioCache === null)
  const [portfolioError, setPortfolioError] = useState<string | null>(null)
  const [refreshAvailable, setRefreshAvailable] = useState(false)
  const [refreshReason, setRefreshReason] = useState('')
  const [refreshing, setRefreshing] = useState(false)
  const [refreshError, setRefreshError] = useState<string | null>(null)
  const [expanded, setExpanded] = useState<Set<string>>(() => new Set(expandedCache))
  const [sort, setSort] = useState<SortState | null>(sortCache)
  const [collapsedSections, setCollapsedSections] = useState<Set<number>>(new Set())
  const [subcatOrder, setSubcatOrder] = useState<Map<number, number>>(new Map())
  const [taxonomy, setTaxonomy] = useState<SubcatBucket[]>([])
  const [showManage, setShowManage] = useState(false)

  useEffect(() => { sortCache = sort }, [sort])
  useEffect(() => { expandedCache = expanded }, [expanded])

  const fetchPortfolio = useCallback(async () => {
    if (portfolioCache === null) setPortfolioLoading(true)
    setPortfolioError(null)
    try {
      const r = await fetch(`${API_BASE}/api/portfolio`)
      if (!r.ok) throw new Error(`HTTP ${r.status}`)
      const data = (await r.json()) as PortfolioData
      portfolioCache = data
      setPortfolio(data)
    } catch (e) {
      setPortfolioError(e instanceof Error ? e.message : 'Fetch failed')
    } finally {
      setPortfolioLoading(false)
    }
  }, [])

  const refreshTaxonomy = useCallback(async () => {
    try {
      const d = await fetch(`${API_BASE}/api/portfolio/subcategories`).then((r) => r.json())
      const buckets: SubcatBucket[] = d.subcategories ?? []
      setTaxonomy(buckets)
      setSubcatOrder(new Map(buckets.map((b) => [b.id, b.sort_order])))
    } catch {}
  }, [])

  useEffect(() => {
    fetch(`${API_BASE}/api/portfolio/refresh`).then((r) => r.json()).then((d) => {
      setRefreshAvailable(Boolean(d.available))
      setRefreshReason(d.reason ?? '')
    }).catch(() => setRefreshAvailable(false))
    fetchPortfolio()
    refreshTaxonomy()
  }, [fetchPortfolio, refreshTaxonomy])

  async function handleRefresh() {
    if (!refreshAvailable || refreshing) return
    setRefreshing(true)
    setRefreshError(null)
    try {
      const postRes = await fetch(`${API_BASE}/api/portfolio/refresh`, { method: 'POST' })
      const postJson = await postRes.json()
      if (postJson.available === false) { setRefreshError(postJson.reason ?? 'Not available'); return }
      const jobId: string = postJson.job_id
      const poll = async (): Promise<void> => {
        const r = await fetch(`${API_BASE}/api/portfolio/refresh/${jobId}`)
        const j = await r.json()
        if (j.status === 'done') { await fetchPortfolio(); return }
        if (j.status === 'error') throw new Error(j.error ?? 'Refresh failed')
        await new Promise((res) => setTimeout(res, POLL_INTERVAL_MS))
        return poll()
      }
      await poll()
    } catch (e) {
      setRefreshError(e instanceof Error ? e.message : 'Refresh error')
    } finally {
      setRefreshing(false)
    }
  }

  const handleAssign = useCallback(async (instrumentKey: string, subcategoryId: number) => {
    const r = await fetch(
      `${API_BASE}/api/portfolio/holdings/${encodeURIComponent(instrumentKey)}/subcategory`,
      { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ subcategory_id: subcategoryId }) },
    )
    if (!r.ok) throw new Error(`${r.status}`)
    await fetchPortfolio()
    await refreshTaxonomy()
  }, [fetchPortfolio, refreshTaxonomy])

  const handleBucketRefresh = useCallback(async () => {
    await refreshTaxonomy()
    await fetchPortfolio()
  }, [refreshTaxonomy, fetchPortfolio])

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

  const positions = portfolio?.positions ?? []
  const asOf = portfolio?.as_of_date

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

  const subcatPieData: PieSlice[] | null = (portfolio?.allocation_by_subcategory?.length ?? 0) > 0
    ? portfolio!.allocation_by_subcategory!.map((s) => ({ name: s.label, value: s.value, color_hex: s.color_hex })) : null
  const sectorFallback: PieSlice[] = (portfolio?.allocation_by_sector?.length ?? 0) > 0
    ? (portfolio?.allocation_by_sector ?? []).map((s) => ({ name: s.sector, value: s.value }))
    : (portfolio?.allocation_by_asset_class ?? []).map((s) => ({ name: s.asset_class, value: s.value }))
  const pieData = subcatPieData ?? sectorFallback
  const pieHeading = subcatPieData ? 'Allocation by subcategory' : ((portfolio?.allocation_by_sector?.length ?? 0) > 0 ? 'Allocation by sector' : 'Allocation')

  return (
    <div data-testid="portfolio-page" className="flex flex-col h-full">
      <div className="flex items-center justify-between px-6 py-4 border-b border-border-neutral">
        <div className="flex items-center gap-3">
          <BarChart2 className="w-5 h-5 text-accent" />
          <h1 className="text-lg font-semibold text-fg">Portfolio</h1>
          {asOf && <span className="text-xs text-muted">Last pulled: {relativeTime(asOf)}</span>}
        </div>
        <div className="flex items-center gap-2">
          <button onClick={() => setShowManage((v) => !v)}
            className="inline-flex items-center gap-2 px-3 py-1.5 text-sm rounded border border-border-neutral text-fg hover:border-accent hover:text-accent transition-colors">
            <Settings size={14} />
            {showManage ? 'Done' : 'Manage buckets'}
          </button>
          <button onClick={handleRefresh} disabled={!refreshAvailable || refreshing}
            title={!refreshAvailable ? refreshReason || 'IBKR Flex not configured' : undefined}
            className="inline-flex items-center gap-2 px-3 py-1.5 text-sm rounded border border-border-neutral text-fg hover:border-accent hover:text-accent disabled:opacity-40 disabled:cursor-not-allowed transition-colors">
            <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? 'animate-spin' : ''}`} />
            {refreshing ? 'Refreshing…' : 'Refresh from IBKR'}
          </button>
        </div>
      </div>

      {showManage && <PortfolioBucketManager taxonomy={taxonomy} onRefresh={handleBucketRefresh} />}

      {portfolio && positions.length > 0 && (
        <div className="flex items-center gap-4 px-6 py-3 border-b border-border-neutral text-sm">
          <span className="text-fg font-semibold">
            €{portfolio.nav_eur?.toLocaleString(undefined, { maximumFractionDigits: 0 })}
          </span>
          <span className="text-muted capitalize">{portfolio.nav_basis}</span>
          {asOf && <span className="text-muted">as of {asOf}</span>}
          <span className="text-muted">{positions.length} position{positions.length !== 1 ? 's' : ''}</span>
          {portfolio.reconciled && (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-medium bg-positive/10 text-positive border border-positive/30">
              Reconciled ✓
            </span>
          )}
        </div>
      )}

      {refreshError && (
        <div
          role="alert"
          className="mx-6 mt-3 px-3 py-2 bg-negative/10 border border-negative/40 text-negative text-sm rounded"
        >
          Refresh failed: {refreshError}
        </div>
      )}

      <div className="flex-1 overflow-auto px-6 pb-4">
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
              {pieData.length > 0 && <PortfolioAllocation data={pieData} heading={pieHeading} />}
              {!portfolio.reconciled && (
                <div className="mb-4 flex items-center gap-2 px-3 py-2 bg-warning/10 border border-warning/40 text-warning text-sm rounded">
                  <AlertTriangle className="w-4 h-4 shrink-0" />
                  <span>Positions shown may be unreconciled as of {portfolio.as_of_date}</span>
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
              />
            </div>
          )
        )}
      </div>
    </div>
  )
}
