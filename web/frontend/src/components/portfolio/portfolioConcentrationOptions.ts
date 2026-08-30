import type { EChartsCoreOption } from 'echarts/core'
import type { ChartColors } from '../../hooks/useChartColors'
import type { Position } from './portfolioTypes'

const EUR = new Intl.NumberFormat('en-GB', {
  style: 'currency',
  currency: 'EUR',
  maximumFractionDigits: 0,
})

interface LabelContrast {
  color: string
  textBorderColor: string
}

export interface ConcentrationTile {
  name: string
  symbol: string
  fullName: string
  instrumentKey: string
  value: number
  portfolioWeight: number
  sleeve: string
  assetClass: string
  currency: string
  itemStyle: {
    color: string
    borderColor: string
    borderWidth: number
  }
  label: {
    color: string
    textBorderColor: string
    textBorderWidth: number
    rich: {
      symbol: { color: string }
      weight: { color: string }
    }
  }
}

interface FormatterParams {
  data?: ConcentrationTile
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

function rgbChannels(color: string): [number, number, number] | null {
  const hex = color.trim().match(/^#([\da-f]{3}|[\da-f]{6})$/i)?.[1]
  if (hex) {
    const expanded = hex.length === 3
      ? hex.split('').map((channel) => `${channel}${channel}`).join('')
      : hex
    return [0, 2, 4].map(
      (offset) => Number.parseInt(expanded.slice(offset, offset + 2), 16),
    ) as [number, number, number]
  }
  const rgb = color.match(/^rgba?\(([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)/i)
  return rgb
    ? [Number(rgb[1]), Number(rgb[2]), Number(rgb[3])]
    : null
}

export function readableLabelContrast(
  background: string,
  darkText: string,
  lightText: string,
): LabelContrast {
  const channels = rgbChannels(background)
  if (!channels) {
    return { color: lightText, textBorderColor: darkText }
  }
  const [red, green, blue] = channels.map((channel) => {
    const value = channel / 255
    return value <= 0.03928
      ? value / 12.92
      : ((value + 0.055) / 1.055) ** 2.4
  })
  const luminance = 0.2126 * red + 0.7152 * green + 0.0722 * blue
  const darkContrast = (luminance + 0.05) / 0.05
  const lightContrast = 1.05 / (luminance + 0.05)
  return darkContrast >= lightContrast
    ? { color: darkText, textBorderColor: lightText }
    : { color: lightText, textBorderColor: darkText }
}

function categoryColor(
  position: Position,
  categoryIndex: number,
  chartColors: ChartColors,
): string {
  const explicit = position.subcategory?.color_hex?.trim()
  return explicit || chartColors.categoricalPalette[
    categoryIndex % chartColors.categoricalPalette.length
  ]
}

export function buildConcentrationTiles(
  positions: Position[],
  chartColors: ChartColors,
): ConcentrationTile[] {
  const investable = positions.filter((position) => position.value > 0)
  const total = investable.reduce((sum, position) => sum + position.value, 0)
  const categories = [...new Set(investable.map(
    (position) => position.subcategory?.label || position.asset_class || 'Other',
  ))].sort()
  const categoryIndexes = new Map(categories.map((category, index) => [category, index]))

  return investable
    .map((position) => {
      const sleeve = position.subcategory?.label || 'Unassigned'
      const category = sleeve || position.asset_class || 'Other'
      const color = categoryColor(
        position,
        categoryIndexes.get(category) ?? 0,
        chartColors,
      )
      const contrast = readableLabelContrast(
        color,
        chartColors.labelDark,
        chartColors.labelLight,
      )
      return {
        name: position.symbol,
        symbol: position.symbol,
        fullName: position.name || position.symbol,
        instrumentKey: position.instrument_key,
        value: position.value,
        portfolioWeight: total > 0 ? position.value / total * 100 : 0,
        sleeve,
        assetClass: position.asset_class || 'Other',
        currency: position.currency || '—',
        itemStyle: {
          color,
          borderColor: chartColors.allocationStroke,
          borderWidth: 2,
        },
        label: {
          color: contrast.color,
          textBorderColor: contrast.textBorderColor,
          textBorderWidth: 2,
          rich: {
            symbol: { color: contrast.color },
            weight: { color: contrast.color },
          },
        },
      }
    })
    .sort((left, right) => right.value - left.value)
}

export function formatConcentrationTooltip(tile: ConcentrationTile): string {
  return [
    `<strong>${escapeHtml(tile.symbol)}</strong>`,
    `<br/>${escapeHtml(tile.fullName)}`,
    `<br/><br/>Current value&nbsp;&nbsp;<strong>${EUR.format(tile.value)}</strong>`,
    `<br/>Portfolio weight&nbsp;&nbsp;<strong>${tile.portfolioWeight.toFixed(2)}%</strong>`,
    `<br/>Mandate sleeve&nbsp;&nbsp;<strong>${escapeHtml(tile.sleeve)}</strong>`,
    `<br/>Asset class&nbsp;&nbsp;<strong>${escapeHtml(tile.assetClass)}</strong>`,
    `<br/>Trading currency&nbsp;&nbsp;<strong>${escapeHtml(tile.currency)}</strong>`,
  ].join('')
}

export function buildConcentrationOption({
  tiles,
  chartColors,
}: {
  tiles: ConcentrationTile[]
  chartColors: ChartColors
}): EChartsCoreOption {
  return {
    backgroundColor: 'transparent',
    animation: false,
    aria: {
      enabled: true,
      decal: { show: false },
      description: 'Position-size treemap. Tile area represents current portfolio weight and tile colour represents mandate sleeve.',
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
        params.data ? formatConcentrationTooltip(params.data) : '',
    },
    series: [{
      id: 'portfolio-concentration',
      name: 'Position concentration',
      type: 'treemap',
      roam: false,
      nodeClick: false,
      breadcrumb: { show: false },
      visibleMin: 1,
      squareRatio: 1.15,
      label: {
        show: true,
        position: 'insideTopLeft',
        padding: 8,
        overflow: 'truncate',
        formatter: (params: FormatterParams) => {
          const tile = params.data
          if (!tile || tile.portfolioWeight < 0.75) return ''
          const symbol = tile.symbol.replace(/[{}|]/g, '')
          return tile.portfolioWeight >= 2
            ? `{symbol|${symbol}}\n{weight|${tile.portfolioWeight.toFixed(1)}%}`
            : `{symbol|${symbol}}`
        },
        rich: {
          symbol: {
            fontSize: 13,
            fontWeight: 700,
            lineHeight: 18,
          },
          weight: {
            fontSize: 11,
            fontWeight: 600,
            lineHeight: 16,
          },
        },
      },
      upperLabel: { show: false },
      emphasis: {
        focus: 'self',
        itemStyle: {
          shadowBlur: 12,
          shadowColor: chartColors.tooltipBorder,
        },
      },
      data: tiles,
    }],
  }
}
