import { useMemo } from 'react'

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

export interface PriceLevels {
  current?: number | null
  entry?: number | null
  target?: number | null
  hard_stop?: number | null
  thesis_break?: number | null
  ma_200?: number | null
  prior_peak?: number | null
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

const RATING_PILL: Record<string, string> = {
  Buy:         'bg-green-900/60 text-green-300 border border-green-700',
  Overweight:  'bg-emerald-900/60 text-emerald-300 border border-emerald-700',
  Hold:        'bg-yellow-900/60 text-yellow-300 border border-yellow-700',
  Underweight: 'bg-orange-900/60 text-orange-300 border border-orange-700',
  Sell:        'bg-red-900/60 text-red-300 border border-red-700',
}

const SEVERITY_DOT: Record<string, string> = {
  high: 'bg-red-500',
  medium: 'bg-amber-500',
  low: 'bg-gray-500',
}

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

interface PriceMark {
  value: number
  label: string
  color: string
  shape: 'line' | 'dot' | 'dash'
}

function buildPriceMarks(levels?: PriceLevels | null, target?: number | null): PriceMark[] {
  if (!levels) return []
  const marks: PriceMark[] = []
  if (levels.thesis_break != null) marks.push({ value: levels.thesis_break, label: 'Thesis break', color: '#dc2626', shape: 'dash' })
  if (levels.hard_stop != null)    marks.push({ value: levels.hard_stop, label: 'Hard stop', color: '#dc2626', shape: 'line' })
  if (levels.entry != null)        marks.push({ value: levels.entry, label: 'Entry', color: '#16a34a', shape: 'dot' })
  if (levels.current != null)      marks.push({ value: levels.current, label: 'Current', color: '#22d3ee', shape: 'dot' })
  if (levels.ma_200 != null)       marks.push({ value: levels.ma_200, label: '200-day MA', color: '#d97706', shape: 'dash' })
  const tgt = levels.target ?? target ?? null
  if (tgt != null)                 marks.push({ value: tgt, label: 'Target', color: '#16a34a', shape: 'dot' })
  if (levels.prior_peak != null)   marks.push({ value: levels.prior_peak, label: 'Prior peak', color: '#9ca3af', shape: 'line' })
  return marks
}

interface PriceLevelBarProps {
  marks: PriceMark[]
}

function PriceLevelBar({ marks }: PriceLevelBarProps) {
  if (marks.length === 0) return null
  const values = marks.map((m) => m.value)
  const min = Math.min(...values)
  const max = Math.max(...values)
  const span = Math.max(max - min, 1)
  const padding = span * 0.05
  const lo = min - padding
  const hi = max + padding
  const range = hi - lo

  const W = 560
  const xFor = (v: number) => ((v - lo) / range) * W

  // Sort marks by value for label collision handling.
  const sorted = [...marks].sort((a, b) => a.value - b.value)

  return (
    <div className="px-2">
      <svg viewBox={`0 0 ${W} 56`} className="w-full">
        <line x1={0} y1={28} x2={W} y2={28} stroke="#374151" strokeWidth={4} strokeLinecap="round" />
        {sorted.map((m, i) => {
          const x = xFor(m.value)
          if (m.shape === 'dot') {
            return <circle key={i} cx={x} cy={28} r={5} fill={m.color} />
          }
          if (m.shape === 'dash') {
            return <line key={i} x1={x} y1={18} x2={x} y2={38} stroke={m.color} strokeWidth={1.5} strokeDasharray="3 2" />
          }
          return <line key={i} x1={x} y1={18} x2={x} y2={38} stroke={m.color} strokeWidth={1.5} />
        })}
      </svg>
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-x-3 gap-y-1 mt-2 text-[10px] font-mono">
        {sorted.map((m, i) => (
          <div key={i} className="flex items-center gap-1.5 text-gray-400">
            <span
              className="inline-block w-2 h-2 rounded-full shrink-0"
              style={{ background: m.color }}
            />
            <span className="text-gray-300">{m.label}</span>
            <span className="text-gray-500 ml-auto">{fmtPrice(m.value)}</span>
          </div>
        ))}
      </div>
    </div>
  )
}

interface Props {
  card: RecommendationCardData
}

export default function RecommendationCard({ card }: Props) {
  const ratingCls = RATING_PILL[card.rating] ?? 'bg-gray-800 text-gray-300 border border-gray-600'
  const marks = useMemo(() => buildPriceMarks(card.price_levels, card.price_target), [card.price_levels, card.price_target])

  const hasTranches = card.tranches && card.tranches.length > 0
  const hasCatalysts = card.catalysts && card.catalysts.length > 0
  const hasRisks = card.risks && card.risks.length > 0
  const hasHedging = card.hedging && card.hedging.length > 0

  return (
    <div className="bg-gray-900 border border-gray-700 rounded-lg p-5 mb-4 font-mono">
      {/* Header row */}
      <div className="flex items-center gap-3 mb-4">
        <span className="text-xl font-bold text-white">{card.ticker}</span>
        <span className={`text-xs font-bold px-3 py-1 rounded ${ratingCls}`}>
          {card.rating.toUpperCase()}
        </span>
        {card.position_action && (
          <span className="text-[10px] uppercase tracking-wider text-gray-400 border border-gray-700 px-2 py-0.5 rounded">
            {card.position_action}
          </span>
        )}
        <span className="ml-auto text-xs text-gray-400">
          {card.time_horizon && <span>Horizon: <span className="text-cyan-300">{card.time_horizon}</span></span>}
          {card.time_horizon && card.price_target != null && <span className="text-gray-600 mx-2">·</span>}
          {card.price_target != null && <span>PT: <span className="text-emerald-300">{fmtPrice(card.price_target)}</span></span>}
        </span>
      </div>

      {/* Metric grid */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-2 mb-4">
        <Metric label="Current" value={fmtPrice(card.price_levels?.current)} />
        <Metric label="Entry" value={fmtPrice(card.price_levels?.entry)} accent="text-emerald-300" />
        <Metric label="Hard stop" value={fmtPrice(card.price_levels?.hard_stop)} accent="text-red-300" />
        <Metric label="Sizing" value={fmtWeight(card.portfolio_weight)} />
      </div>

      {/* Executive summary */}
      <div className="mb-4 p-3 bg-gray-800/60 border-l-2 border-cyan-700 rounded text-xs text-gray-300 leading-relaxed">
        <span className="text-cyan-400 font-bold">TL;DR </span>
        {card.executive_summary}
      </div>

      {/* Price levels bar */}
      {marks.length > 0 && (
        <div className="mb-4">
          <div className="text-[10px] uppercase tracking-widest text-gray-500 mb-2">Price levels</div>
          <PriceLevelBar marks={marks} />
        </div>
      )}

      {/* Tranches */}
      {hasTranches && (
        <div className="mb-4">
          <div className="text-[10px] uppercase tracking-widest text-gray-500 mb-2">
            Scale-in plan ({card.tranches!.length} tranche{card.tranches!.length === 1 ? '' : 's'})
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
            {card.tranches!.map((t) => (
              <div key={t.tranche_n} className="bg-gray-800/60 border border-gray-700 rounded p-3">
                <div className="text-[10px] text-gray-500 mb-1">Tranche {t.tranche_n}</div>
                <div className="text-sm text-gray-100 font-bold">{fmtZone(t.price_zone_low, t.price_zone_high)}</div>
                <div className="text-xs text-emerald-300 mt-0.5">{t.size_pct}% of position</div>
                {t.trigger && (
                  <div className="text-[10px] text-gray-400 mt-1.5 leading-relaxed">{t.trigger}</div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Catalysts + Risks */}
      {(hasCatalysts || hasRisks) && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 mb-4">
          {hasCatalysts && (
            <div className="bg-gray-800/40 border border-gray-700 rounded p-3">
              <div className="text-[10px] uppercase tracking-widest text-emerald-400 mb-2">Catalysts</div>
              <ul className="space-y-1.5 text-xs">
                {card.catalysts!.map((c, i) => (
                  <li key={i} className="flex items-start gap-2 text-gray-300">
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 mt-1.5 shrink-0" />
                    <span className="flex-1">
                      {c.label}
                      {c.date && <span className="text-gray-500 ml-1">— {c.date}</span>}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {hasRisks && (
            <div className="bg-gray-800/40 border border-gray-700 rounded p-3">
              <div className="text-[10px] uppercase tracking-widest text-red-400 mb-2">Risks</div>
              <ul className="space-y-1.5 text-xs">
                {card.risks!.map((r, i) => (
                  <li key={i} className="flex items-start gap-2 text-gray-300">
                    <span className={`w-1.5 h-1.5 rounded-full ${SEVERITY_DOT[r.severity ?? 'low'] ?? 'bg-gray-500'} mt-1.5 shrink-0`} />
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
            <div className="bg-gray-800/40 border border-gray-700 rounded p-3">
              <div className="text-[10px] uppercase tracking-widest text-red-400 mb-1">Stop loss</div>
              <div className="text-sm text-gray-100 font-bold">{fmtPrice(card.stop_loss.level)}</div>
              <div className="text-[10px] text-gray-400 mt-1">
                {card.stop_loss.kind && <span className="text-gray-300">{card.stop_loss.kind}</span>}
                {card.stop_loss.kind && card.stop_loss.anchor && <span className="text-gray-600"> · </span>}
                {card.stop_loss.anchor}
              </div>
            </div>
          )}
          {hasHedging && (
            <div className="bg-gray-800/40 border border-gray-700 rounded p-3">
              <div className="text-[10px] uppercase tracking-widest text-amber-400 mb-1">Hedging</div>
              <ul className="text-xs text-gray-300 space-y-1">
                {card.hedging!.map((h, i) => (
                  <li key={i}>
                    <span className="text-gray-100 font-bold">{h.instrument}</span>
                    {h.tenor_months != null && <span className="text-gray-400"> · {h.tenor_months}m</span>}
                    {h.otm_pct != null && <span className="text-gray-400"> · {fmtPct(h.otm_pct)} OTM</span>}
                    {h.notional_pct != null && <span className="text-gray-400"> · {fmtPct(h.notional_pct)} notional</span>}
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

function Metric({ label, value, accent }: { label: string; value: string; accent?: string }) {
  return (
    <div className="bg-gray-800/60 border border-gray-700 rounded p-2">
      <div className="text-[10px] uppercase tracking-wider text-gray-500">{label}</div>
      <div className={`text-base font-bold ${accent ?? 'text-gray-100'}`}>{value}</div>
    </div>
  )
}
