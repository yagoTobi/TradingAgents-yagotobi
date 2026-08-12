import { useEffect, useMemo, useState } from 'react'
import { getPortfolioReturnsBatch } from '../api/portfolio'
import type { PortfolioReturnInstrumentRequest } from '../api/portfolio'
import {
  portfolioPositionKey,
  type Position,
  type PriceReturns,
} from '../components/portfolio/portfolioTypes'

const returnsCache = new Map<string, PriceReturns>()

export function __resetPortfolioReturnsCache() {
  returnsCache.clear()
}

export function usePortfolioReturns(
  positions: Position[],
  enabled = true,
): ReadonlyMap<string, PriceReturns> {
  const instruments = useMemo<PortfolioReturnInstrumentRequest[]>(() => {
    const unique = new Map<string, PortfolioReturnInstrumentRequest>()
    for (const position of positions) {
      const ticker = position.analyst_ticker?.trim()
      if (!ticker) continue
      const key = portfolioPositionKey(position)
      unique.set(key, { key, ticker, isin: position.isin })
    }
    return [...unique.values()]
  }, [positions])

  const [returnsByKey, setReturnsByKey] = useState<Map<string, PriceReturns>>(
    () => new Map(),
  )

  useEffect(() => {
    const cached = new Map<string, PriceReturns>()
    for (const instrument of instruments) {
      const value = returnsCache.get(instrument.key)
      if (value) cached.set(instrument.key, value)
    }
    setReturnsByKey(cached)

    const missing = instruments.filter((instrument) => !returnsCache.has(instrument.key))
    if (!enabled || missing.length === 0) return

    const controller = new AbortController()
    getPortfolioReturnsBatch(missing, controller.signal)
      .then(({ items }) => {
        const next = new Map(cached)
        for (const item of items) {
          const { key, ...returns } = item
          returnsCache.set(key, returns)
          next.set(key, returns)
        }
        setReturnsByKey(next)
      })
      .catch((error) => {
        if (error instanceof Error && error.name === 'AbortError') return
        // Return windows are supplementary; holdings remain usable as dashes.
      })

    return () => controller.abort()
  }, [enabled, instruments])

  return returnsByKey
}
