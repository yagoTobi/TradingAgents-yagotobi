import { useState, useEffect, useCallback } from 'react'
import { Badge } from '@astryxdesign/core/Badge'
import { Banner } from '@astryxdesign/core/Banner'
import { Button } from '@astryxdesign/core/Button'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Spinner } from '@astryxdesign/core/Spinner'
import { Table, proportional, pixel } from '@astryxdesign/core/Table'
import type { TableColumn } from '@astryxdesign/core/Table'
import { StockDetailPanel } from './StockDetailPanel'
import type { StockSummary, StocksResponse } from './svenCarlinTypes'

const API_BASE = import.meta.env.VITE_API_BASE ?? ''

export function StocksTab() {
  const [stocks, setStocks] = useState<StockSummary[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [selectedTicker, setSelectedTicker] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const r = await fetch(`${API_BASE}/api/sven-carlin/stocks`)
      if (!r.ok) throw new Error(`HTTP ${r.status}`)
      const data = (await r.json()) as StocksResponse
      setStocks(Array.isArray(data.items) ? data.items : [])
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load stocks')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const columns: TableColumn<StockSummary>[] = [
    {
      key: 'ticker',
      header: 'Ticker',
      width: pixel(90),
      renderCell: (row) => (
        <Button
          variant="ghost"
          size="sm"
          label={row.ticker}
          onClick={() => setSelectedTicker(row.ticker)}
          data-testid="stock-ticker-btn"
        />
      ),
    },
    {
      key: 'name',
      header: 'Name',
      width: proportional(2),
      renderCell: (row) => row.name ?? '—',
    },
    {
      key: 'sector',
      header: 'Sector',
      width: proportional(1),
      renderCell: (row) => row.sector ?? '—',
    },
    {
      key: 'lynchType',
      header: 'Lynch Type',
      width: pixel(110),
      renderCell: (row) =>
        row.lynchType ? <Badge variant="blue" label={row.lynchType} /> : <>—</>,
    },
    {
      key: 'ratingCurrent',
      header: 'Rating',
      width: pixel(90),
      renderCell: (row) => row.ratingCurrent ?? '—',
    },
  ]

  if (loading) {
    return (
      <div className="flex items-center gap-2 py-8" data-testid="stocks-loading">
        <Spinner />
      </div>
    )
  }

  if (error) {
    return (
      <Banner
        status="error"
        title={error}
        container="section"
        data-testid="stocks-error"
      />
    )
  }

  if (stocks.length === 0) {
    return <EmptyState title="No stocks yet." isCompact data-testid="stocks-empty" />
  }

  return (
    <div className="space-y-4" data-testid="stocks-tab">
      <Table
        data={stocks}
        columns={columns}
        idKey="ticker"
        density="compact"
        dividers="rows"
        hasHover
        data-testid="stocks-table"
      />
      {selectedTicker && (
        <StockDetailPanel
          ticker={selectedTicker}
          onClose={() => setSelectedTicker(null)}
        />
      )}
    </div>
  )
}
