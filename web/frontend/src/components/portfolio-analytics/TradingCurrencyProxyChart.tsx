import { useMemo } from 'react'
import type { EChartsCoreOption } from 'echarts/core'
import { useChartColors } from '../../hooks/useChartColors'
import type { ChartColors } from '../../hooks/useChartColors'
import { EChart } from '../common/EChart'
import { readableLabelContrast } from '../portfolio/PortfolioConcentrationTreemap'
import type { Position } from '../portfolio/portfolioTypes'

const EUR = new Intl.NumberFormat('en-GB', {
  style: 'currency',
  currency: 'EUR',
  maximumFractionDigits: 0,
})

export interface TradingCurrencyRow {
  currency: string
  value: number
  weight: number
}

interface CurrencyDatum extends TradingCurrencyRow {
  itemStyle: { color: string }
}

interface FormatterParams {
  data?: CurrencyDatum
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

export function buildTradingCurrencyRows(
  positions: Position[],
): TradingCurrencyRow[] {
  const values = new Map<string, number>()
  for (const position of positions) {
    if (position.value <= 0) continue
    const currency = position.currency || 'Unknown'
    values.set(currency, (values.get(currency) ?? 0) + position.value)
  }
  const total = [...values.values()].reduce((sum, value) => sum + value, 0)
  return [...values.entries()]
    .map(([currency, value]) => ({
      currency,
      value,
      weight: total > 0 ? value / total : 0,
    }))
    .sort((left, right) => right.value - left.value)
}

export function formatTradingCurrencyTooltip(row: TradingCurrencyRow): string {
  return [
    `<strong>${escapeHtml(row.currency)}</strong>`,
    `<br/>Current value&nbsp;&nbsp;<strong>${EUR.format(row.value)}</strong>`,
    `<br/>Portfolio weight&nbsp;&nbsp;<strong>${(row.weight * 100).toFixed(2)}%</strong>`,
  ].join('')
}

export function buildTradingCurrencyOption({
  rows,
  chartColors,
}: {
  rows: TradingCurrencyRow[]
  chartColors: ChartColors
}): EChartsCoreOption {
  const data = rows.map((row, index): CurrencyDatum => ({
    ...row,
    itemStyle: {
      color: chartColors.categoricalPalette[
        index % chartColors.categoricalPalette.length
      ],
    },
  }))
  return {
    backgroundColor: 'transparent',
    animation: false,
    aria: {
      enabled: true,
      decal: { show: false },
      description: 'One hundred percent stacked bar of current positions grouped by trading currency.',
    },
    grid: {
      left: 0,
      right: 0,
      top: 12,
      bottom: 12,
      containLabel: false,
    },
    xAxis: {
      type: 'value',
      min: 0,
      max: 100,
      show: false,
    },
    yAxis: {
      type: 'category',
      data: ['Portfolio'],
      show: false,
    },
    tooltip: {
      trigger: 'item',
      confine: true,
      backgroundColor: chartColors.tooltipBackground,
      borderColor: chartColors.tooltipBorder,
      borderWidth: 1,
      padding: 12,
      textStyle: {
        color: chartColors.tooltipText,
        fontSize: 12,
        lineHeight: 18,
      },
      formatter: (params: FormatterParams) =>
        params.data ? formatTradingCurrencyTooltip(params.data) : '',
    },
    series: data.map((row, index) => {
      const contrast = readableLabelContrast(
        row.itemStyle.color,
        chartColors.labelDark,
        chartColors.labelLight,
      )
      return {
        id: `trading-currency-${row.currency}`,
        name: row.currency,
        type: 'bar',
        stack: 'trading-currency',
        barWidth: 46,
        data: [{
          ...row,
          value: row.weight * 100,
        }],
        label: {
          show: row.weight >= 0.07,
          position: 'inside',
          color: contrast.color,
          textBorderColor: contrast.textBorderColor,
          textBorderWidth: 2,
          fontWeight: 700,
          formatter: `${row.currency} ${(row.weight * 100).toFixed(1)}%`,
        },
        itemStyle: {
          color: row.itemStyle.color,
          borderColor: chartColors.allocationStroke,
          borderWidth: 1,
          borderRadius: index === 0
            ? [6, 0, 0, 6]
            : index === data.length - 1
              ? [0, 6, 6, 0]
              : 0,
        },
        emphasis: { focus: 'series' },
      }
    }),
  }
}

export function TradingCurrencyProxyChart({
  rows,
}: {
  rows: TradingCurrencyRow[]
}) {
  const chartColors = useChartColors()
  const option = useMemo(
    () => buildTradingCurrencyOption({ rows, chartColors }),
    [chartColors, rows],
  )

  if (rows.length === 0) return null

  return (
    <section aria-label="Trading currency allocation">
      <EChart
        option={option}
        ariaLabel="Trading-currency proxy 100% stacked bar"
        testId="trading-currency-proxy-echart"
        className="h-24 w-full"
      />
      <ul className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2 xl:grid-cols-4">
        {rows.map((row, index) => (
          <li
            key={row.currency}
            className="flex items-center justify-between gap-3 border-b border-border/60 py-2 text-sm"
          >
            <span className="inline-flex min-w-0 items-center gap-2">
              <span
                aria-hidden="true"
                className="h-2.5 w-2.5 shrink-0 rounded-full"
                style={{
                  backgroundColor: chartColors.categoricalPalette[
                    index % chartColors.categoricalPalette.length
                  ],
                }}
              />
              <span className="font-medium text-fg">{row.currency}</span>
            </span>
            <span className="tabular-nums text-muted">
              {(row.weight * 100).toFixed(1)}% · {EUR.format(row.value)}
            </span>
          </li>
        ))}
      </ul>
    </section>
  )
}
