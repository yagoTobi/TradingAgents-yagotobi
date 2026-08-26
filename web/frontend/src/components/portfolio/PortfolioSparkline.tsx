// PortfolioSparkline — 6-month price history sparkline with buy reference lines.
// Uses useChartColors() for all chart-internal colours (replaces SNAPSHOT_COLORS).

import { useMemo } from 'react'
import { ArrowUpRight } from 'lucide-react'
import { useChartColors } from '../../hooks/useChartColors'
import { usePortfolioHistory } from '../../hooks/usePortfolioHistory'
import { EChart } from '../common/EChart'
import { buildTimeSeriesLineOption } from '../common/echartOptions'

interface Props {
  analystTicker: string
  from: string | null
  isin?: string | null
  buyPrices: number[]
}

export function PortfolioSparkline({ analystTicker, from, isin, buyPrices }: Props) {
  const chartColors = useChartColors()
  const { points, failed } = usePortfolioHistory({
    ticker: analystTicker,
    from,
    isin,
  })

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

  const chartState = useMemo(() => {
    if (!points || points.length === 0) return null
    const first = points[0].close
    const last = points[points.length - 1].close
    const up = last >= first
    const levels = Array.from(new Set(
      buyPrices.filter((value) => Number.isFinite(value) && value > 0),
    )).slice(0, 4)
    return {
      first,
      last,
      up,
      option: buildTimeSeriesLineOption({
        points: points.map(({ date, close }) => ({ date, value: close })),
        chartColors,
        lineColor: up ? chartColors.positive : chartColors.negative,
        seriesName: `${analystTicker} price`,
        valueFormatter: (value) => value.toLocaleString(undefined, {
          maximumFractionDigits: 2,
        }),
        dateFormatter: (date) => date.slice(2, 7),
        referenceLines: levels.map((value) => ({
          value,
          label: `buy ${value.toLocaleString(undefined, { maximumFractionDigits: 2 })}`,
        })),
        showArea: true,
      }),
    }
  }, [analystTicker, buyPrices, chartColors, points])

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

  const first = chartState?.first ?? points[0].close
  const last = chartState?.last ?? points[points.length - 1].close
  const changePct = first > 0 ? ((last - first) / first) * 100 : 0
  const up = chartState?.up ?? last >= first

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
      {chartState && (
        <EChart
          option={chartState.option}
          ariaLabel={`${analystTicker} six month price history`}
          testId="sparkline-echart"
          className="h-44 w-full"
        />
      )}
    </div>
  )
}
