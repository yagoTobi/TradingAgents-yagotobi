// ClosedPositionSinceExitChart — since-exit sparkline + numeric counterfactual.
// Shares PortfolioSparkline's history cache and fetch lifecycle.
// Shows price history from exit_date to today with a reference line at exit_avg_price_native.
// Gracefully degrades to numeric-only when history fetch fails or returns empty.

import { useMemo } from 'react'
import { useChartColors } from '../../hooks/useChartColors'
import { usePortfolioHistory } from '../../hooks/usePortfolioHistory'
import { EChart } from '../common/EChart'
import { buildTimeSeriesLineOption } from '../common/echartOptions'
import type { SinceExit } from './portfolioTypes'

export type { SinceExit } from './portfolioTypes'

interface Props {
  symbol: string
  exitDate: string
  exitPrice: number
  isin?: string | null
  se?: SinceExit | null
}

function SinceExitNumeric({ se }: { se?: SinceExit | null }) {
  if (!se || se.pct_change == null) {
    return <span className="text-muted">—</span>
  }
  const pct = se.pct_change
  const sign = pct >= 0 ? '+' : ''
  const note = pct >= 0 ? 'missed gain' : 'avoided loss'
  return (
    <span
      className="text-xs text-muted tabular-nums"
      title={`As of ${se.as_of ?? '?'} — counterfactual price move since exit, not realised`}
    >
      {sign}{pct.toFixed(1)}%
      <span className="sr-only"> ({note})</span>
    </span>
  )
}

export function ClosedPositionSinceExitChart({ symbol, exitDate, exitPrice, isin, se }: Props) {
  const chartColors = useChartColors()
  const { points, failed } = usePortfolioHistory({
    ticker: symbol,
    from: exitDate,
    isin,
  })

  const numeric = <SinceExitNumeric se={se} />
  const option = useMemo(() => {
    if (!points || points.length === 0) return null
    const last = points[points.length - 1]?.close ?? exitPrice
    const lineColor = last >= exitPrice
      ? chartColors.positive
      : chartColors.negative
    return buildTimeSeriesLineOption({
      points: points.map(({ date, close }) => ({ date, value: close })),
      chartColors,
      lineColor,
      seriesName: `${symbol} since exit`,
      valueFormatter: (value) => value.toLocaleString(undefined, {
        maximumFractionDigits: 2,
      }),
      referenceLines: [{ value: exitPrice }],
      showAxes: false,
      compact: true,
    })
  }, [chartColors, exitPrice, points, symbol])

  if (failed || (points !== null && points.length === 0)) {
    return numeric
  }

  if (points === null) {
    return (
      <div className="flex flex-col items-end gap-1">
        {numeric}
        <div
          className="w-20 h-6 text-xs text-muted flex items-center justify-center"
          data-testid="since-exit-chart-loading"
        >
          …
        </div>
      </div>
    )
  }

  return (
    <div className="flex flex-col items-end" data-testid="since-exit-chart">
      {se?.pct_change != null ? numeric : null}
      {option && (
        <EChart
          option={option}
          ariaLabel={`${symbol} price since exit`}
          testId="since-exit-echart"
          className="h-7 w-20"
        />
      )}
    </div>
  )
}
