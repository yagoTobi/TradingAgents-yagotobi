import { useCallback, useEffect, useState } from 'react'
import { requestJson } from '../../api/client'
import type { PortfolioAnalytics } from './types'

export function usePortfolioAnalytics() {
  const [data, setData] = useState<PortfolioAnalytics | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async (signal?: AbortSignal) => {
    setError(null)
    try {
      setData(await requestJson<PortfolioAnalytics>('/api/portfolio/analytics', { signal }))
    } catch (caught) {
      if (caught instanceof Error && caught.name === 'AbortError') return
      setError(caught instanceof Error ? caught.message : 'Portfolio analytics could not be loaded')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    load(controller.signal)
    return () => controller.abort()
  }, [load])

  return { data, loading, error, reload: load }
}
