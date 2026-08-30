import type { EChartsCoreOption } from 'echarts/core'

interface MockChartProps {
  option: EChartsCoreOption
  ariaLabel: string
  ariaDescribedBy?: string
  testId: string
  className?: string
  onChartClick?: (event: { data: unknown }) => void
}

interface MarkLineDatum {
  name?: string
  yAxis?: number
  xAxis?: number
}

interface SeriesWithMarkLine {
  id?: string
  name?: string
  data?: Array<{
    name?: string
    symbol?: string
    currency?: string
    instrumentKey?: string
    value?: unknown
  }>
  markLine?: {
    data?: MarkLineDatum[]
  }
}

export function EChart({
  option,
  ariaLabel,
  ariaDescribedBy,
  testId,
  className,
  onChartClick,
}: MockChartProps) {
  const rawSeries = (option as { series?: SeriesWithMarkLine | SeriesWithMarkLine[] }).series
  const series = Array.isArray(rawSeries) ? rawSeries : rawSeries ? [rawSeries] : []
  const referenceLines = series.flatMap((item) => item.markLine?.data ?? [])

  return (
    <div
      role="img"
      aria-label={ariaLabel}
      aria-describedby={ariaDescribedBy}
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
      {onChartClick && series.flatMap((item) => item.data ?? []).map((datum, index) => (
        <button
          key={datum.instrumentKey ?? datum.symbol ?? datum.name ?? index}
          type="button"
          aria-label={`Open chart item ${datum.symbol ?? datum.name ?? index + 1}`}
          onClick={() => onChartClick({ data: datum })}
        >
          {datum.symbol ?? datum.name ?? datum.currency ?? String(datum.value ?? '')}
        </button>
      ))}
    </div>
  )
}
