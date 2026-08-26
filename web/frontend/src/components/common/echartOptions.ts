import type { EChartsCoreOption } from 'echarts/core'
import type { ChartColors } from '../../hooks/useChartColors'

export interface TimeSeriesPoint {
  date: string
  value: number
}

export interface TimeSeriesReferenceLine {
  value: number
  label?: string
  color?: string
}

interface TimeSeriesOptionArgs {
  points: TimeSeriesPoint[]
  chartColors: ChartColors
  lineColor: string
  seriesName: string
  valueFormatter: (value: number) => string
  dateFormatter?: (date: string) => string
  referenceLines?: TimeSeriesReferenceLine[]
  showAxes?: boolean
  showArea?: boolean
  compact?: boolean
}

interface TooltipSeriesParam {
  axisValue?: string
  axisValueLabel?: string
  data?: number
  marker?: string
  seriesName?: string
}

function escapeHtml(value: string): string {
  return value.replace(/[&<>"']/g, (character) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&apos;',
  })[character] ?? character)
}

export function buildTimeSeriesLineOption({
  points,
  chartColors,
  lineColor,
  seriesName,
  valueFormatter,
  dateFormatter = (date) => date,
  referenceLines = [],
  showAxes = true,
  showArea = false,
  compact = false,
}: TimeSeriesOptionArgs): EChartsCoreOption {
  const dates = points.map(({ date }) => date)

  return {
    backgroundColor: 'transparent',
    aria: {
      enabled: true,
      decal: { show: false },
    },
    animationDuration: compact ? 260 : 520,
    animationDurationUpdate: compact ? 180 : 360,
    animationEasing: 'cubicOut',
    animationEasingUpdate: 'cubicOut',
    grid: showAxes
      ? {
          left: compact ? 4 : 8,
          right: compact ? 4 : 12,
          top: compact ? 4 : 10,
          bottom: compact ? 2 : 4,
          containLabel: true,
        }
      : {
          left: 1,
          right: 1,
          top: 1,
          bottom: 1,
          containLabel: false,
        },
    tooltip: {
      trigger: 'axis',
      confine: true,
      showDelay: 40,
      transitionDuration: 0.16,
      backgroundColor: chartColors.tooltipBackground,
      borderColor: chartColors.tooltipBorder,
      borderWidth: 1,
      padding: compact ? 7 : 10,
      textStyle: {
        color: chartColors.tooltipText,
        fontSize: compact ? 11 : 12,
        lineHeight: compact ? 15 : 18,
      },
      axisPointer: {
        type: 'line',
        lineStyle: {
          color: chartColors.axisTick,
          opacity: 0.35,
          width: 1,
        },
      },
      formatter: (rawParams: unknown) => {
        const params = Array.isArray(rawParams)
          ? rawParams as TooltipSeriesParam[]
          : [rawParams as TooltipSeriesParam]
        const first = params[0]
        const rawDate = first?.axisValueLabel ?? first?.axisValue ?? ''
        const date = dateFormatter(String(rawDate))
        const rows = params.flatMap((param) => (
          typeof param.data === 'number'
            ? [`${param.marker ?? ''}${escapeHtml(param.seriesName ?? seriesName)}&nbsp;&nbsp;<strong>${escapeHtml(valueFormatter(param.data))}</strong>`]
            : []
        ))
        return [
          date ? `<strong>${escapeHtml(date)}</strong>` : '',
          ...rows,
        ].filter(Boolean).join('<br/>')
      },
    },
    xAxis: {
      type: 'category',
      boundaryGap: false,
      data: dates,
      show: showAxes,
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: {
        color: chartColors.axisTick,
        fontSize: 10,
        hideOverlap: true,
        formatter: (value: string) => dateFormatter(value),
      },
    },
    yAxis: {
      type: 'value',
      scale: true,
      show: showAxes,
      splitNumber: compact ? 2 : 4,
      axisLine: { show: false },
      axisTick: { show: false },
      splitLine: {
        show: showAxes,
        lineStyle: {
          color: chartColors.tooltipBorder,
          opacity: 0.45,
          type: 'dashed',
        },
      },
      axisLabel: {
        color: chartColors.axisTick,
        fontSize: 10,
        formatter: (value: number) => valueFormatter(value),
      },
    },
    series: [{
      id: seriesName,
      name: seriesName,
      type: 'line',
      data: points.map(({ value }) => value),
      smooth: compact ? 0.2 : 0.28,
      smoothMonotone: 'x',
      showSymbol: false,
      symbol: 'circle',
      symbolSize: compact ? 5 : 7,
      sampling: 'lttb',
      connectNulls: false,
      lineStyle: {
        color: lineColor,
        width: compact ? 1.75 : 2.25,
      },
      itemStyle: {
        color: lineColor,
        borderColor: chartColors.allocationStroke,
        borderWidth: 1,
      },
      areaStyle: showArea
        ? {
            color: lineColor,
            opacity: 0.1,
          }
        : undefined,
      emphasis: {
        focus: 'series',
        lineStyle: { width: compact ? 2.25 : 3 },
      },
      markLine: referenceLines.length > 0
        ? {
            silent: true,
            symbol: 'none',
            animation: false,
            lineStyle: {
              color: chartColors.referenceLine,
              type: 'dashed',
              width: 1,
              opacity: 0.85,
            },
            label: {
              show: !compact,
              position: 'insideEndTop',
              color: chartColors.referenceLine,
              fontSize: 9,
              formatter: (params: { name?: string }) => params.name ?? '',
            },
            data: referenceLines.map((line) => ({
              name: line.label ?? '',
              yAxis: line.value,
              lineStyle: line.color ? { color: line.color } : undefined,
            })),
          }
        : undefined,
    }],
  }
}
