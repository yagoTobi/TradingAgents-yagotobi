import { useState, useEffect } from 'react'
import type { ReactNode } from 'react'
import { Badge } from '@astryxdesign/core/Badge'
import { Banner } from '@astryxdesign/core/Banner'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Spinner } from '@astryxdesign/core/Spinner'
import { Table, proportional } from '@astryxdesign/core/Table'
import type { TableColumn } from '@astryxdesign/core/Table'
import type { CoverageRow } from './svenCarlinTypes'

const API_BASE = import.meta.env.VITE_API_BASE ?? ''

function ratioBadgeVariant(ratio: number): 'success' | 'orange' | 'neutral' {
  if (ratio < 1) return 'success'
  return 'orange'
}

function fmt(val: number | null | undefined): string {
  if (val == null) return '—'
  return val.toLocaleString(undefined, { maximumFractionDigits: 2 })
}

const columns: TableColumn<CoverageRow>[] = [
  { key: 'ticker', header: 'Ticker', width: proportional(1) },
  {
    key: 'priceOrMktCap',
    header: 'Price / MktCap',
    width: proportional(1),
    renderCell: (row: CoverageRow): ReactNode => fmt(row.priceOrMktCap as number | null),
  },
  {
    key: 'intrinsic10pct',
    header: 'Intrinsic (10%)',
    width: proportional(1),
    renderCell: (row: CoverageRow): ReactNode => fmt(row.intrinsic10pct as number | null),
  },
  {
    key: 'ratio',
    header: 'Ratio',
    width: proportional(1),
    renderCell: (row: CoverageRow): ReactNode => {
      const r = row.ratio as number | null
      if (r == null) return '—'
      return <Badge variant={ratioBadgeVariant(r)} label={r.toFixed(2)} />
    },
  },
  { key: 'lynchType', header: 'Lynch Type', width: proportional(1) },
  { key: 'wouldSvenBuy', header: 'Would Buy?', width: proportional(2) },
  { key: 'comment', header: 'Comment', width: proportional(3) },
]

export function SvenCarlinCoverage() {
  const [items, setItems] = useState<CoverageRow[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    setLoading(true)
    setError(null)
    fetch(`${API_BASE}/api/sven-carlin/coverage`)
      .then((r) => r.json() as Promise<{ items: CoverageRow[] }>)
      .then((data) => {
        setItems(Array.isArray(data.items) ? data.items : [])
      })
      .catch((e: unknown) => {
        setError(e instanceof Error ? e.message : 'Failed to load coverage')
      })
      .finally(() => setLoading(false))
  }, [])

  if (loading) {
    return (
      <div className="flex items-center gap-2 py-4" data-testid="coverage-loading">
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
  if (items.length === 0) {
    return <EmptyState title="No coverage data yet." data-testid="coverage-empty" />
  }

  return (
    <div data-testid="coverage-table">
      <Table
        data={items}
        columns={columns}
        idKey="ticker"
        density="compact"
        hasHover
        textOverflow="truncate"
      />
    </div>
  )
}
