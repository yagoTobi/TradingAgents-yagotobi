// Shared types and utility formatters for RecommendationCard sub-components.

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

export const SEVERITY_DOT: Record<string, string> = { high: 'bg-negative', medium: 'bg-warning', low: 'bg-muted' }

export function fmtPrice(v?: number | null): string {
  if (v == null) return '—'
  return `$${v.toLocaleString(undefined, { maximumFractionDigits: 2 })}`
}

export function fmtZone(low?: number | null, high?: number | null): string {
  if (low == null && high == null) return '—'
  if (low != null && high != null && low !== high) return `${fmtPrice(low)}–${fmtPrice(high)}`
  return fmtPrice(low ?? high)
}

export function fmtPct(v?: number | null): string {
  if (v == null) return '—'
  return `${v}%`
}

export function fmtWeight(w?: PortfolioWeight | null): string {
  if (!w) return '—'
  const unit = w.unit === 'pct_nav' ? '% NAV' : w.unit === 'pct_sleeve' ? '% sleeve' : w.unit === 'x_benchmark' ? 'x bench' : ''
  if (w.min_pct != null && w.max_pct != null) return `${w.min_pct}–${w.max_pct}${unit ? ' ' + unit : ''}`
  if (w.max_pct != null) return `${w.max_pct}${unit ? ' ' + unit : ''}`
  if (w.min_pct != null) return `${w.min_pct}${unit ? ' ' + unit : ''}`
  return '—'
}
