import { useMemo } from 'react'
import type { EChartsCoreOption } from 'echarts/core'
import { useChartColors } from '../../hooks/useChartColors'
import type { ChartColors } from '../../hooks/useChartColors'
import { DenseTable } from '../common/DenseTable'
import type { ColSpec } from '../common/DenseTable'
import { EChart } from '../common/EChart'
import type { PieSlice } from './portfolioTypes'

const ALLOCATION_COLS: readonly ColSpec[] = [
  { width: '70%', align: 'left' },
  { width: '30%', align: 'right' },
]

interface Props {
  data: PieSlice[]
  heading: string
  description?: string
}

export interface AllocationDatum extends PieSlice {
  itemStyle: {
    color: string
  }
}

interface EChartsFormatterParams {
  data?: AllocationDatum
}

const EUR_WHOLE = new Intl.NumberFormat(undefined, {
  style: 'currency',
  currency: 'EUR',
  maximumFractionDigits: 0,
})

function escapeHtml(value: string): string {
  return value.replace(/[&<>"']/g, (character) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&apos;',
  })[character] ?? character)
}

export function formatAllocationTooltip(
  datum: AllocationDatum,
  total: number,
): string {
  const portfolioWeight = total > 0 ? datum.value / total * 100 : 0
  return [
    `<strong>${escapeHtml(datum.name)}</strong>`,
    `<br/>Current value&nbsp;&nbsp;<strong>${EUR_WHOLE.format(datum.value)}</strong>`,
    `<br/>Portfolio weight&nbsp;&nbsp;<strong>${portfolioWeight.toFixed(1)}%</strong>`,
  ].join('')
}

export function buildAllocationOption({
  slices,
  chartColors,
  total,
}: {
  slices: AllocationDatum[]
  chartColors: ChartColors
  total: number
}): EChartsCoreOption {
  return {
    backgroundColor: 'transparent',
    color: [...chartColors.categoricalPalette],
    tooltip: {
      trigger: 'item',
      confine: true,
      showDelay: 60,
      hideDelay: 100,
      transitionDuration: 0.18,
      backgroundColor: chartColors.tooltipBackground,
      borderColor: chartColors.tooltipBorder,
      borderWidth: 1,
      padding: 12,
      textStyle: {
        color: chartColors.tooltipText,
        fontSize: 12,
        lineHeight: 18,
      },
      formatter: (params: EChartsFormatterParams) =>
        params.data ? formatAllocationTooltip(params.data, total) : '',
    },
    series: [{
      id: 'portfolio-allocation',
      name: 'Portfolio allocation',
      type: 'pie',
      center: ['50%', '50%'],
      radius: ['58%', '84%'],
      startAngle: 90,
      clockwise: true,
      avoidLabelOverlap: true,
      minAngle: 1,
      label: { show: false },
      labelLine: { show: false },
      itemStyle: {
        borderColor: chartColors.allocationStroke,
        borderWidth: 2,
        borderRadius: 3,
      },
      emphasis: {
        scale: true,
        scaleSize: 8,
        focus: 'self',
        itemStyle: {
          shadowBlur: 16,
          shadowColor: 'rgba(0, 0, 0, 0.24)',
        },
      },
      data: slices,
      animationDuration: 650,
      animationDurationUpdate: 450,
      animationEasing: 'cubicOut',
      animationEasingUpdate: 'cubicOut',
    }],
  }
}

export function PortfolioAllocation({
  data,
  heading,
  description = 'Current value including cash',
}: Props) {
  const chartColors = useChartColors()
  const total = data.reduce((sum, datum) => sum + datum.value, 0)
  const pct = (value: number) => (total > 0 ? value / total * 100 : 0)
  const sorted = useMemo<AllocationDatum[]>(
    () => [...data]
      .sort((a, b) => b.value - a.value)
      .map((slice, index) => ({
        ...slice,
        itemStyle: {
          color: slice.color_hex
            ?? chartColors.categoricalPalette[index % chartColors.categoricalPalette.length],
        },
      })),
    [chartColors.categoricalPalette, data],
  )
  const option = useMemo(
    () => buildAllocationOption({ slices: sorted, chartColors, total }),
    [chartColors, sorted, total],
  )

  if (data.length === 0) return null

  const totalLabel =
    total >= 1e6 ? `€${(total / 1e6).toFixed(1)}M`
    : total >= 1e3 ? `€${(total / 1e3).toFixed(0)}k`
    : `€${total.toFixed(0)}`

  return (
    <div>
      <header className="mb-3 flex min-h-12 items-end">
        <span>
          <p className="text-xs text-muted uppercase tracking-wider">{heading}</p>
          <p className="mt-1 text-xs text-muted">{description}</p>
        </span>
      </header>
      <div className="flex flex-col gap-4 md:flex-row md:items-center">
        <div className="min-w-0 md:w-2/5">
          <DenseTable cols={ALLOCATION_COLS} aria-label={heading}>
            <thead className="sr-only">
              <tr>
                <th scope="col">Category</th>
                <th scope="col">Weight</th>
              </tr>
            </thead>
            <tbody>
              {sorted.map((datum) => (
                <tr key={datum.name} className="[&>td]:border-b [&>td]:border-border/40">
                  <td className="py-1 pr-2">
                    <span className="inline-flex min-w-0 items-center gap-2 text-left">
                      <span
                        aria-hidden="true"
                        className="h-2.5 w-2.5 shrink-0 rounded-full"
                        style={{ background: datum.itemStyle.color }}
                      />
                      <span className="truncate text-xs text-fg">{datum.name}</span>
                    </span>
                  </td>
                  <td className="py-1 text-right text-xs tabular-nums text-muted">
                    {pct(datum.value).toFixed(1)}%
                  </td>
                </tr>
              ))}
            </tbody>
          </DenseTable>
        </div>

        <div
          data-testid="portfolio-allocation-chart"
          className="relative min-w-0 md:w-3/5"
        >
          <EChart
            option={option}
            ariaLabel="Portfolio allocation donut"
            testId="portfolio-allocation-echart"
          />
          <div className="pointer-events-none absolute inset-0 flex items-center justify-center text-center">
            <span>
              <span className="block text-base text-fg">{totalLabel}</span>
              <span className="block text-xs uppercase tracking-wider text-muted">Total</span>
            </span>
          </div>
        </div>
      </div>
    </div>
  )
}
