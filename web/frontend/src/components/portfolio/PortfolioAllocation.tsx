import { PieChart, Pie, Cell, Tooltip, ResponsiveContainer } from 'recharts'
import { useChartColors } from '../../hooks/useChartColors'
import type { PieSlice } from './portfolioTypes'
import { DenseTable } from '../common/DenseTable'
import type { ColSpec } from '../common/DenseTable'

const ALLOCATION_COLS: readonly ColSpec[] = [
  { width: '70%', align: 'left' },
  { width: '30%', align: 'right' },
]

interface Props {
  data: PieSlice[]
  heading: string
}

export function PortfolioAllocation({ data, heading }: Props) {
  const chartColors = useChartColors()

  if (!data || data.length === 0) return null

  const total = data.reduce((sum, d) => sum + d.value, 0)
  const pct = (v: number) => (total > 0 ? (v / total) * 100 : 0)
  const sorted = [...data].sort((a, b) => b.value - a.value)
  const totalLabel =
    total >= 1e6 ? `€${(total / 1e6).toFixed(1)}M`
    : total >= 1e3 ? `€${(total / 1e3).toFixed(0)}k`
    : `€${total.toFixed(0)}`

  return (
    <div className="mb-6">
      <p className="text-xs text-muted uppercase tracking-wider mb-3">{heading}</p>
      <div className="flex flex-col md:flex-row md:items-center gap-4">

        {/* Category breakdown legend table */}
        <div className="md:w-2/5 min-w-0">
          <DenseTable cols={ALLOCATION_COLS} aria-label={heading}>
            <thead className="sr-only">
              <tr>
                <th scope="col">Category</th>
                <th scope="col">Weight</th>
              </tr>
            </thead>
            <tbody>
              {sorted.map((d, i) => (
                <tr key={d.name} className="[&>td]:border-b [&>td]:border-border/40">
                  <td className="py-1 pr-2">
                    <span className="inline-flex items-center gap-2 min-w-0">
                      {/* Decorative colour swatch — hidden from AT */}
                      <span
                        aria-hidden="true"
                        className="w-2.5 h-2.5 rounded-full shrink-0"
                        style={{ background: d.color_hex ?? chartColors.categoricalPalette[i % chartColors.categoricalPalette.length] }}
                      />
                      <span className="text-fg truncate text-xs">{d.name}</span>
                    </span>
                  </td>
                  <td className="py-1 text-right text-xs text-muted tabular-nums">
                    {pct(d.value).toFixed(1)}%
                  </td>
                </tr>
              ))}
            </tbody>
          </DenseTable>
        </div>

        {/* Donut chart — purely visual, data already in the legend table above */}
        <div inert className="md:w-3/5 min-w-0 relative">
          <ResponsiveContainer width="100%" height={240}>
            <PieChart>
              <Pie
                data={sorted}
                cx="50%"
                cy="50%"
                innerRadius={70}
                outerRadius={100}
                dataKey="value"
                paddingAngle={0}
                stroke={chartColors.allocationStroke}
                strokeWidth={1.5}
                isAnimationActive={false}
                tabIndex={-1}
              >
                {sorted.map((d, i) => (
                  <Cell key={d.name} fill={d.color_hex ?? chartColors.categoricalPalette[i % chartColors.categoricalPalette.length]} />
                ))}
              </Pie>
              <Tooltip
                formatter={(value: number) =>
                  `€${value.toLocaleString(undefined, { maximumFractionDigits: 0 })} · ${pct(value).toFixed(1)}%`
                }
                contentStyle={{
                  backgroundColor: chartColors.tooltipBackground,
                  border: `1px solid ${chartColors.tooltipBorder}`,
                  borderRadius: '6px',
                  color: chartColors.tooltipText,
                  fontSize: '12px',
                }}
              />
            </PieChart>
          </ResponsiveContainer>
          <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
            <span className="text-base text-fg">{totalLabel}</span>
            <span className="text-xs text-muted uppercase tracking-wider">Total</span>
          </div>
        </div>

      </div>
    </div>
  )
}
