import { useEffect, useState } from 'react'
import { requestJson } from '../api/client'
import type { HistPoint } from '../components/portfolio/portfolioTypes'

const historyCache = new Map<string, HistPoint[]>()

interface PortfolioHistoryQuery {
  ticker: string
  from?: string | null
  isin?: string | null
}

interface PortfolioHistoryResult {
  points: HistPoint[] | null
  failed: boolean
}

function cacheKey({ ticker, from, isin }: PortfolioHistoryQuery): string {
  return [ticker, from ?? '', isin ?? ''].join(':')
}

export function usePortfolioHistory(
  query: PortfolioHistoryQuery,
): PortfolioHistoryResult {
  const [points, setPoints] = useState<HistPoint[] | null>(null)
  const [failed, setFailed] = useState(false)
  const { ticker, from, isin } = query

  useEffect(() => {
    if (!ticker) {
      setPoints([])
      setFailed(false)
      return
    }

    const key = cacheKey({ ticker, from, isin })
    const cached = historyCache.get(key)
    if (cached) {
      setPoints(cached)
      setFailed(false)
      return
    }

    const controller = new AbortController()
    setPoints(null)
    setFailed(false)
    const params = new URLSearchParams({ ticker })
    if (from) params.set('from', from)
    if (isin) params.set('isin', isin)

    requestJson<{ points?: HistPoint[] }>(
      `/api/portfolio/history?${params.toString()}`,
      { signal: controller.signal },
    )
      .then((data) => {
        const nextPoints = Array.isArray(data.points) ? data.points : []
        if (nextPoints.length > 0) historyCache.set(key, nextPoints)
        setPoints(nextPoints)
      })
      .catch((error: unknown) => {
        if (error instanceof Error && error.name === 'AbortError') return
        setFailed(true)
        setPoints([])
      })

    return () => controller.abort()
  }, [from, isin, ticker])

  return { points, failed }
}

export function clearPortfolioHistoryCache() {
  historyCache.clear()
}
