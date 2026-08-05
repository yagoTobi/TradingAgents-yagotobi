// useWatchlist — CRUD state and price data for watchlist entries (cockpit T29).

import { useState, useEffect, useCallback } from 'react'

const API_BASE = import.meta.env.VITE_API_BASE ?? ''

export interface WatchlistEntry {
  watchlist_id: number
  instrument_key: string
  symbol: string
  isin: string | null
  subcategory_id: number
  thesis_note: string
  trigger_price: number | null
  trigger_direction: string | null
  created_at: number
  updated_at: number
  archived_at: number | null
}

export interface WatchlistPriceData {
  latest_close: number | null
  windows: Record<string, { pct: number; start_date: string; start_close: number } | null>
}

export interface WatchlistCreateParams {
  symbol: string
  thesis_note: string
  isin?: string | null
  subcategory_id?: number | null
  trigger_price?: number | null
  trigger_direction?: string | null
}

export interface WatchlistUpdateParams {
  subcategory_id?: number | null
  thesis_note?: string | null
  trigger_price?: number | null
  trigger_direction?: string | null
  archived?: boolean | null
}

async function callApi<T>(url: string, init?: RequestInit): Promise<T> {
  const r = await fetch(url, init)
  if (!r.ok) {
    const d = await r.json().catch(() => ({})) as { detail?: string }
    throw new Error(d.detail ?? `HTTP ${r.status}`)
  }
  return r.json() as Promise<T>
}

async function fetchPrices(entries: WatchlistEntry[]): Promise<Map<string, WatchlistPriceData | null>> {
  const seen = new Set<string>()
  const unique = entries.filter((e) => { if (seen.has(e.symbol)) return false; seen.add(e.symbol); return true })
  const settled = await Promise.allSettled(
    unique.map(async (e) => {
      const q = new URLSearchParams({ ticker: e.symbol })
      if (e.isin) q.set('isin', e.isin)
      const r = await fetch(`${API_BASE}/api/portfolio/returns?${q}`)
      const d = r.ok ? await r.json() : null
      const pd: WatchlistPriceData | null = d
        ? { latest_close: d.latest_close ?? null, windows: d.windows ?? {} }
        : null
      return [e.symbol, pd] as const
    })
  )
  return new Map(settled.flatMap((s) => s.status === 'fulfilled' ? [s.value] : []))
}

export function useWatchlist() {
  const [entries, setEntries] = useState<WatchlistEntry[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [prices, setPrices] = useState<Map<string, WatchlistPriceData | null>>(new Map())

  const refresh = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const d = await callApi<{ available?: boolean; entries?: WatchlistEntry[] }>(
        `${API_BASE}/api/portfolio/watchlist`
      )
      const list = d.available === false ? [] : (d.entries ?? [])
      setEntries(list)
      if (list.length) setPrices(await fetchPrices(list))
      else setPrices(new Map())
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Load failed')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { refresh() }, [refresh])

  const createEntry = useCallback(async (p: WatchlistCreateParams): Promise<WatchlistEntry> => {
    const entry = await callApi<WatchlistEntry>(`${API_BASE}/api/portfolio/watchlist`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(p),
    })
    await refresh()
    return entry
  }, [refresh])

  const updateEntry = useCallback(async (id: number, p: WatchlistUpdateParams): Promise<WatchlistEntry> => {
    const entry = await callApi<WatchlistEntry>(`${API_BASE}/api/portfolio/watchlist/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(p),
    })
    await refresh()
    return entry
  }, [refresh])

  const deleteEntry = useCallback(async (id: number): Promise<void> => {
    await callApi(`${API_BASE}/api/portfolio/watchlist/${id}`, { method: 'DELETE' })
    await refresh()
  }, [refresh])

  return { entries, loading, error, prices, refresh, createEntry, updateEntry, deleteEntry }
}
