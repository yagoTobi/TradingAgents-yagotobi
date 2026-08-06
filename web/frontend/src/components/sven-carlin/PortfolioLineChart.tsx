import {
  LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer,
} from 'recharts'
import { Text } from '@astryxdesign/core/Text'
import { useChartColors } from '../../hooks/useChartColors'
import type { PortfolioSnapshot } from './svenCarlinTypes'

interface PortfolioLineChartProps {
  snapshots: PortfolioSnapshot[] | undefined
}

export function PortfolioLineChart({ snapshots }: PortfolioLineChartProps) {
  const chartColors = useChartColors()

  const points = (snapshots ?? [])
    .filter((s) => s.totalValueEUR != null)
    .map((s) => ({ date: s.date, value: s.totalValueEUR as number }))

  if (points.length < 2) return null

  const fmt = (v: number) =>
    v >= 1e6
      ? `€${(v / 1e6).toFixed(2)}M`
      : v >= 1e3
      ? `€${(v / 1e3).toFixed(1)}k`
      : `€${v.toFixed(0)}`

  const shortDate = (d: unknown) => {
    if (typeof d !== 'string') return String(d)
    const dt = new Date(`${d}T00:00:00`)
    return dt.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
  }

  return (
    <div data-testid="value-history-chart">
      <Text type="label" weight="semibold" display="block" className="mb-2">
        Portfolio Value Over Time
      </Text>
      <ResponsiveContainer width="100%" height={200}>
        <LineChart data={points} margin={{ top: 4, right: 4, bottom: 4, left: 0 }}>
          <XAxis
            dataKey="date"
            tickFormatter={shortDate}
            tick={{ fill: chartColors.axisTick, fontSize: 10 }}
            tickLine={false}
            axisLine={false}
            interval="preserveStartEnd"
          />
          <YAxis
            tickFormatter={fmt}
            tick={{ fill: chartColors.axisTick, fontSize: 10 }}
            tickLine={false}
            axisLine={false}
            width={60}
          />
          <Tooltip
            formatter={(value: number) => [fmt(value), 'Value']}
            labelFormatter={shortDate}
            contentStyle={{
              backgroundColor: chartColors.tooltipBackground,
              border: `1px solid ${chartColors.tooltipBorder}`,
              borderRadius: '6px',
              color: chartColors.tooltipText,
              fontSize: '12px',
            }}
          />
          <Line
            type="monotone"
            dataKey="value"
            stroke={chartColors.info}
            strokeWidth={2}
            dot={false}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}
