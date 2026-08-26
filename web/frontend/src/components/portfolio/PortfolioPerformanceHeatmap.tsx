import { useCallback, useMemo, useState } from 'react'
import type { ECElementEvent } from 'echarts/core'
import {
  SegmentedControl,
  SegmentedControlItem,
} from '@astryxdesign/core/SegmentedControl'
import { useNavigate } from 'react-router-dom'
import { useChartColors } from '../../hooks/useChartColors'
import { EChart } from '../common/EChart'
import {
  buildHeatmapOption,
  buildHeatmapTiles,
  HEATMAP_PERIODS,
  type HeatmapPeriod,
  type HeatmapTile,
} from './portfolioPerformanceHeatmapOptions'
import type { Position, PriceReturns } from './portfolioTypes'

export {
  formatHeatmapTooltip,
  formatReturn,
  type HeatmapTile,
} from './portfolioPerformanceHeatmapOptions'

interface Props {
  positions: Position[]
  returnsByKey: ReadonlyMap<string, PriceReturns>
}

export function PortfolioPerformanceHeatmap({
  positions,
  returnsByKey,
}: Props) {
  const navigate = useNavigate()
  const chartColors = useChartColors()
  const [period, setPeriod] = useState<HeatmapPeriod>('1m')
  const periodLabel = HEATMAP_PERIODS.find(({ key }) => key === period)?.label
    ?? period.toUpperCase()

  const tiles = useMemo(
    () => buildHeatmapTiles(positions, returnsByKey, period, chartColors),
    [chartColors, period, positions, returnsByKey],
  )
  const option = useMemo(
    () => buildHeatmapOption({ tiles, periodLabel, chartColors }),
    [chartColors, periodLabel, tiles],
  )

  const handleChartClick = useCallback((event: ECElementEvent) => {
    const tile = event.data as HeatmapTile | undefined
    if (tile?.instrumentKey) {
      navigate(`/portfolio/instrument/${encodeURIComponent(tile.instrumentKey)}`)
    }
  }, [navigate])

  return (
    <section aria-labelledby="portfolio-heatmap-heading" className="min-w-0">
      <header className="mb-3 flex min-h-12 flex-wrap items-end justify-between gap-3">
        <span>
          <p
            id="portfolio-heatmap-heading"
            className="text-xs text-muted uppercase tracking-wider"
          >
            Portfolio performance
          </p>
          <p className="mt-1 text-xs text-muted">
            Tile size reflects holding value
          </p>
        </span>
        <SegmentedControl
          value={period}
          onChange={(value) => setPeriod(value as HeatmapPeriod)}
          label="Portfolio performance period"
          size="sm"
          layout="hug"
        >
          {HEATMAP_PERIODS.map(({ key, label }) => (
            <SegmentedControlItem key={key} value={key} label={label} />
          ))}
        </SegmentedControl>
      </header>

      <div
        data-testid="portfolio-performance-heatmap"
        className="relative min-w-0 overflow-visible rounded border border-border bg-surface/40"
      >
        <EChart
          option={option}
          ariaLabel={`Portfolio performance treemap for ${periodLabel}`}
          testId="portfolio-performance-echart"
          onChartClick={handleChartClick}
        />
      </div>
    </section>
  )
}
