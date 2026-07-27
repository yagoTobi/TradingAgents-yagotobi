// RecommendationCard — portfolio manager recommendation summary card.
// Same props/API contract preserved for ReportViewerPage compatibility.
// PriceLevelBar extracted to ./PriceLevelBar.tsx; PriceLevels re-exported here.

import { useMemo } from 'react'
import { ratingStyle } from '../../lib/ratings'
import { PriceLevelBar } from './PriceLevelBar'
import type { PriceLevels } from './PriceLevelBar'

export type { PriceLevels }

export interface Tranche {
  tranche_n: number
  size_pct: number
  price_zone_low?: number | null
  price_zone_high?: number | null
  trigger?: string | null
}

export interface StopLoss {
  kind?: string | null
  level?: number | null
  anchor?: string | null
}

export interface HedgeLeg {
  instrument: string
  tenor_months?: number | null
  otm_pct?: number | null
  notional_pct?: number | null
}

export interface Catalyst {
  label: string
  date?: string | null
  kind?: string | null
}

export interface Risk {
  label: string
  severity?: string | null
}

export interface PortfolioWeight {
  min_pct?: number | null
  max_pct?: number | null
  unit?: string | null
}

export interface RecommendationCardData {
  schema_version: string
  ticker: string
  trade_date: string
  run_id: string
  rating: string
  executive_summary: string
  investment_thesis: string
  price_target?: number | null
  time_horizon?: string | null
  position_action?: string | null
  tranches?: Tranche[] | null
  stop_loss?: StopLoss | null
  hedging?: HedgeLeg[] | null
  catalysts?: Catalyst[] | null
  risks?: Risk[] | null
  price_levels?: PriceLevels | null
  portfolio_weight?: PortfolioWeight | null
}

const SEVERITY_DOT: Record<string, string> = { high: 'bg-negative', medium: 'bg-warning', low: 'bg-muted' }

function fmtPrice(v?: number | null): string {
  if (v == null) return '—'
  return `$${v.toLocaleString(undefined, { maximumFractionDigits: 2 })}`
}

function fmtZone(low?: number | null, high?: number | null): string {
  if (low == null && high == null) return '—'
  if (low != null && high != null && low !== high) return `${fmtPrice(low)}–${fmtPrice(high)}`
  return fmtPrice(low ?? high)
}

function fmtPct(v?: number | null): string {
  if (v == null) return '—'
  return `${v}%`
}

function fmtWeight(w?: PortfolioWeight | null): string {
  if (!w) return '—'
  const unit = w.unit === 'pct_nav' ? '% NAV' : w.unit === 'pct_sleeve' ? '% sleeve' : w.unit === 'x_benchmark' ? 'x bench' : ''
  if (w.min_pct != null && w.max_pct != null) return `${w.min_pct}–${w.max_pct}${unit ? ' ' + unit : ''}`
  if (w.max_pct != null) return `${w.max_pct}${unit ? ' ' + unit : ''}`
  if (w.min_pct != null) return `${w.min_pct}${unit ? ' ' + unit : ''}`
  return '—'
}

function Metric({ label, value, accent }: { label: string; value: string; accent?: string }) {
  return (
    <div className="bg-bg border border-border-neutral rounded p-2">
      <div className="text-xs uppercase tracking-wider text-muted">{label}</div>
      <div className={`text-base font-bold ${accent ?? 'text-fg'}`}>{value}</div>
    </div>
  )
}

interface Props {
  card: RecommendationCardData
}

