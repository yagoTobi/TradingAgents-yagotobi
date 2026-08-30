import { useCallback, useMemo } from 'react'
import type { ECElementEvent } from 'echarts/core'
import { Link, useNavigate } from 'react-router-dom'
import { useChartColors } from '../../hooks/useChartColors'
import { EChart } from '../common/EChart'
import {
  buildConcentrationOption,
  buildConcentrationTiles,
  type ConcentrationTile,
} from './portfolioConcentrationOptions'
import type { Position } from './portfolioTypes'

export {
  buildConcentrationOption,
  buildConcentrationTiles,
  formatConcentrationTooltip,
  readableLabelContrast,
  type ConcentrationTile,
} from './portfolioConcentrationOptions'

const EUR = new Intl.NumberFormat('en-GB', {
  style: 'currency',
  currency: 'EUR',
  maximumFractionDigits: 0,
})

export function PortfolioConcentrationTreemap({
  positions,
}: {
  positions: Position[]
}) {
  const navigate = useNavigate()
  const chartColors = useChartColors()
  const tiles = useMemo(
    () => buildConcentrationTiles(positions, chartColors),
    [chartColors, positions],
  )
  const option = useMemo(
    () => buildConcentrationOption({ tiles, chartColors }),
    [chartColors, tiles],
  )
  const detailsId = 'portfolio-concentration-details'
  const handleChartClick = useCallback((event: ECElementEvent) => {
    const tile = event.data as ConcentrationTile | undefined
    if (tile?.instrumentKey) {
      navigate(`/portfolio/instrument/${encodeURIComponent(tile.instrumentKey)}`)
    }
  }, [navigate])

  if (tiles.length === 0) return null

  return (
    <section aria-labelledby="portfolio-concentration-heading" className="min-w-0">
      <header className="mb-3 min-h-12">
        <p
          id="portfolio-concentration-heading"
          className="text-xs uppercase tracking-wider text-muted"
        >
          Position size
        </p>
        <p className="mt-1 text-xs text-muted">
          Area is current weight · colour is mandate sleeve
        </p>
      </header>
      <figure className="min-w-0 overflow-hidden rounded border border-border bg-surface/40">
        <EChart
          option={option}
          ariaLabel="Position-size treemap by mandate sleeve"
          ariaDescribedBy={detailsId}
          testId="portfolio-concentration-echart"
          onChartClick={handleChartClick}
        />
      </figure>
      <ul id={detailsId} className="sr-only">
        {tiles.map((tile) => (
          <li key={tile.instrumentKey}>
            <Link to={`/portfolio/instrument/${encodeURIComponent(tile.instrumentKey)}`}>
              {tile.symbol}, {tile.fullName}, {tile.portfolioWeight.toFixed(2)}%,
              {' '}{EUR.format(tile.value)}, {tile.sleeve}, {tile.assetClass},
              {' '}{tile.currency}
            </Link>
          </li>
        ))}
      </ul>
    </section>
  )
}
