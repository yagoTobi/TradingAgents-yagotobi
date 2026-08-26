import type { EChartsCoreOption } from 'echarts/core'

interface MockChartProps {
  option: EChartsCoreOption
  ariaLabel: string
  testId: string
  className?: string
}

interface MarkLineDatum {
  name?: string
  yAxis?: number
  xAxis?: number
}

interface SeriesWithMarkLine {
  id?: string
  name?: string
  data?: unknown[]
  markLine?: {
    data?: MarkLineDatum[]
  }
}

export function EChart({
  option,
  ariaLabel,
  testId,
  className,
}: MockChartProps) {
  const rawSeries = (option as { series?: SeriesWithMarkLine | SeriesWithMarkLine[] }).series
  const series = Array.isArray(rawSeries) ? rawSeries : rawSeries ? [rawSeries] : []
  const referenceLines = series.flatMap((item) => item.markLine?.data ?? [])

  return (
    <div
      role="img"
      aria-label={ariaLabel}
      data-testid={testId}
      data-chart-engine="echarts"
      data-series-count={series.length}
      className={className}
    >
      {series.map((item, index) => (
        <span
          key={item.id ?? item.name ?? index}
          data-testid="echart-series"
          data-series-name={item.name ?? item.id ?? ''}
          data-point-count={item.data?.length ?? 0}
        />
      ))}
      {referenceLines.map((line, index) => (
        <span
          key={`${line.name ?? 'reference'}-${index}`}
          data-testid="echart-reference-line"
          data-label={line.name ?? ''}
          data-value={line.yAxis ?? line.xAxis ?? ''}
        />
      ))}
    </div>
  )
}
