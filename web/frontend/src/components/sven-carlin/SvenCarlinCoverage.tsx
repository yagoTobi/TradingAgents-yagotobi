import { useState, useEffect } from 'react'
import type { ReactNode } from 'react'
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer,
  ReferenceLine, Cell, LabelList,
} from 'recharts'
import { Badge } from '@astryxdesign/core/Badge'
import { Banner } from '@astryxdesign/core/Banner'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Spinner } from '@astryxdesign/core/Spinner'
import { Table, proportional } from '@astryxdesign/core/Table'
import type { TableColumn } from '@astryxdesign/core/Table'
import { useChartColors } from '../../hooks/useChartColors'
import { requestJson } from '../../api/client'
import type { CoverageRow } from './svenCarlinTypes'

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

interface ChartRow {
  ticker: string
  ratio: number
}

function CoverageRatioChart({ items }: { items: CoverageRow[] }) {
  const chartColors = useChartColors()

  const chartData: ChartRow[] = items
    .filter((row): row is CoverageRow & { ratio: number } => row.ratio != null)
    .sort((a, b) => a.ratio - b.ratio)
    .map((row) => ({ ticker: row.ticker, ratio: row.ratio }))

  if (chartData.length === 0) return null

  const chartHeight = chartData.length * 26 + 48

  return (
    <div data-testid="coverage-ratio-chart" className="mb-8">
      <p className="text-xs text-muted uppercase tracking-wider mb-3">
        Price / Intrinsic Value · green = undervalued (ratio &lt; 1) · dashed line = fair value
      </p>
      <ResponsiveContainer width="100%" height={chartHeight}>
        <BarChart
          layout="vertical"
          data={chartData}
          margin={{ top: 0, right: 72, bottom: 0, left: 0 }}
        >
          <XAxis
            type="number"
            tick={{ fill: chartColors.axisTick, fontSize: 10 }}
            tickLine={false}
            axisLine={false}
            domain={[0, 'auto']}
          />
          <YAxis
            type="category"
            dataKey="ticker"
            tick={{ fill: chartColors.axisTick, fontSize: 11 }}
            tickLine={false}
            axisLine={false}
            width={62}
          />
          <Tooltip
            formatter={(value: number) => [`${value.toFixed(2)}x`, 'Ratio']}
            contentStyle={{
              backgroundColor: chartColors.tooltipBackground,
              border: `1px solid ${chartColors.tooltipBorder}`,
              borderRadius: '6px',
              color: chartColors.tooltipText,
              fontSize: '12px',
            }}
          />
          <ReferenceLine
            x={1}
            stroke={chartColors.referenceLine}
            strokeDasharray="4 2"
          />
          <Bar dataKey="ratio" radius={[0, 2, 2, 0]} isAnimationActive={false}>
            <LabelList
              dataKey="ratio"
              position="right"
              formatter={(v: unknown) =>
                typeof v === 'number' ? `${v.toFixed(2)}x` : ''
              }
              style={{ fill: chartColors.axisTick, fontSize: 10 }}
            />
            {chartData.map((entry) => (
              <Cell
                key={entry.ticker}
                fill={entry.ratio < 1 ? chartColors.positive : chartColors.warning}
              />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

export function SvenCarlinCoverage() {
  const [items, setItems] = useState<CoverageRow[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    setLoading(true)
    setError(null)
    requestJson<{ items: CoverageRow[] }>('/api/sven-carlin/coverage', {
      signal: controller.signal,
    })
      .then((data) => {
        setItems(Array.isArray(data.items) ? data.items : [])
      })
      .catch((e: unknown) => {
        if (e instanceof Error && e.name === 'AbortError') return
        setError(e instanceof Error ? e.message : 'Failed to load coverage')
      })
      .finally(() => setLoading(false))
    return () => controller.abort()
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
      <CoverageRatioChart items={items} />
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
