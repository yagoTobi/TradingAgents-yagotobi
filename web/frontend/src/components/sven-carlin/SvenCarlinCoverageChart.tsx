import { useMemo } from 'react'
import { Heading } from '@astryxdesign/core/Heading'
import { Text } from '@astryxdesign/core/Text'
import { EChart } from '../common/EChart'
import { useChartColors } from '../../hooks/useChartColors'
import type { CoverageRow } from './svenCarlinTypes'
import type { ResearchRow } from './svenCarlinResearchModel'

interface ChartRow {
  ticker: string
  ratio: number
}

export function CoverageRatioChart({ rows }: { rows: ResearchRow[] }) {
  const chartColors = useChartColors()
  const chartData = useMemo(
    (): ChartRow[] => rows
      .filter(
        (row): row is ResearchRow & { coverage: CoverageRow & { ratio: number } } =>
          row.coverage?.ratio != null,
      )
      .map((row) => ({ ticker: row.ticker, ratio: row.coverage.ratio }))
      .sort((a, b) => a.ratio - b.ratio),
    [rows],
  )
  const option = useMemo(
    () => ({
      backgroundColor: 'transparent',
      aria: {
        enabled: true,
        decal: { show: false },
      },
      animationDuration: 420,
      grid: {
        top: 4,
        right: 68,
        bottom: 28,
        left: 76,
      },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        confine: true,
        backgroundColor: chartColors.tooltipBackground,
        borderColor: chartColors.tooltipBorder,
        textStyle: { color: chartColors.tooltipText, fontSize: 12 },
        formatter: (params: unknown) => {
          const first = Array.isArray(params) ? params[0] : params
          const value = (first as { value?: number } | undefined)?.value
          return typeof value === 'number' ? `${value.toFixed(2)}× intrinsic / price` : ''
        },
      },
      xAxis: {
        type: 'value',
        min: 0,
        axisLine: { show: false },
        axisTick: { show: false },
        axisLabel: {
          color: chartColors.axisTick,
          fontSize: 9,
          formatter: (value: number) => `${value.toFixed(1)}×`,
        },
        splitLine: {
          lineStyle: {
            color: chartColors.tooltipBorder,
            opacity: 0.45,
            type: 'dashed',
          },
        },
      },
      yAxis: {
        type: 'category',
        data: chartData.map((row) => row.ticker),
        axisLine: { show: false },
        axisTick: { show: false },
        axisLabel: {
          color: chartColors.axisTick,
          fontSize: 10,
        },
      },
      series: [{
        id: 'Intrinsic / price',
        name: 'Intrinsic / price',
        type: 'bar',
        maxBarWidth: 28,
        data: chartData.map((row) => ({
          value: row.ratio,
          itemStyle: {
            color: row.ratio > 1 ? chartColors.positive : chartColors.warning,
            borderRadius: [0, 2, 2, 0],
          },
        })),
        label: {
          show: true,
          position: 'right',
          color: chartColors.axisTick,
          fontSize: 10,
          formatter: (params: { value?: number }) => (
            typeof params.value === 'number' ? `${params.value.toFixed(2)}×` : ''
          ),
        },
        markLine: {
          silent: true,
          symbol: 'none',
          animation: false,
          lineStyle: {
            color: chartColors.referenceLine,
            type: 'dashed',
          },
          label: { show: false },
          data: [{ name: '1× reference', xAxis: 1 }],
        },
      }],
    }),
    [chartColors, chartData],
  )

  if (chartData.length === 0) return null

  return (
    <div
      className="flex min-h-[22rem] flex-1 flex-col"
      data-testid="coverage-ratio-chart"
      data-chart-row-count={chartData.length}
      aria-labelledby="valuation-map-title"
    >
      <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
        <Heading level={5} id="valuation-map-title">Valuation map</Heading>
        <Text type="supporting" color="secondary">
          Intrinsic / source price · 1× reference
        </Text>
      </div>
      <div className="min-h-[18rem] flex-1" data-testid="coverage-ratio-plot">
        <EChart
          option={option}
          ariaLabel="Sven Carlin valuation map showing intrinsic value to source price ratios"
          testId="coverage-ratio-echart"
          className="h-full min-h-72 w-full"
        />
      </div>
    </div>
  )
}
