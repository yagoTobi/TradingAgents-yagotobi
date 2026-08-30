import { Link } from 'react-router-dom'
import { DenseTable } from '../common/DenseTable'
import type { ColSpec } from '../common/DenseTable'
import type { Position } from '../portfolio/portfolioTypes'

const POSITION_COLS: readonly ColSpec[] = [
  { width: '30%', align: 'left' },
  { width: '22%', align: 'left' },
  { width: '14%', align: 'left' },
  { width: '10%', align: 'left' },
  { width: '14%', align: 'right' },
  { width: '10%', align: 'right' },
]

const EUR = new Intl.NumberFormat('en-GB', {
  style: 'currency',
  currency: 'EUR',
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})

export function PortfolioRiskPositionTable({
  positions,
}: {
  positions: Position[]
}) {
  const sorted = [...positions].sort((left, right) => right.value - left.value)
  const total = sorted.reduce((sum, position) => sum + Math.max(position.value, 0), 0)

  return (
    <DenseTable
      cols={POSITION_COLS}
      aria-label="Exact current position detail"
      className="tabular-nums"
      data-testid="risk-position-table"
    >
      <thead>
        <tr className="text-xs uppercase text-muted">
          <th scope="col" className="border-b border-border py-2 pr-3 text-left">Instrument</th>
          <th scope="col" className="border-b border-border py-2 pr-3 text-left">Mandate sleeve</th>
          <th scope="col" className="border-b border-border py-2 pr-3 text-left">Asset class</th>
          <th scope="col" className="border-b border-border py-2 pr-3 text-left">Currency</th>
          <th scope="col" className="border-b border-border py-2 pr-3 text-right">Value</th>
          <th scope="col" className="border-b border-border py-2 text-right">Weight</th>
        </tr>
      </thead>
      <tbody>
        {sorted.map((position) => {
          const weight = total > 0 ? position.value / total * 100 : 0
          return (
            <tr key={position.instrument_key}>
              <td className="border-b border-border/60 py-2 pr-3">
                <Link
                  to={`/portfolio/instrument/${encodeURIComponent(position.instrument_key)}`}
                  className="font-semibold text-fg hover:text-accent"
                >
                  {position.symbol}
                </Link>
                <span className="block truncate text-xs text-muted">{position.name}</span>
              </td>
              <td className="border-b border-border/60 py-2 pr-3">
                {position.subcategory?.label || 'Unassigned'}
              </td>
              <td className="border-b border-border/60 py-2 pr-3">{position.asset_class}</td>
              <td className="border-b border-border/60 py-2 pr-3">{position.currency || '—'}</td>
              <td className="border-b border-border/60 py-2 pr-3 text-right">
                {EUR.format(position.value)}
              </td>
              <td className="border-b border-border/60 py-2 text-right">
                {weight.toFixed(2)}%
              </td>
            </tr>
          )
        })}
      </tbody>
    </DenseTable>
  )
}
