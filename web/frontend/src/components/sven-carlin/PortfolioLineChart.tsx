import { useMemo } from 'react'
import { Text } from '@astryxdesign/core/Text'
import { useChartColors } from '../../hooks/useChartColors'
import { EChart } from '../common/EChart'
import { buildTimeSeriesLineOption } from '../common/echartOptions'
import type { PortfolioSnapshot } from './svenCarlinTypes'

interface PortfolioLineChartProps {
  snapshots: PortfolioSnapshot[] | undefined
}

export function PortfolioLineChart({ snapshots }: PortfolioLineChartProps) {
  const chartColors = useChartColors()

  const points = (snapshots ?? [])
    .filter((s) => s.totalValueEUR != null)
    .map((s) => ({ date: s.date, value: s.totalValueEUR as number }))

  const fmt = (v: number) =>
    v >= 1e6
      ? `€${(v / 1e6).toFixed(2)}M`
      : v >= 1e3
      ? `€${(v / 1e3).toFixed(1)}k`
      : `€${v.toFixed(0)}`

  const shortDate = (date: string) => {
    const dt = new Date(`${date}T00:00:00`)
    return dt.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
  }

  const option = useMemo(
    () => buildTimeSeriesLineOption({
      points,
      chartColors,
      lineColor: chartColors.info,
      seriesName: 'Portfolio value',
      valueFormatter: fmt,
      dateFormatter: shortDate,
      showArea: true,
    }),
    [chartColors, points],
  )

  if (points.length < 2) return null

  return (
    <div data-testid="value-history-chart">
      <Text type="label" weight="semibold" display="block" className="mb-2">
        Portfolio Value Over Time
      </Text>
      <EChart
        option={option}
        ariaLabel="Sven Carlin portfolio value over time"
        testId="value-history-echart"
        className="h-52 w-full"
      />
    </div>
  )
}
