import type { EChartsCoreOption } from 'echarts/core'
import type { ChartColors } from '../../hooks/useChartColors'
import { EUR_WHOLE, formatSignedCurrency } from './PortfolioHoldingsColumns'
import {
  portfolioPositionKey,
  type Position,
  type PriceReturns,
} from './portfolioTypes'

export const HEATMAP_PERIODS = [
  { key: '1m', label: '1M' },
  { key: '3m', label: '3M' },
  { key: '6m', label: '6M' },
  { key: '1y', label: '1Y' },
  { key: 'holding', label: 'Holding' },
] as const

export type HeatmapPeriod = typeof HEATMAP_PERIODS[number]['key']

export interface HeatmapTile {
  key: string
  instrumentKey: string
  name: string
  symbol: string
  value: number
  size: number
  currentValue: number
  portfolioWeight: number
  pct: number | null
  unrealizedPnlBase: number | null
  itemStyle?: {
    color: string
    opacity: number
  }
  label?: {
    color: string
    textBorderColor: string
    textBorderWidth: number
    rich: {
      symbol: { color: string }
      return: { color: string }
    }
  }
}

interface EChartsFormatterParams {
  data?: HeatmapTile
}

export function formatReturn(pct: number | null): string {
  if (pct == null) return '—'
  return `${pct > 0 ? '+' : ''}${pct.toFixed(1)}%`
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

function holdingReturn(position: Position): number | null {
  const pnl = position.unrealized_pnl_base
  if (pnl == null) return null
  const costBasis = position.value - pnl
  if (Math.abs(costBasis) < 0.005) return null
  return pnl / costBasis * 100
}

export function formatHeatmapTooltip(
  tile: HeatmapTile,
  periodLabel: string,
): string {
  const holdingPnl = periodLabel === 'Holding'
    ? `<br/>Unrealized P&amp;L&nbsp;&nbsp;<strong>${
        tile.unrealizedPnlBase == null
          ? '—'
          : formatSignedCurrency(tile.unrealizedPnlBase)
      }</strong>`
    : ''

  return [
    `<strong>${escapeHtml(tile.symbol)}</strong>`,
    `<br/>${escapeHtml(tile.name)}`,
    `<br/><br/>${escapeHtml(periodLabel)} return&nbsp;&nbsp;<strong>${formatReturn(tile.pct)}</strong>`,
    holdingPnl,
    `<br/>Current value&nbsp;&nbsp;<strong>${EUR_WHOLE.format(tile.currentValue)}</strong>`,
    `<br/>Portfolio weight&nbsp;&nbsp;<strong>${tile.portfolioWeight.toFixed(1)}%</strong>`,
  ].join('')
}

export function buildHeatmapTiles(
  positions: Position[],
  returnsByKey: ReadonlyMap<string, PriceReturns>,
  period: HeatmapPeriod,
  chartColors: ChartColors,
): HeatmapTile[] {
  const rawTiles = positions.map((position) => {
    const positionKey = portfolioPositionKey(position)
    const pct = period === 'holding'
      ? holdingReturn(position)
      : returnsByKey.get(positionKey)?.windows[period]?.pct ?? null
    return {
      key: positionKey,
      instrumentKey: position.instrument_key,
      name: position.name || position.symbol,
      symbol: position.symbol,
      value: Math.max(Math.abs(position.value), 0.01),
      size: Math.max(Math.abs(position.value), 0.01),
      currentValue: position.value,
      portfolioWeight: position.weight_pct,
      pct,
      unrealizedPnlBase: position.unrealized_pnl_base ?? null,
    }
  })
  const largestMove = Math.max(
    1,
    ...rawTiles.map(({ pct }) => Math.abs(pct ?? 0)),
  )

  return rawTiles
    .map((tile) => {
      const tone = tile.pct == null
        ? chartColors.unassignedCategory
        : tile.pct >= 0
          ? chartColors.positive
          : chartColors.negative
      // Performance tiles are deliberately translucent, which visually
      // produces pale green/red panels in both themes. Use dark ink on those
      // panels; deriving contrast from the opaque semantic source color can
      // incorrectly select white before ECharts applies opacity.
      const labelColor = tile.pct == null
        ? chartColors.tooltipText
        : chartColors.labelDark
      const opacity = tile.pct == null
        ? 0.22
        : 0.58 + Math.min(Math.abs(tile.pct) / largestMove, 1) * 0.42

      return {
        ...tile,
        itemStyle: {
          color: tone,
          opacity,
        },
        label: {
          color: labelColor,
          textBorderColor: tone,
          textBorderWidth: 0,
          rich: {
            symbol: { color: labelColor },
            return: { color: labelColor },
          },
        },
      }
    })
    .sort((a, b) => b.size - a.size)
}

export function buildHeatmapOption({
  tiles,
  periodLabel,
  chartColors,
}: {
  tiles: HeatmapTile[]
  periodLabel: string
  chartColors: ChartColors
}): EChartsCoreOption {
  return {
    backgroundColor: 'transparent',
    tooltip: {
      trigger: 'item',
      confine: true,
      showDelay: 50,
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
        params.data ? formatHeatmapTooltip(params.data, periodLabel) : '',
    },
    series: [{
      id: 'portfolio-performance',
      name: `${periodLabel} performance`,
      type: 'treemap',
      width: '100%',
      height: '100%',
      top: 0,
      left: 0,
      right: 0,
      bottom: 0,
      roam: false,
      nodeClick: false,
      breadcrumb: { show: false },
      sort: 'desc',
      visibleMin: 1,
      childrenVisibleMin: 1,
      squareRatio: 4 / 3,
      cursor: 'pointer',
      label: {
        show: true,
        position: 'insideTopLeft',
        distance: 7,
        formatter: (params: EChartsFormatterParams) => {
          const tile = params.data
          return tile
            ? `{symbol|${tile.symbol}}\n{return|${formatReturn(tile.pct)}}`
            : ''
        },
        color: chartColors.tooltipText,
        overflow: 'truncate',
        rich: {
          symbol: {
            fontSize: 13,
            fontWeight: 700,
            lineHeight: 18,
          },
          return: {
            fontSize: 11,
            fontWeight: 500,
            lineHeight: 16,
          },
        },
      },
      upperLabel: { show: false },
      itemStyle: {
        borderColor: chartColors.allocationStroke,
        borderWidth: 2,
        gapWidth: 2,
        borderRadius: 3,
      },
      emphasis: {
        focus: 'self',
        upperLabel: { show: false },
        label: {
          show: true,
        },
        itemStyle: {
          opacity: 1,
          borderColor: chartColors.tooltipText,
          borderWidth: 2,
          shadowBlur: 18,
          shadowColor: 'rgba(0, 0, 0, 0.26)',
        },
      },
      data: tiles,
      animationDuration: 650,
      animationDurationUpdate: 500,
      animationEasing: 'cubicOut',
      animationEasingUpdate: 'cubicOut',
      universalTransition: true,
    }],
  }
}
