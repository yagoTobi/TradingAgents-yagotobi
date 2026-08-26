// usePortfolioData — owns all portfolio API state: data fetch, taxonomy, and refresh flow.
// Extracted from PortfolioPage.tsx to keep that file under the 250 pure-LOC cap.

import { useState, useEffect, useCallback, useRef } from 'react'
import type { PortfolioData, SubcatBucket } from '../components/portfolio/portfolioTypes'
import { requestJson } from '../api/client'
import { pollUntil } from '../api/polling'
import { clearPortfolioHistoryCache } from './usePortfolioHistory'

const POLL_INTERVAL_MS = 2000
const POLL_TIMEOUT_MS = 10 * 60 * 1000

let portfolioCache: PortfolioData | null = null

export function __resetPortfolioDataCache() {
  portfolioCache = null
  clearPortfolioHistoryCache()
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
  taxonomyError: string | null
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
  const [taxonomyError, setTaxonomyError] = useState<string | null>(null)
  const [subcatOrder, setSubcatOrder] = useState<Map<number, number>>(new Map())
  const refreshControllerRef = useRef<AbortController | null>(null)

  const fetchPortfolio = useCallback(async (signal?: AbortSignal) => {
    if (portfolioCache === null) setPortfolioLoading(true)
    setPortfolioError(null)
    try {
      const data = await requestJson<PortfolioData>('/api/portfolio', { signal })
      portfolioCache = data
      setPortfolio(data)
    } catch (e) {
      setPortfolioError(e instanceof Error ? e.message : 'Fetch failed')
    } finally {
      setPortfolioLoading(false)
    }
  }, [])

  const refreshTaxonomy = useCallback(async (signal?: AbortSignal) => {
    setTaxonomyError(null)
    try {
      const d = await requestJson<{ subcategories?: SubcatBucket[] }>(
        '/api/portfolio/subcategories',
        { signal },
      )
      const buckets: SubcatBucket[] = d.subcategories ?? []
      setTaxonomy(buckets)
      setSubcatOrder(new Map(buckets.map((b) => [b.id, b.sort_order])))
    } catch (e) {
      if (e instanceof Error && e.name === 'AbortError') return
      setTaxonomyError(e instanceof Error ? e.message : 'Taxonomy load failed')
    }
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    requestJson<{ available?: boolean; reason?: string }>('/api/portfolio/refresh', {
      signal: controller.signal,
    })
      .then((d) => {
        setRefreshAvailable(Boolean(d.available))
        setRefreshReason(d.reason ?? '')
      })
      .catch(() => setRefreshAvailable(false))
    fetchPortfolio(controller.signal)
    refreshTaxonomy(controller.signal)
    return () => {
      controller.abort()
      refreshControllerRef.current?.abort()
    }
  }, [fetchPortfolio, refreshTaxonomy])

  useEffect(() => {
    const revalidate = () => {
      if (document.visibilityState === 'visible') void fetchPortfolio()
    }
    window.addEventListener('focus', revalidate)
    document.addEventListener('visibilitychange', revalidate)
    return () => {
      window.removeEventListener('focus', revalidate)
      document.removeEventListener('visibilitychange', revalidate)
    }
  }, [fetchPortfolio])

  const handleRefresh = useCallback(async () => {
    if (!refreshAvailable || refreshing) return
    setRefreshing(true)
    setRefreshError(null)
    const controller = new AbortController()
    refreshControllerRef.current?.abort()
    refreshControllerRef.current = controller
    try {
      const postJson = await requestJson<{ available?: boolean; reason?: string; job_id?: string }>(
        '/api/portfolio/refresh',
        { method: 'POST', signal: controller.signal },
      )
      if (postJson.available === false) { setRefreshError(postJson.reason ?? 'Not available'); return }
      const jobId = postJson.job_id
      if (!jobId) throw new Error('Refresh job was not created')
      const result = await pollUntil({
        load: (signal) => requestJson<{ status: string; error?: string }>(
          `/api/portfolio/refresh/${encodeURIComponent(jobId)}`,
          { signal },
        ),
        isTerminal: (value) => value.status === 'done' || value.status === 'error',
        intervalMs: POLL_INTERVAL_MS,
        timeoutMs: POLL_TIMEOUT_MS,
        signal: controller.signal,
      })
      if (result.status === 'error') throw new Error(result.error ?? 'Refresh failed')
      await fetchPortfolio(controller.signal)
    } catch (e) {
      if (e instanceof Error && e.name === 'AbortError') return
      setRefreshError(e instanceof Error ? e.message : 'Refresh error')
    } finally {
      if (refreshControllerRef.current === controller) refreshControllerRef.current = null
      setRefreshing(false)
    }
  }, [refreshAvailable, refreshing, fetchPortfolio])

  const handleAssign = useCallback(async (instrumentKey: string, subcategoryId: number) => {
    await requestJson(
      `/api/portfolio/holdings/${encodeURIComponent(instrumentKey)}/subcategory`,
      {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ subcategory_id: subcategoryId }),
      },
    )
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
    taxonomyError,
    subcatOrder,
    handleRefresh,
    handleAssign,
    handleBucketRefresh,
  }
}
