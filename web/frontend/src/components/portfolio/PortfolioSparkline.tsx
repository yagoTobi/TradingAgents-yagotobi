// PortfolioSparkline — 6-month price history sparkline with buy reference lines.
// Uses useChartColors() for all chart-internal colours (replaces SNAPSHOT_COLORS).

import { useState, useEffect } from 'react'
import { LineChart, Line, XAxis, YAxis, Tooltip, ReferenceLine, ResponsiveContainer } from 'recharts'
import { ArrowUpRight } from 'lucide-react'
import { useChartColors } from '../../hooks/useChartColors'
import { requestJson } from '../../api/client'
import type { HistPoint } from './portfolioTypes'

const HISTORY_CACHE = new Map<string, HistPoint[]>()

interface Props {
  analystTicker: string
  from: string | null
  isin?: string | null
  buyPrices: number[]
}

export function PortfolioSparkline({ analystTicker, from, isin, buyPrices }: Props) {
  const chartColors = useChartColors()
  const [points, setPoints] = useState<HistPoint[] | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    const cacheKey = `${analystTicker}:${from ?? ''}`
    if (HISTORY_CACHE.has(cacheKey)) {
      setPoints(HISTORY_CACHE.get(cacheKey)!)
      return
    }
    const controller = new AbortController()
    setFailed(false)
    const qs = new URLSearchParams({ ticker: analystTicker })
    if (from) qs.set('from', from)
    if (isin) qs.set('isin', isin)
    requestJson<{ points?: HistPoint[] }>(`/api/portfolio/history?${qs.toString()}`, {
      signal: controller.signal,
    })
      .then((d) => {
        const pts = Array.isArray(d.points) ? (d.points as HistPoint[]) : []
        if (pts.length > 0) HISTORY_CACHE.set(cacheKey, pts)
        setPoints(pts)
      })
      .catch((error: unknown) => {
        if (error instanceof Error && error.name === 'AbortError') return
        setFailed(true)
        setPoints([])
      })
    return () => controller.abort()
  }, [analystTicker, from, isin])

  const fullChartLink = (
    <a
      href={`https://finance.yahoo.com/quote/${encodeURIComponent(analystTicker)}/chart`}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex items-center gap-0.5 text-muted hover:text-accent transition-colors"
      title={`Open full ${analystTicker} chart on Yahoo Finance`}
    >
      Full chart
      <ArrowUpRight size={12} className="shrink-0" />
    </a>
  )

  if (points === null) {
    return (
      <div
        className="flex h-[150px] items-center justify-center gap-2 rounded-md border border-border bg-surface text-xs text-muted"
        data-testid="sparkline-loading"
      >
        Loading chart…
      </div>
    )
  }

  if (failed || points.length === 0) {
    return (
      <div
        className="flex items-center justify-between rounded-md border border-border bg-surface px-3 py-2 text-xs text-muted"
        data-testid="sparkline-empty"
      >
        <span>No chart data available.</span>
        {fullChartLink}
      </div>
    )
  }

  const first = points[0].close
  const last = points[points.length - 1].close
  const changePct = first > 0 ? ((last - first) / first) * 100 : 0
  const up = last >= first
  const lineColor = up ? chartColors.positive : chartColors.negative
  const axisTick = { fill: chartColors.axisTick, fontSize: 10 }
  const levels = Array.from(new Set(buyPrices.filter((n) => Number.isFinite(n) && n > 0))).slice(0, 4)
  const fmtDate = (d: string) => d?.slice(2, 7)

  return (
    <div data-testid="sparkline" className="rounded-md border border-border bg-surface px-3 pt-2 pb-1">
      <div className="flex items-center justify-between text-xs mb-1">
        <div className="flex items-center gap-2">
          <span className="text-muted uppercase tracking-wider">6M snapshot</span>
          <span className={`font-medium ${up ? 'text-positive' : 'text-negative'}`}>
            {up ? '+' : ''}{changePct.toFixed(1)}%
          </span>
          <span className="text-fg">{last.toLocaleString(undefined, { maximumFractionDigits: 2 })}</span>
        </div>
        {fullChartLink}
      </div>
      <ResponsiveContainer width="100%" height={170}>
        <LineChart data={points} margin={{ top: 6, right: 10, bottom: 0, left: 0 }}>
          <XAxis dataKey="date" tick={axisTick} tickFormatter={fmtDate} minTickGap={40} axisLine={false} tickLine={false} />
          <YAxis tick={axisTick} domain={['auto', 'auto']} width={44} axisLine={false} tickLine={false}
            tickFormatter={(v: number) => v.toLocaleString(undefined, { maximumFractionDigits: 0 })} />
          <Tooltip
            formatter={(v: number) => v.toLocaleString(undefined, { maximumFractionDigits: 2 })}
            labelFormatter={(l) => String(l)}
            contentStyle={{
              backgroundColor: chartColors.tooltipBackground,
              border: `1px solid ${chartColors.tooltipBorder}`,
              borderRadius: 6,
              color: chartColors.tooltipText,
              fontSize: 12,
            }}
          />
          {levels.map((lvl, i) => (
            <ReferenceLine
              key={i}
              y={lvl}
              stroke={chartColors.referenceLine}
              strokeDasharray="4 3"
              strokeWidth={1}
              label={{ value: `buy ${lvl.toLocaleString(undefined, { maximumFractionDigits: 2 })}`, position: 'insideBottomRight', fill: chartColors.referenceLine, fontSize: 9 }}
            />
          ))}
          <Line type="monotone" dataKey="close" stroke={lineColor} strokeWidth={1.5} dot={false} isAnimationActive={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

export function clearSparklineCache() {
  HISTORY_CACHE.clear()
}
