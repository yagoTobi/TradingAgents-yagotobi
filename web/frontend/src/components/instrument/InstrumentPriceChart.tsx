// InstrumentPriceChart — full price-history chart with buy-price overlays.
// Reuses the shared portfolio-history hook and native ECharts option builder.
// History window: earliest lot date (for buy-date context) or 1 year, whichever is earlier.
// Buy prices shown as horizontal reference lines — same pattern as PortfolioSparkline.

import { useMemo } from 'react'
import { ArrowUpRight } from 'lucide-react'
import { useChartColors } from '../../hooks/useChartColors'
import { usePortfolioHistory } from '../../hooks/usePortfolioHistory'
import { EChart } from '../common/EChart'
import { buildTimeSeriesLineOption } from '../common/echartOptions'
import type { Position } from '../portfolio/portfolioTypes'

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

  const { points, failed } = usePortfolioHistory({
    ticker: position.analyst_ticker,
    from,
    isin: position.isin,
  })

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

  const option = useMemo(() => {
    if (!points || points.length === 0) return null
    return buildTimeSeriesLineOption({
      points: points.map(({ date, close }) => ({ date, value: close })),
      chartColors,
      lineColor: chartColors.info,
      seriesName: `${position.analyst_ticker} price`,
      valueFormatter: (value) => value.toLocaleString(undefined, {
        maximumFractionDigits: 2,
      }),
      dateFormatter: (date) => date.slice(2, 7),
      referenceLines: buyPrices.map((value) => ({
        value,
        label: `buy ${value.toLocaleString(undefined, { maximumFractionDigits: 2 })}`,
      })),
      showArea: true,
    })
  }, [buyPrices, chartColors, points, position.analyst_ticker])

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
          {option && (
            <EChart
              option={option}
              ariaLabel={`${position.analyst_ticker} price history`}
              testId="instrument-price-echart"
              className="h-44 w-full"
            />
          )}
        </div>
      )}
    </section>
  )
}
