// RecommendationMetrics — four key metric tiles: Current, Entry, Hard stop, Sizing.

import { Grid } from '@astryxdesign/core/Grid'
import { fmtPrice, fmtWeight } from './recommendationTypes'
import type { PriceLevels, PortfolioWeight } from './recommendationTypes'

interface Props {
  price_levels?: PriceLevels | null
  portfolio_weight?: PortfolioWeight | null
}

function Metric({ label, value, accent }: { label: string; value: string; accent?: string }) {
  return (
    <div className="bg-bg border border-border rounded p-2">
      <div className="text-xs uppercase tracking-wider text-muted">{label}</div>
      <div className={`text-base font-bold ${accent ?? 'text-fg'}`}>{value}</div>
    </div>
  )
}

export default function RecommendationMetrics({ price_levels, portfolio_weight }: Props) {
  return (
    <Grid columns={{ minWidth: 120, max: 4 }} gap={2}>
      <Metric label="Current" value={fmtPrice(price_levels?.current)} />
      <Metric label="Entry" value={fmtPrice(price_levels?.entry)} accent="text-positive" />
      <Metric label="Hard stop" value={fmtPrice(price_levels?.hard_stop)} accent="text-negative" />
      <Metric label="Sizing" value={fmtWeight(portfolio_weight)} />
    </Grid>
  )
}
