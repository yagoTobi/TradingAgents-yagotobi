// ClosedPositionSinceExitChart — since-exit sparkline + numeric counterfactual.
// Follows PortfolioSparkline's fetch/cache/render pattern exactly.
// Shows price history from exit_date to today with a reference line at exit_avg_price_native.
// Gracefully degrades to numeric-only when history fetch fails or returns empty.

import { useState, useEffect } from 'react'
import { LineChart, Line, XAxis, YAxis, Tooltip, ReferenceLine, ResponsiveContainer } from 'recharts'
import { useChartColors } from '../../hooks/useChartColors'
import type { HistPoint } from './portfolioTypes'

export interface SinceExit {
  pct_change: number | null
  as_of: string | null
}

interface Props {
  symbol: string
  exitDate: string
  exitPrice: number
  isin?: string | null
  se?: SinceExit | null
}

const API_BASE = import.meta.env.VITE_API_BASE ?? ''
const SINCE_EXIT_CACHE = new Map<string, HistPoint[]>()

function SinceExitNumeric({ se }: { se?: SinceExit | null }) {
  if (!se || se.pct_change == null) {
    return <span className="text-muted">—</span>
  }
  const pct = se.pct_change
  const sign = pct >= 0 ? '+' : ''
  const note = pct >= 0 ? 'missed gain' : 'avoided loss'
  return (
    <span
      className="text-xs text-muted"
      title={`As of ${se.as_of ?? '?'} — counterfactual price move since exit, not realised`}
    >
      {sign}{pct.toFixed(1)}%{' '}
      <span className="opacity-70">({note})</span>
    </span>
  )
}

export function ClosedPositionSinceExitChart({ symbol, exitDate, exitPrice, isin, se }: Props) {
  const chartColors = useChartColors()
  const [points, setPoints] = useState<HistPoint[] | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    const cacheKey = `se:${symbol}:${exitDate}:${isin ?? ''}`
    if (SINCE_EXIT_CACHE.has(cacheKey)) {
      setPoints(SINCE_EXIT_CACHE.get(cacheKey)!)
      return
    }
    let alive = true
    const qs = new URLSearchParams({ ticker: symbol })
    qs.set('from', exitDate)
    if (isin) qs.set('isin', isin)
    fetch(`${API_BASE}/api/portfolio/history?${qs.toString()}`)
      .then((r) => r.json())
      .then((d) => {
        if (!alive) return
        const pts = Array.isArray(d.points) ? (d.points as HistPoint[]) : []
        if (pts.length > 0) SINCE_EXIT_CACHE.set(cacheKey, pts)
        setPoints(pts)
      })
      .catch(() => { if (alive) { setFailed(true); setPoints([]) } })
    return () => { alive = false }
  }, [symbol, exitDate, isin])

  const numeric = <SinceExitNumeric se={se} />

  if (failed || (points !== null && points.length === 0)) {
    return numeric
  }

  if (points === null) {
    return (
      <div className="flex flex-col items-end gap-1">
        {numeric}
        <div
          className="w-24 h-8 rounded border border-border bg-surface text-xs text-muted flex items-center justify-center"
          data-testid="since-exit-chart-loading"
        >
          …
        </div>
      </div>
    )
  }

  const last = points[points.length - 1]?.close ?? exitPrice
  const up = last >= exitPrice
  const lineColor = up ? chartColors.positive : chartColors.negative

  return (
    <div className="flex flex-col items-end gap-1" data-testid="since-exit-chart">
      {numeric}
      <div className="w-28">
        <ResponsiveContainer width="100%" height={48}>
          <LineChart data={points} margin={{ top: 2, right: 2, bottom: 0, left: 0 }}>
            <XAxis dataKey="date" hide />
            <YAxis domain={['auto', 'auto']} hide />
            <Tooltip
              formatter={(v: number) => v.toLocaleString(undefined, { maximumFractionDigits: 2 })}
              labelFormatter={(l) => String(l)}
              contentStyle={{
                backgroundColor: chartColors.tooltipBackground,
                border: `1px solid ${chartColors.tooltipBorder}`,
                borderRadius: 6,
                color: chartColors.tooltipText,
                fontSize: 11,
              }}
            />
            <ReferenceLine
              y={exitPrice}
              stroke={chartColors.referenceLine}
              strokeDasharray="4 3"
              strokeWidth={1}
              label={{ value: 'exit', position: 'insideBottomRight', fill: chartColors.referenceLine, fontSize: 8 }}
            />
            <Line
              type="monotone"
              dataKey="close"
              stroke={lineColor}
              strokeWidth={1.5}
              dot={false}
              isAnimationActive={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  )
}

export function clearSinceExitChartCache() {
  SINCE_EXIT_CACHE.clear()
}
