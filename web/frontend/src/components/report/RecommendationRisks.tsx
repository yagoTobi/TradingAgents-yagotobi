// RecommendationRisks — catalysts, risks, stop-loss, and hedging sections.

import { Grid } from '@astryxdesign/core/Grid'
import { VStack } from '@astryxdesign/core/VStack'
import { SEVERITY_DOT, fmtPrice, fmtPct } from './recommendationTypes'
import type { Catalyst, Risk, StopLoss, HedgeLeg } from './recommendationTypes'

interface Props {
  catalysts?: Catalyst[] | null
  risks?: Risk[] | null
  stop_loss?: StopLoss | null
  hedging?: HedgeLeg[] | null
}

export default function RecommendationRisks({ catalysts, risks, stop_loss, hedging }: Props) {
  const hasCatalysts = catalysts && catalysts.length > 0
  const hasRisks = risks && risks.length > 0
  const hasHedging = hedging && hedging.length > 0

  if (!hasCatalysts && !hasRisks && !stop_loss && !hasHedging) return null

  return (
    <VStack gap={4}>
      {(hasCatalysts || hasRisks) && (
        <Grid columns={{ minWidth: 220, max: 2 }} gap={3}>
          {hasCatalysts && (
            <div className="bg-bg border border-border rounded p-3">
              <div className="text-xs uppercase tracking-widest text-positive mb-2">Catalysts</div>
              <ul className="space-y-1.5 text-xs">
                {catalysts!.map((c, i) => (
                  <li key={i} className="flex items-start gap-2 text-fg/80">
                    <span className="w-1.5 h-1.5 rounded-full bg-positive mt-1.5 shrink-0" />
                    <span className="flex-1">
                      {c.label}
                      {c.date && <span className="text-muted ml-1">— {c.date}</span>}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {hasRisks && (
            <div className="bg-bg border border-border rounded p-3">
              <div className="text-xs uppercase tracking-widest text-negative mb-2">Risks</div>
              <ul className="space-y-1.5 text-xs">
                {risks!.map((r, i) => (
                  <li key={i} className="flex items-start gap-2 text-fg/80">
                    <span className={`w-1.5 h-1.5 rounded-full ${SEVERITY_DOT[r.severity ?? 'low'] ?? 'bg-muted'} mt-1.5 shrink-0`} />
                    <span className="flex-1">{r.label}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </Grid>
      )}
      {(stop_loss || hasHedging) && (
        <Grid columns={{ minWidth: 220, max: 2 }} gap={3}>
          {stop_loss && (
            <div className="bg-bg border border-border rounded p-3">
              <div className="text-xs uppercase tracking-widest text-negative mb-1">Stop loss</div>
              <div className="text-sm text-fg font-bold">{fmtPrice(stop_loss.level)}</div>
              <div className="text-xs text-muted mt-1">
                {stop_loss.kind && <span className="text-fg/80">{stop_loss.kind}</span>}
                {stop_loss.kind && stop_loss.anchor && <span className="text-muted/60"> · </span>}
                {stop_loss.anchor}
              </div>
            </div>
          )}
          {hasHedging && (
            <div className="bg-bg border border-border rounded p-3">
              <div className="text-xs uppercase tracking-widest text-warning mb-1">Hedging</div>
              <ul className="text-xs text-fg/80 space-y-1">
                {hedging!.map((h, i) => (
                  <li key={i}>
                    <span className="text-fg font-bold">{h.instrument}</span>
                    {h.tenor_months != null && <span className="text-muted"> · {h.tenor_months}m</span>}
                    {h.otm_pct != null && <span className="text-muted"> · {fmtPct(h.otm_pct)} OTM</span>}
                    {h.notional_pct != null && <span className="text-muted"> · {fmtPct(h.notional_pct)} notional</span>}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </Grid>
      )}
    </VStack>
  )
}
