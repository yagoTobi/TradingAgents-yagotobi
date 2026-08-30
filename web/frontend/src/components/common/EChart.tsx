import { useEffect, useRef } from 'react'
import {
  init,
  use as registerECharts,
  type EChartsCoreOption,
  type EChartsType,
  type ECElementEvent,
} from 'echarts/core'
import {
  BarChart,
  LineChart,
  PieChart,
  ScatterChart,
  TreemapChart,
} from 'echarts/charts'
import {
  AriaComponent,
  GridComponent,
  MarkAreaComponent,
  MarkLineComponent,
  TooltipComponent,
} from 'echarts/components'
import { SVGRenderer } from 'echarts/renderers'

registerECharts([
  AriaComponent,
  BarChart,
  GridComponent,
  LineChart,
  MarkAreaComponent,
  MarkLineComponent,
  PieChart,
  ScatterChart,
  TreemapChart,
  TooltipComponent,
  SVGRenderer,
])

interface Props {
  option: EChartsCoreOption
  ariaLabel: string
  ariaDescribedBy?: string
  testId: string
  className?: string
  onChartClick?: (event: ECElementEvent) => void
}

export function EChart({
  option,
  ariaLabel,
  ariaDescribedBy,
  testId,
  className = 'h-80 w-full',
  onChartClick,
}: Props) {
  const containerRef = useRef<HTMLDivElement>(null)
  const chartRef = useRef<EChartsType | null>(null)

  useEffect(() => {
    const container = containerRef.current
    if (!container) return

    const chart = init(container, undefined, {
      renderer: 'svg',
      useCoarsePointer: true,
    })
    chartRef.current = chart

    const resize = () => chart.resize()
    const resizeObserver = typeof ResizeObserver === 'undefined'
      ? null
      : new ResizeObserver(resize)

    resizeObserver?.observe(container)
    window.addEventListener('resize', resize)

    return () => {
      resizeObserver?.disconnect()
      window.removeEventListener('resize', resize)
      chart.dispose()
      chartRef.current = null
    }
  }, [])

  useEffect(() => {
    chartRef.current?.setOption(option, {
      notMerge: true,
      lazyUpdate: false,
    })
  }, [option])

  useEffect(() => {
    const chart = chartRef.current
    if (!chart || !onChartClick) return

    chart.on('click', onChartClick)
    return () => {
      chart.off('click', onChartClick)
    }
  }, [onChartClick])

  return (
    <div
      ref={containerRef}
      role="img"
      aria-label={ariaLabel}
      aria-describedby={ariaDescribedBy}
      data-testid={testId}
      data-chart-engine="echarts"
      className={className}
    />
  )
}
