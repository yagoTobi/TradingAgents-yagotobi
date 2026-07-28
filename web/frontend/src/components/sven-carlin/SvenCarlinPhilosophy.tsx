import { useState, useEffect, useMemo } from 'react'
import type { ReactNode } from 'react'
import {
  ScatterChart, Scatter, XAxis, YAxis, ZAxis, Tooltip,
  ResponsiveContainer, ReferenceLine, LabelList,
} from 'recharts'
import { Banner } from '@astryxdesign/core/Banner'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Heading } from '@astryxdesign/core/Heading'
import { Spinner } from '@astryxdesign/core/Spinner'
import { Table, proportional } from '@astryxdesign/core/Table'
import type { TableColumn } from '@astryxdesign/core/Table'
import { Text } from '@astryxdesign/core/Text'
import { useChartColors } from '../../hooks/useChartColors'
import type {
  PhilosophyData,
  PhilosophyQuote,
  PhilosophyRule,
  QuadrantPoint,
} from './svenCarlinTypes'

const API_BASE = import.meta.env.VITE_API_BASE ?? ''

type QuadrantRow = QuadrantPoint & Record<string, unknown>

const quadrantColumns: TableColumn<QuadrantRow>[] = [
  { key: 'ticker', header: 'Ticker', width: proportional(1) },
  { key: 'name', header: 'Name', width: proportional(2) },
  {
    key: 'risk',
    header: 'Risk',
    width: proportional(1),
    renderCell: (row: QuadrantRow): ReactNode => String(row.risk ?? '—'),
  },
  {
    key: 'reward',
    header: 'Reward',
    width: proportional(1),
    renderCell: (row: QuadrantRow): ReactNode => String(row.reward ?? '—'),
  },
]

// Maps qualitative strings to a numeric axis position (0=low, 1=medium, 2=high).
// Defensive: any unexpected value falls back to 1 (medium) rather than crashing.
const LEVEL_MAP: Record<string, number> = { low: 0, medium: 1, high: 2 }

function toAxisNum(val: string | number | null | undefined): number {
  if (typeof val === 'number') return Math.max(0, Math.min(2, Math.round(val)))
  if (typeof val === 'string') {
    const mapped = LEVEL_MAP[val.toLowerCase()]
    return mapped !== undefined ? mapped : 1
  }
  return 1
}

interface PlotPoint {
  ticker: string
  name: string
  x: number
  y: number
}

// Fan out points that share the same (x, y) so labels remain legible.
function buildPlotData(points: QuadrantPoint[]): PlotPoint[] {
  const groups = new Map<string, QuadrantPoint[]>()
  for (const pt of points) {
    const key = `${toAxisNum(pt.reward)},${toAxisNum(pt.risk)}`
    if (!groups.has(key)) groups.set(key, [])
    groups.get(key)!.push(pt)
  }

  const result: PlotPoint[] = []
  for (const [key, pts] of groups.entries()) {
    const parts = key.split(',').map(Number)
    const xBase = parts[0] ?? 1
    const yBase = parts[1] ?? 1
    const count = pts.length
    pts.forEach((pt, i) => {
      // Spread horizontally within ±0.18 so points stay inside their quadrant.
      const xOffset = count > 1 ? ((i / (count - 1)) - 0.5) * 0.36 : 0
      result.push({
        ticker: pt.ticker,
        name: pt.name ?? pt.ticker,
        x: xBase + xOffset,
        y: yBase,
      })
    })
  }
  return result
}

