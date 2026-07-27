// PriceLevelBar — bespoke SVG price-level visualisation extracted from RecommendationCard.
// Design-choice mark colours are resolved via useChartColors(); backend color_hex data exempt.

import { useMemo } from 'react'
import { useChartColors } from '../../hooks/useChartColors'

export interface PriceLevels {
  current?: number | null
  entry?: number | null
  target?: number | null
  hard_stop?: number | null
  thesis_break?: number | null
  ma_200?: number | null
  prior_peak?: number | null
}

interface PriceMark {
  value: number
  label: string
  color: string
  shape: 'line' | 'dot' | 'dash'
}

function fmtPrice(v?: number | null): string {
  if (v == null) return '—'
  return `$${v.toLocaleString(undefined, { maximumFractionDigits: 2 })}`
}

interface Props {
  levels?: PriceLevels | null
  target?: number | null
}

export function PriceLevelBar({ levels, target }: Props) {
  const chartColors = useChartColors()

  const marks = useMemo((): PriceMark[] => {
    if (!levels) return []
    const m: PriceMark[] = []
    if (levels.thesis_break != null) m.push({ value: levels.thesis_break, label: 'Thesis break', color: chartColors.negative, shape: 'dash' })
    if (levels.hard_stop != null)    m.push({ value: levels.hard_stop, label: 'Hard stop', color: chartColors.negative, shape: 'line' })
    if (levels.entry != null)        m.push({ value: levels.entry, label: 'Entry', color: chartColors.positive, shape: 'dot' })
    if (levels.current != null)      m.push({ value: levels.current, label: 'Current', color: chartColors.info, shape: 'dot' })
    if (levels.ma_200 != null)       m.push({ value: levels.ma_200, label: '200-day MA', color: chartColors.warning, shape: 'dash' })
    const tgt = levels.target ?? target ?? null
    if (tgt != null)                 m.push({ value: tgt, label: 'Target', color: chartColors.positive, shape: 'dot' })
    if (levels.prior_peak != null)   m.push({ value: levels.prior_peak, label: 'Prior peak', color: chartColors.axisTick, shape: 'line' })
    return m
  }, [levels, target, chartColors])

  if (marks.length === 0) return null

  const values = marks.map((m) => m.value)
  const minVal = Math.min(...values)
  const maxVal = Math.max(...values)
  const span = Math.max(maxVal - minVal, 1)
  const padding = span * 0.05
  const lo = minVal - padding
  const hi = maxVal + padding
  const range = hi - lo

  const W = 560
  const xFor = (v: number) => ((v - lo) / range) * W
  const sorted = [...marks].sort((a, b) => a.value - b.value)

  return (
    <div className="px-2">
      <svg viewBox={`0 0 ${W} 56`} className="w-full">
        <line x1={0} y1={28} x2={W} y2={28} stroke={chartColors.tooltipBorder} strokeWidth={4} strokeLinecap="round" />
        {sorted.map((m, i) => {
          const x = xFor(m.value)
          if (m.shape === 'dot') return <circle key={i} cx={x} cy={28} r={5} fill={m.color} />
          if (m.shape === 'dash') return <line key={i} x1={x} y1={18} x2={x} y2={38} stroke={m.color} strokeWidth={1.5} strokeDasharray="3 2" />
          return <line key={i} x1={x} y1={18} x2={x} y2={38} stroke={m.color} strokeWidth={1.5} />
        })}
      </svg>
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-x-3 gap-y-1 mt-2 text-xs">
        {sorted.map((m, i) => (
          <div key={i} className="flex items-center gap-1.5 text-muted">
            <span className="inline-block w-2 h-2 rounded-full shrink-0" style={{ background: m.color }} />
            <span className="text-fg/80">{m.label}</span>
            <span className="text-muted ml-auto">{fmtPrice(m.value)}</span>
          </div>
        ))}
      </div>
    </div>
  )
}
