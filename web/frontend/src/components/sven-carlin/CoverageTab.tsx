import { useState, useEffect, useCallback } from 'react'
import { Badge } from '@astryxdesign/core/Badge'
import { Banner } from '@astryxdesign/core/Banner'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Spinner } from '@astryxdesign/core/Spinner'
import { Table, proportional, pixel } from '@astryxdesign/core/Table'
import type { TableColumn } from '@astryxdesign/core/Table'
import type { CoverageRow, CoverageResponse } from './svenCarlinTypes'

const API_BASE = import.meta.env.VITE_API_BASE ?? ''

function ratioBadgeVariant(ratio: number): 'green' | 'neutral' | 'orange' | 'red' {
  if (ratio < 0.8) return 'green'
  if (ratio <= 1.0) return 'neutral'
  if (ratio <= 1.3) return 'orange'
  return 'red'
}

const COLUMNS: TableColumn<CoverageRow>[] = [
  {
    key: 'ticker',
    header: 'Ticker',
    width: pixel(90),
    renderCell: (row) => (
      <span className="font-medium text-primary">{row.ticker}</span>
    ),
  },
  {
    key: 'priceOrMktCap',
    header: 'Price / Mkt Cap',
    width: pixel(130),
    align: 'end',
    renderCell: (row) =>
      typeof row.priceOrMktCap === 'number'
        ? row.priceOrMktCap.toLocaleString()
        : '—',
  },
  {
    key: 'intrinsic10pct',
    header: 'Intrinsic (10%)',
    width: pixel(130),
    align: 'end',
    renderCell: (row) =>
      typeof row.intrinsic10pct === 'number'
        ? row.intrinsic10pct.toLocaleString()
        : '—',
  },
  {
    key: 'ratio',
    header: 'Price / Intrinsic',
    width: pixel(130),
    align: 'center',
    renderCell: (row) =>
      typeof row.ratio === 'number' ? (
        <Badge
          variant={ratioBadgeVariant(row.ratio)}
          label={row.ratio.toFixed(2)}
        />
      ) : (
        '—'
      ),
  },
  {
    key: 'lynchType',
    header: 'Lynch Type',
    width: pixel(100),
    renderCell: (row) => row.lynchType ?? '—',
  },
  {
    key: 'wouldSvenBuy',
    header: 'Buy?',
    width: pixel(70),
    renderCell: (row) => row.wouldSvenBuy ?? '—',
  },
  {
    key: 'comment',
    header: 'Comment',
    width: proportional(1),
    renderCell: (row) => row.comment ?? '—',
  },
]

export function CoverageTab() {
  const [rows, setRows] = useState<CoverageRow[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const r = await fetch(`${API_BASE}/api/sven-carlin/coverage`)
      if (!r.ok) throw new Error(`HTTP ${r.status}`)
      const data = (await r.json()) as CoverageResponse
      setRows(Array.isArray(data.items) ? data.items : [])
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load coverage')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  if (loading) {
    return (
      <div className="flex items-center gap-2 py-8" data-testid="coverage-loading">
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
        data-testid="coverage-error"
      />
    )
  }

  if (rows.length === 0) {
    return <EmptyState title="No coverage data yet." isCompact data-testid="coverage-empty" />
  }

  return (
    <Table
      data={rows}
      columns={COLUMNS}
      idKey="ticker"
      density="compact"
      dividers="rows"
      hasHover
      data-testid="coverage-table"
    />
  )
}