function QuadrantScatter({ points }: { points: QuadrantPoint[] }) {
  const chartColors = useChartColors()
  const plotData = useMemo(() => buildPlotData(points), [points])

  if (plotData.length === 0) return null

  const axisLabels: Record<number, string> = { 0: 'Low', 1: 'Medium', 2: 'High' }
  const tickFmt = (v: number) => axisLabels[v] ?? ''

  return (
    <div data-testid="quadrant-scatter">
      <ResponsiveContainer width="100%" height={340}>
        <ScatterChart margin={{ top: 24, right: 40, bottom: 32, left: 60 }}>
          <XAxis
            type="number"
            dataKey="x"
            name="Reward"
            domain={[-0.5, 2.5]}
            ticks={[0, 1, 2]}
            tickFormatter={tickFmt}
            tick={{ fill: chartColors.axisTick, fontSize: 11 }}
            tickLine={false}
            axisLine={{ stroke: chartColors.axisTick }}
            label={{
              value: 'Reward →',
              position: 'insideBottom',
              offset: -16,
              fill: chartColors.axisTick,
              fontSize: 11,
            }}
          />
          <YAxis
            type="number"
            dataKey="y"
            name="Risk"
            domain={[-0.5, 2.5]}
            ticks={[0, 1, 2]}
            tickFormatter={tickFmt}
            tick={{ fill: chartColors.axisTick, fontSize: 11 }}
            tickLine={false}
            axisLine={{ stroke: chartColors.axisTick }}
            label={{
              value: '↑ Risk',
              angle: -90,
              position: 'insideLeft',
              offset: 16,
              fill: chartColors.axisTick,
              fontSize: 11,
            }}
          />
          <ZAxis range={[36, 36]} />
          <Tooltip
            cursor={{ strokeDasharray: '3 3' }}
            content={({ payload }) => {
              if (!payload?.length) return null
              const pt = payload[0]?.payload as PlotPoint
              return (
                <div
                  style={{
                    backgroundColor: chartColors.tooltipBackground,
                    border: `1px solid ${chartColors.tooltipBorder}`,
                    borderRadius: '6px',
                    color: chartColors.tooltipText,
                    fontSize: '12px',
                    padding: '6px 10px',
                  }}
                >
                  <strong style={{ display: 'block' }}>{pt.ticker}</strong>
                  <span>{pt.name}</span>
                </div>
              )
            }}
          />
          <ReferenceLine x={1} stroke={chartColors.referenceLine} strokeDasharray="4 2" />
          <ReferenceLine y={1} stroke={chartColors.referenceLine} strokeDasharray="4 2" />
          <Scatter data={plotData} fill={chartColors.info} isAnimationActive={false}>
            <LabelList
              dataKey="ticker"
              position="top"
              style={{ fill: chartColors.axisTick, fontSize: 9 }}
            />
          </Scatter>
        </ScatterChart>
      </ResponsiveContainer>
    </div>
  )
}

export function SvenCarlinPhilosophy() {
  const [data, setData] = useState<PhilosophyData | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    setLoading(true)
    setError(null)
    fetch(`${API_BASE}/api/sven-carlin/philosophy`)
      .then((r) => r.json() as Promise<PhilosophyData>)
      .then(setData)
      .catch((e: unknown) => {
        setError(e instanceof Error ? e.message : 'Failed to load philosophy')
      })
      .finally(() => setLoading(false))
  }, [])

  if (loading) {
    return (
      <div className="flex items-center gap-2 py-4" data-testid="philosophy-loading">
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
        data-testid="philosophy-error"
      />
    )
  }
  if (!data) {
    return <EmptyState title="No philosophy data yet." data-testid="philosophy-empty" />
  }

  const rules = Array.isArray(data.philosophy?.rules)
    ? (data.philosophy.rules as PhilosophyRule[])
    : []
  const quotes = Array.isArray(data.philosophy?.quotes)
    ? (data.philosophy.quotes as PhilosophyQuote[])
    : []
  const points: QuadrantRow[] = Array.isArray(data.quadrant?.points)
    ? (data.quadrant.points as QuadrantRow[])
    : []

  const portfolioGroups = Array.from(new Set(rules.map((r) => r.portfolio ?? '')))

  return (
    <div className="space-y-8" data-testid="philosophy-content">
      {data.philosophy?.marketView2026 && (
        <div className="space-y-1">
          <Heading level={4}>Market View (2026)</Heading>
          <Text type="body" as="p">
            {String(data.philosophy.marketView2026)}
          </Text>
        </div>
      )}

      {rules.length > 0 && (
        <div className="space-y-4">
          <Heading level={4}>Investment Rules</Heading>
          {portfolioGroups.map((portfolio) => (
            <div key={portfolio} className="space-y-1">
              {portfolio && (
                <Text type="label" weight="semibold" display="block">
                  {portfolio}
                </Text>
              )}
              <ul className="list-disc list-inside space-y-0.5">
                {rules
                  .filter((r) => (r.portfolio ?? '') === portfolio)
                  .map((r, i) => (
                    <li key={i}>
                      <Text type="body">{r.rule}</Text>
                    </li>
                  ))}
              </ul>
            </div>
          ))}
        </div>
      )}

      {quotes.length > 0 && (
        <div className="space-y-3">
          <Heading level={4}>Quotes</Heading>
          {quotes.map((q, i) => (
            <blockquote key={i} className="border-l-2 border-primary pl-4 space-y-0.5">
              <Text type="body" color="secondary" as="p">
                &ldquo;{q.text}&rdquo;
              </Text>
              {(q.source ?? q.topic) && (
                <Text type="supporting" color="secondary" display="block">
                  {[q.source, q.topic].filter(Boolean).join(' — ')}
                </Text>
              )}
            </blockquote>
          ))}
        </div>
      )}

      {points.length > 0 && (
        <div className="space-y-4">
          <Heading level={4}>Stock Quadrant</Heading>
          <QuadrantScatter points={points} />
          <Table
            data={points}
            columns={quadrantColumns}
            idKey="ticker"
            density="compact"
          />
        </div>
      )}
    </div>
  )
}
