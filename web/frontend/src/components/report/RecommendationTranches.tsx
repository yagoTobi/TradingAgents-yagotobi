// RecommendationTranches — scale-in plan with tranche tiles.

import { Grid } from '@astryxdesign/core/Grid'
import { VStack } from '@astryxdesign/core/VStack'
import { fmtZone } from './recommendationTypes'
import type { Tranche } from './recommendationTypes'

interface Props {
  tranches: Tranche[]
}

export default function RecommendationTranches({ tranches }: Props) {
  return (
    <VStack gap={2}>
      <div className="text-xs uppercase tracking-widest text-muted">
        Scale-in plan ({tranches.length} tranche{tranches.length === 1 ? '' : 's'})
      </div>
      <Grid columns={{ minWidth: 160, max: 3 }} gap={2}>
        {tranches.map((t) => (
          <div key={t.tranche_n} className="bg-bg border border-border rounded p-3">
            <div className="text-xs text-muted mb-1">Tranche {t.tranche_n}</div>
            <div className="text-sm text-fg font-bold">{fmtZone(t.price_zone_low, t.price_zone_high)}</div>
            <div className="text-xs text-positive mt-0.5">{t.size_pct}% of position</div>
            {t.trigger && <div className="text-xs text-muted mt-1.5 leading-relaxed">{t.trigger}</div>}
          </div>
        ))}
      </Grid>
    </VStack>
  )
}
