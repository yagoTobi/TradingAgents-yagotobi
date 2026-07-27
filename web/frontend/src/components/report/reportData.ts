import type { ResearchDebate, RiskDebate } from '../../types'

// ---- Backend-shape interfaces (mirrors router_reports.py response) --------

export interface DebateState {
  bull_history?: string
  bear_history?: string
  judge_decision?: string
  aggressive_history?: string
  conservative_history?: string
  neutral_history?: string
}

export interface RunMeta {
  run_started_at?: number
  run_completed_at?: number
  duration_seconds?: number
  llm_provider?: string
  deep_think_llm?: string
  quick_think_llm?: string
  analysts?: string[]
  research_depth?: number
  output_language?: string
  decision?: string
  decision_bucket?: string
  job_id?: string
  source?: string
  llm_calls?: number
  tool_calls?: number
  tokens_in?: number
  tokens_out?: number
  cost_usd?: number | null
  pretty_report_dir?: string | null
  price_target?: number | null
  horizon_raw?: string | null
  return_pct?: number | null
  alpha_vs_market?: number | null
  alpha_vs_sector?: number | null
  was_correct?: number | null
}

export interface SavedState {
  company_of_interest: string
  trade_date: string
  market_report?: string
  sentiment_report?: string
  news_report?: string
  fundamentals_report?: string
  investment_plan?: string
  trader_investment_decision?: string
  final_trade_decision?: string
  investment_debate_state?: DebateState
  risk_debate_state?: DebateState
  meta?: RunMeta
}

// ---- Section vocabulary --------------------------------------------------

export type SectionKind = 'markdown' | 'research-debate' | 'risk-debate'

export interface SectionItem {
  key: string
  label: string
  kind: SectionKind
  getter: (s: SavedState) => string | undefined
}

export interface TeamGroup {
  team: string
  items: SectionItem[]
}

// ---- Navigation constants ------------------------------------------------

const KNOWN_RATINGS = new Set(['Buy', 'Overweight', 'Hold', 'Underweight', 'Sell'])

export const TEAMS: TeamGroup[] = [
  {
    team: 'Analyst Team',
    items: [
      { key: 'market_report',       label: 'Market Analyst',       kind: 'markdown',        getter: (s) => s.market_report },
      { key: 'sentiment_report',    label: 'Social Analyst',       kind: 'markdown',        getter: (s) => s.sentiment_report },
      { key: 'news_report',         label: 'News Analyst',         kind: 'markdown',        getter: (s) => s.news_report },
      { key: 'fundamentals_report', label: 'Fundamentals Analyst', kind: 'markdown',        getter: (s) => s.fundamentals_report },
    ],
  },
  {
    team: 'Research Team',
    items: [
      {
        key: 'research_debate',
        label: 'Research Debate',
        kind: 'research-debate',
        getter: (s) =>
          s.investment_debate_state?.bull_history ||
          s.investment_debate_state?.bear_history ||
          s.investment_debate_state?.judge_decision ||
          s.investment_plan,
      },
    ],
  },
  {
    team: 'Trading Team',
    items: [
      { key: 'trader_investment_plan', label: 'Trader Plan', kind: 'markdown', getter: (s) => s.trader_investment_decision },
    ],
  },
  {
    team: 'Risk Management',
    items: [
      {
        key: 'risk_debate',
        label: 'Risk Debate',
        kind: 'risk-debate',
        getter: (s) =>
          s.risk_debate_state?.aggressive_history ||
          s.risk_debate_state?.conservative_history ||
          s.risk_debate_state?.neutral_history ||
          s.risk_debate_state?.judge_decision,
      },
    ],
  },
  {
    team: 'Portfolio Management',
    items: [
      { key: 'final_trade_decision', label: 'Portfolio Manager', kind: 'markdown', getter: (s) => s.final_trade_decision },
    ],
  },
]

// ---- Semantic helpers ----------------------------------------------------

export type RatingVariant = 'success' | 'warning' | 'error' | 'neutral'

const RATING_VARIANT_MAP: Record<string, RatingVariant> = {
  Buy: 'success',
  Overweight: 'success',
  Hold: 'warning',
  Underweight: 'warning',
  Sell: 'error',
}

export function ratingVariant(decision?: string | null): RatingVariant {
  if (!decision) return 'neutral'
  return RATING_VARIANT_MAP[decision] ?? 'neutral'
}

export function extractDecision(s: SavedState): string | null {
  if (s.meta?.decision) return s.meta.decision
  const text = s.final_trade_decision ?? s.risk_debate_state?.judge_decision ?? ''
  const match = text.match(/\*\*Rating\*\*:\s*([A-Za-z]+)/)
  if (!match) return null
  const word = match[1].charAt(0).toUpperCase() + match[1].slice(1).toLowerCase()
  return KNOWN_RATINGS.has(word) ? word : null
}

export function fmtDuration(seconds?: number): string {
  if (!seconds || seconds <= 0) return '—'
  const m = Math.floor(seconds / 60)
  const s = Math.floor(seconds % 60)
  return m > 0 ? `${m}m ${s}s` : `${s}s`
}

export function fmtTokens(n?: number): string {
  if (n == null) return '—'
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}k`
  return String(n)
}

export function fmtCost(n?: number | null): string {
  if (n == null || n <= 0) return '—'
  if (n >= 0.01) return `$${n.toFixed(2)}`
  return `$${n.toFixed(4)}`
}

export function buildResearchDebate(s: SavedState): ResearchDebate | null {
  const d = s.investment_debate_state
  const judge = d?.judge_decision || s.investment_plan || ''
  const bull = d?.bull_history || ''
  const bear = d?.bear_history || ''
  if (!bull && !bear && !judge) return null
  return {
    round: s.meta?.research_depth ?? 1,
    total_rounds: s.meta?.research_depth ?? 0,
    bull,
    bear,
    manager: judge || null,
    latest_speaker: judge ? 'manager' : bear ? 'bear' : 'bull',
    is_final: true,
  }
}

export function buildRiskDebate(s: SavedState): RiskDebate | null {
  const d = s.risk_debate_state
  const judge = d?.judge_decision || ''
  const agg = d?.aggressive_history || ''
  const con = d?.conservative_history || ''
  const neu = d?.neutral_history || ''
  if (!agg && !con && !neu && !judge) return null
  return {
    round: s.meta?.research_depth ?? 1,
    total_rounds: s.meta?.research_depth ?? 0,
    aggressive: agg,
    conservative: con,
    neutral: neu,
    judge: judge || null,
    latest_speaker: judge ? 'judge' : neu ? 'neutral' : con ? 'conservative' : 'aggressive',
    is_final: true,
  }
}
