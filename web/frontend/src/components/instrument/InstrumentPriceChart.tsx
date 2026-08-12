// InstrumentPriceChart — full price-history chart with buy-price overlays.
// Reuses the recharts pattern from PriceLevelBar / PortfolioSparkline (T22).
// History window: earliest lot date (for buy-date context) or 1 year, whichever is earlier.
// Buy prices shown as horizontal reference lines — same pattern as PortfolioSparkline.

import { useState, useEffect, useMemo } from 'react'
import { LineChart, Line, XAxis, YAxis, Tooltip, ReferenceLine, ResponsiveContainer } from 'recharts'
import { ArrowUpRight } from 'lucide-react'
import { useChartColors } from '../../hooks/useChartColors'
import { requestJson } from '../../api/client'
import type { Position, HistPoint } from '../portfolio/portfolioTypes'

const HISTORY_CACHE = new Map<string, HistPoint[]>()

interface Props {
  readonly position: Position
}

function oneYearAgoIso(): string {
  const d = new Date()
  d.setFullYear(d.getFullYear() - 1)
  return d.toISOString().slice(0, 10)
}

export function InstrumentPriceChart({ position }: Props) {
  const chartColors = useChartColors()
  const [points, setPoints] = useState<HistPoint[] | null>(null)
  const [failed, setFailed] = useState(false)

  const from = useMemo(() => {
    const lots = position.lots ?? []
    if (lots.length === 0) return oneYearAgoIso()
    const earliest = lots
      .map((l) => l.trade_dt)
      .filter(Boolean)
      .sort()[0]
    return earliest && earliest < oneYearAgoIso() ? earliest : oneYearAgoIso()
  }, [position.lots])

  const buyPrices = useMemo(() => {
    const prices = (position.lots ?? []).map((l) => l.price_native).filter((n) => Number.isFinite(n) && n > 0)
    return Array.from(new Set(prices)).slice(0, 4)
  }, [position.lots])

  useEffect(() => {
    const ticker = position.analyst_ticker
    if (!ticker) return
    const cacheKey = `ipc:${ticker}:${from}`
    if (HISTORY_CACHE.has(cacheKey)) {
      setPoints(HISTORY_CACHE.get(cacheKey)!)
      return
    }
    const controller = new AbortController()
    setFailed(false)
    const qs = new URLSearchParams({ ticker, from })
    if (position.isin) qs.set('isin', position.isin)
    requestJson<{ points?: HistPoint[] }>(`/api/portfolio/history?${qs}`, {
      signal: controller.signal,
    })
      .then((data) => {
        const pts = Array.isArray(data.points) ? data.points : []
        if (pts.length > 0) HISTORY_CACHE.set(cacheKey, pts)
        setPoints(pts)
      })
      .catch((error: unknown) => {
        if (error instanceof Error && error.name === 'AbortError') return
        setFailed(true)
        setPoints([])
      })
    return () => controller.abort()
  }, [position.analyst_ticker, position.isin, from])

  const fullChartLink = (
    <a
      href={`https://finance.yahoo.com/quote/${encodeURIComponent(position.analyst_ticker)}/chart`}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex items-center gap-0.5 text-muted hover:text-accent transition-colors text-xs"
      title={`Open ${position.analyst_ticker} chart on Yahoo Finance`}
    >
      Full chart
      <ArrowUpRight size={12} className="shrink-0" />
    </a>
  )

  const axisTick = { fill: chartColors.axisTick, fontSize: 10 }

  return (
    <section
      data-testid="instrument-price-chart"
      aria-label="Price chart"
      className="flex flex-col gap-2"
    >
      <h2 className="text-xs font-semibold uppercase tracking-wider text-muted">
        Price history
      </h2>

      {points === null && !failed && (
        <div
          className="flex h-[150px] items-center justify-center rounded-md border border-border bg-surface text-xs text-muted"
          data-testid="price-chart-loading"
        >
          Loading chart…
        </div>
      )}

      {(failed || (points !== null && points.length === 0)) && (
        <div
          className="flex items-center justify-between rounded-md border border-border bg-surface px-3 py-2 text-xs text-muted"
          data-testid="price-chart-empty"
        >
          <span>No chart data available.</span>
          {fullChartLink}
        </div>
      )}

      {points !== null && points.length > 0 && (
        <div data-testid="price-chart" className="rounded-md border border-border bg-surface px-3 pt-2 pb-1">
          <div className="flex items-center justify-between text-xs mb-1">
            <span className="text-muted uppercase tracking-wider">Price history</span>
            {fullChartLink}
          </div>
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
              {buyPrices.map((lvl, i) => (
                <ReferenceLine
                  key={i}
                  y={lvl}
                  stroke={chartColors.referenceLine}
                  strokeDasharray="4 3"
                  strokeWidth={1}
                  label={{
                    value: `buy ${lvl.toLocaleString(undefined, { maximumFractionDigits: 2 })}`,
                    position: 'insideTopRight',
                    fill: chartColors.referenceLine,
                    fontSize: 9,
                  }}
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
    </section>
  )
}

export function clearInstrumentChartCache() {
  HISTORY_CACHE.clear()
}
