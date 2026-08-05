// SvenCarlinPhilosophyQuadrant — scatter chart and table for the stock risk/reward quadrant.

import { useMemo } from 'react'
import type { ReactNode } from 'react'
import {
  ScatterChart, Scatter, XAxis, YAxis, ZAxis, Tooltip,
  ResponsiveContainer, ReferenceLine, LabelList,
} from 'recharts'
import { proportional } from '@astryxdesign/core/Table'
import type { TableColumn } from '@astryxdesign/core/Table'
import { useChartColors } from '../../hooks/useChartColors'
import type { QuadrantPoint } from './svenCarlinTypes'

export type QuadrantRow = QuadrantPoint & Record<string, unknown>

export const quadrantColumns: TableColumn<QuadrantRow>[] = [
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
      const xOffset = count > 1 ? ((i / (count - 1)) - 0.5) * 0.36 : 0
      result.push({ ticker: pt.ticker, name: pt.name ?? pt.ticker, x: xBase + xOffset, y: yBase })
    })
  }
  return result
}

export function QuadrantScatter({ points }: { points: QuadrantPoint[] }) {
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
            type="number" dataKey="x" name="Reward"
            domain={[-0.5, 2.5]} ticks={[0, 1, 2]} tickFormatter={tickFmt}
            tick={{ fill: chartColors.axisTick, fontSize: 11 }} tickLine={false}
            axisLine={{ stroke: chartColors.axisTick }}
            label={{ value: 'Reward →', position: 'insideBottom', offset: -16, fill: chartColors.axisTick, fontSize: 11 }}
          />
          <YAxis
            type="number" dataKey="y" name="Risk"
            domain={[-0.5, 2.5]} ticks={[0, 1, 2]} tickFormatter={tickFmt}
            tick={{ fill: chartColors.axisTick, fontSize: 11 }} tickLine={false}
            axisLine={{ stroke: chartColors.axisTick }}
            label={{ value: '↑ Risk', angle: -90, position: 'insideLeft', offset: 16, fill: chartColors.axisTick, fontSize: 11 }}
          />
          <ZAxis range={[36, 36]} />
          <Tooltip
            cursor={{ strokeDasharray: '3 3' }}
            content={({ payload }) => {
              if (!payload?.length) return null
              const pt = payload[0]?.payload as PlotPoint
              return (
                <div style={{ backgroundColor: chartColors.tooltipBackground, border: `1px solid ${chartColors.tooltipBorder}`, borderRadius: '6px', color: chartColors.tooltipText, fontSize: '12px', padding: '6px 10px' }}>
                  <strong style={{ display: 'block' }}>{pt.ticker}</strong>
                  <span>{pt.name}</span>
                </div>
              )
            }}
          />
          <ReferenceLine x={1} stroke={chartColors.referenceLine} strokeDasharray="4 2" />
          <ReferenceLine y={1} stroke={chartColors.referenceLine} strokeDasharray="4 2" />
          <Scatter data={plotData} fill={chartColors.info} isAnimationActive={false}>
            <LabelList dataKey="ticker" position="top" style={{ fill: chartColors.axisTick, fontSize: 9 }} />
          </Scatter>
        </ScatterChart>
      </ResponsiveContainer>
    </div>
  )
}