export default function RecommendationCard({ card }: Props) {
  const hasLevels = useMemo(
    () => !!(card.price_levels && Object.values(card.price_levels).some((v) => v != null)) || card.price_target != null,
    [card.price_levels, card.price_target],
  )
  const hasTranches = card.tranches && card.tranches.length > 0
  const hasCatalysts = card.catalysts && card.catalysts.length > 0
  const hasRisks = card.risks && card.risks.length > 0
  const hasHedging = card.hedging && card.hedging.length > 0

  return (
    <div className="bg-surface border border-border-neutral rounded-lg p-5 mb-4 font-mono">
      {/* Header */}
      <div className="flex items-center gap-3 mb-4">
        <span className="text-xl font-bold text-fg">{card.ticker}</span>
        <span className={`text-xs font-bold px-3 py-1 rounded ${ratingStyle(card.rating)}`}>
          {card.rating.toUpperCase()}
        </span>
        {card.position_action && (
          <span className="text-xs uppercase tracking-wider text-muted border border-border-neutral px-2 py-0.5 rounded">
            {card.position_action}
          </span>
        )}
        <span className="ml-auto text-xs text-muted">
          {card.time_horizon && <span>Horizon: <span className="text-info">{card.time_horizon}</span></span>}
          {card.time_horizon && card.price_target != null && <span className="text-muted/60 mx-2">·</span>}
          {card.price_target != null && <span>PT: <span className="text-positive">{fmtPrice(card.price_target)}</span></span>}
        </span>
      </div>

      {/* Key metrics */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-2 mb-4">
        <Metric label="Current" value={fmtPrice(card.price_levels?.current)} />
        <Metric label="Entry" value={fmtPrice(card.price_levels?.entry)} accent="text-positive" />
        <Metric label="Hard stop" value={fmtPrice(card.price_levels?.hard_stop)} accent="text-negative" />
        <Metric label="Sizing" value={fmtWeight(card.portfolio_weight)} />
      </div>

      {/* TL;DR executive summary */}
      <div className="mb-4 p-3 bg-info/5 border-l-2 border-info rounded text-xs text-fg/90 leading-relaxed">
        <span className="text-info font-bold">TL;DR </span>
        {card.executive_summary}
      </div>

      {/* Price levels bar */}
      {hasLevels && (
        <div className="mb-4">
          <div className="text-xs uppercase tracking-widest text-muted mb-2">Price levels</div>
          <PriceLevelBar levels={card.price_levels} target={card.price_target} />
        </div>
      )}

      {/* Tranches */}
      {hasTranches && (
        <div className="mb-4">
          <div className="text-xs uppercase tracking-widest text-muted mb-2">
            Scale-in plan ({card.tranches!.length} tranche{card.tranches!.length === 1 ? '' : 's'})
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
            {card.tranches!.map((t) => (
              <div key={t.tranche_n} className="bg-bg border border-border-neutral rounded p-3">
                <div className="text-xs text-muted mb-1">Tranche {t.tranche_n}</div>
                <div className="text-sm text-fg font-bold">{fmtZone(t.price_zone_low, t.price_zone_high)}</div>
                <div className="text-xs text-positive mt-0.5">{t.size_pct}% of position</div>
                {t.trigger && <div className="text-xs text-muted mt-1.5 leading-relaxed">{t.trigger}</div>}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Catalysts + Risks */}
      {(hasCatalysts || hasRisks) && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 mb-4">
          {hasCatalysts && (
            <div className="bg-bg border border-border-neutral rounded p-3">
              <div className="text-xs uppercase tracking-widest text-positive mb-2">Catalysts</div>
              <ul className="space-y-1.5 text-xs">
                {card.catalysts!.map((c, i) => (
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
            <div className="bg-bg border border-border-neutral rounded p-3">
              <div className="text-xs uppercase tracking-widest text-negative mb-2">Risks</div>
              <ul className="space-y-1.5 text-xs">
                {card.risks!.map((r, i) => (
                  <li key={i} className="flex items-start gap-2 text-fg/80">
                    <span className={`w-1.5 h-1.5 rounded-full ${SEVERITY_DOT[r.severity ?? 'low'] ?? 'bg-muted'} mt-1.5 shrink-0`} />
                    <span className="flex-1">{r.label}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      {/* Stop loss + Hedging */}
      {(card.stop_loss || hasHedging) && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {card.stop_loss && (
            <div className="bg-bg border border-border-neutral rounded p-3">
              <div className="text-xs uppercase tracking-widest text-negative mb-1">Stop loss</div>
              <div className="text-sm text-fg font-bold">{fmtPrice(card.stop_loss.level)}</div>
              <div className="text-xs text-muted mt-1">
                {card.stop_loss.kind && <span className="text-fg/80">{card.stop_loss.kind}</span>}
                {card.stop_loss.kind && card.stop_loss.anchor && <span className="text-muted/60"> · </span>}
                {card.stop_loss.anchor}
              </div>
            </div>
          )}
          {hasHedging && (
            <div className="bg-bg border border-border-neutral rounded p-3">
              <div className="text-xs uppercase tracking-widest text-warning mb-1">Hedging</div>
              <ul className="text-xs text-fg/80 space-y-1">
                {card.hedging!.map((h, i) => (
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
        </div>
      )}
    </div>
  )
}
