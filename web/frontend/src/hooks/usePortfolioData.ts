// usePortfolioData — owns all portfolio API state: data fetch, taxonomy, and refresh flow.
// Extracted from PortfolioPage.tsx to keep that file under the 250 pure-LOC cap.

import { useState, useEffect, useCallback } from 'react'
import { clearSparklineCache } from '../components/portfolio/PortfolioSparkline'
import type { PortfolioData, SubcatBucket } from '../components/portfolio/portfolioTypes'

const API_BASE = import.meta.env.VITE_API_BASE ?? ''
const POLL_INTERVAL_MS = 2000

let portfolioCache: PortfolioData | null = null

export function __resetPortfolioDataCache() {
  portfolioCache = null
  clearSparklineCache()
}

export interface PortfolioDataResult {
  portfolio: PortfolioData | null
  portfolioLoading: boolean
  portfolioError: string | null
  refreshAvailable: boolean
  refreshReason: string
  refreshing: boolean
  refreshError: string | null
  taxonomy: SubcatBucket[]
  subcatOrder: Map<number, number>
  handleRefresh: () => Promise<void>
  handleAssign: (instrumentKey: string, subcategoryId: number) => Promise<void>
  handleBucketRefresh: () => Promise<void>
}

export function usePortfolioData(): PortfolioDataResult {
  const [portfolio, setPortfolio] = useState<PortfolioData | null>(portfolioCache)
  const [portfolioLoading, setPortfolioLoading] = useState(portfolioCache === null)
  const [portfolioError, setPortfolioError] = useState<string | null>(null)
  const [refreshAvailable, setRefreshAvailable] = useState(false)
  const [refreshReason, setRefreshReason] = useState('')
  const [refreshing, setRefreshing] = useState(false)
  const [refreshError, setRefreshError] = useState<string | null>(null)
  const [taxonomy, setTaxonomy] = useState<SubcatBucket[]>([])
  const [subcatOrder, setSubcatOrder] = useState<Map<number, number>>(new Map())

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

  const handleRefresh = useCallback(async () => {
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
  }, [refreshAvailable, refreshing, fetchPortfolio])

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

  return {
    portfolio,
    portfolioLoading,
    portfolioError,
    refreshAvailable,
    refreshReason,
    refreshing,
    refreshError,
    taxonomy,
    subcatOrder,
    handleRefresh,
    handleAssign,
    handleBucketRefresh,
  }
}
