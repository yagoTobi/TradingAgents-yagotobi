// PriceLevelBar — recharts price-history chart with horizontal reference lines per level.
// Replaces the bespoke SVG ladder. Follows PortfolioSparkline's fetch/cache/render pattern.
// All colours resolved via useChartColors(); no hardcoded hex.

import { useState, useEffect, useMemo } from 'react'
import { LineChart, Line, XAxis, YAxis, Tooltip, ReferenceLine, ResponsiveContainer } from 'recharts'
import { useChartColors } from '../../hooks/useChartColors'
import { requestJson } from '../../api/client'
import type { HistPoint } from '../portfolio/portfolioTypes'

export interface PriceLevels {
  current?: number | null
  entry?: number | null
  target?: number | null
  hard_stop?: number | null
  thesis_break?: number | null
  ma_200?: number | null
  prior_peak?: number | null
}

interface PriceMark {
  value: number
  label: string
  color: string
  strokeDasharray?: string
}

export function fmtPrice(v?: number | null): string {
  if (v == null) return '—'
  return `$${v.toLocaleString(undefined, { maximumFractionDigits: 2 })}`
}

function sixMonthsBefore(dateStr: string | null | undefined): string | null {
  if (!dateStr) return null
  const d = new Date(dateStr)
  if (isNaN(d.getTime())) return null
  d.setMonth(d.getMonth() - 6)
  return d.toISOString().slice(0, 10)
}

interface Props {
  levels?: PriceLevels | null
  target?: number | null
  ticker?: string | null
  tradeDate?: string | null
  isin?: string | null
}

const HISTORY_CACHE = new Map<string, HistPoint[]>()

export function PriceLevelBar({ levels, target, ticker, tradeDate, isin }: Props) {
  const chartColors = useChartColors()
  const [points, setPoints] = useState<HistPoint[] | null>(null)
  const [failed, setFailed] = useState(false)

  const marks = useMemo((): PriceMark[] => {
    if (!levels) return []
    const m: PriceMark[] = []
    if (levels.thesis_break != null) m.push({ value: levels.thesis_break, label: 'Thesis break', color: chartColors.negative, strokeDasharray: '6 3' })
    if (levels.hard_stop != null)    m.push({ value: levels.hard_stop,    label: 'Hard stop',    color: chartColors.negative })
    if (levels.entry != null)        m.push({ value: levels.entry,        label: 'Entry',        color: chartColors.positive })
    if (levels.current != null)      m.push({ value: levels.current,      label: 'Current',      color: chartColors.info })
    if (levels.ma_200 != null)       m.push({ value: levels.ma_200,       label: '200-day MA',   color: chartColors.warning, strokeDasharray: '4 3' })
    const tgt = levels.target ?? target ?? null
    if (tgt != null)                 m.push({ value: tgt,                  label: 'Target',       color: chartColors.positive, strokeDasharray: '4 3' })
    if (levels.prior_peak != null)   m.push({ value: levels.prior_peak,   label: 'Prior peak',   color: chartColors.axisTick })
    return m
  }, [levels, target, chartColors])

  const from = useMemo(() => sixMonthsBefore(tradeDate), [tradeDate])

  useEffect(() => {
    if (!ticker) return
    const cacheKey = `plb:${ticker}:${from ?? ''}`
    if (HISTORY_CACHE.has(cacheKey)) {
      setPoints(HISTORY_CACHE.get(cacheKey)!)
      return
    }
    const controller = new AbortController()
    setFailed(false)
    const qs = new URLSearchParams({ ticker })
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
  }, [ticker, from, isin])

  if (marks.length === 0) return null

  const sorted = [...marks].sort((a, b) => a.value - b.value)
  const axisTick = { fill: chartColors.axisTick, fontSize: 10 }
  const showChart = ticker != null && !failed && points !== null && points.length > 0
  const isLoading = ticker != null && points === null && !failed

  return (
    <div className="px-2">
      {isLoading && (
        <div
          className="flex h-[150px] items-center justify-center rounded-md border border-border bg-surface text-xs text-muted"
          data-testid="price-level-chart-loading"
        >
          Loading chart…
        </div>
      )}
      {showChart && (
        <div data-testid="price-level-chart" className="rounded-md border border-border bg-surface px-3 pt-2 pb-1">
          <ResponsiveContainer width="100%" height={170}>
            <LineChart data={points} margin={{ top: 6, right: 10, bottom: 0, left: 0 }}>
              <XAxis
                dataKey="date"
                tick={axisTick}
                tickFormatter={(d: string) => d?.slice(2, 7)}
                minTickGap={40}
                axisLine={false}
                tickLine={false}
              />
              <YAxis
                tick={axisTick}
                domain={['auto', 'auto']}
                width={44}
                axisLine={false}
                tickLine={false}
                tickFormatter={(v: number) => v.toLocaleString(undefined, { maximumFractionDigits: 0 })}
              />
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
              {sorted.map((m, i) => (
                <ReferenceLine
                  key={i}
                  y={m.value}
                  stroke={m.color}
                  strokeDasharray={m.strokeDasharray}
                  strokeWidth={1}
                  label={{ value: m.label, position: 'insideTopRight', fill: m.color, fontSize: 9 }}
                />
              ))}
              <Line
                type="monotone"
                dataKey="close"
                stroke={chartColors.info}
                strokeWidth={1.5}
                dot={false}
                isAnimationActive={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-x-3 gap-y-1 mt-2 text-xs">
        {sorted.map((m, i) => (
          <div key={i} className="flex items-center gap-1.5 text-muted">
            <span className="inline-block w-2 h-2 rounded-full shrink-0" style={{ background: m.color }} />
            <span className="text-fg/80">{m.label}</span>
            <span className="text-muted ml-auto">{fmtPrice(m.value)}</span>
          </div>
        ))}
      </div>
    </div>
  )
}

export function clearPriceLevelBarCache() {
  HISTORY_CACHE.clear()
}
