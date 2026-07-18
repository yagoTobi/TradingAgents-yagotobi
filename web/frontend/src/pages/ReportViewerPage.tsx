import { useEffect, useMemo, useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { ArrowLeft, LoaderCircle, Timer } from 'lucide-react'
import MarkdownRenderer from '../components/common/MarkdownRenderer'
import DebateView from '../components/report/DebateView'
import RecommendationCard, { type RecommendationCardData } from '../components/report/RecommendationCard'
import PoweredByBadge from '../components/common/PoweredByBadge'
import { ratingStyle, RATING_STYLES } from '../lib/ratings'
import type { ResearchDebate, RiskDebate } from '../types'

const API_BASE = import.meta.env.VITE_API_BASE ?? ''

interface DebateState {
  bull_history?: string
  bear_history?: string
  judge_decision?: string
  aggressive_history?: string
  conservative_history?: string
  neutral_history?: string
}

interface RunMeta {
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
  // From DB summary
  price_target?: number | null
  horizon_raw?: string | null
  return_pct?: number | null
  alpha_vs_market?: number | null
  alpha_vs_sector?: number | null
  was_correct?: number | null
}

interface SavedState {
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

type SectionKind = 'markdown' | 'research-debate' | 'risk-debate'

interface SectionItem {
  key: string
  label: string
  kind: SectionKind
  getter: (s: SavedState) => string | undefined
}

interface TeamGroup {
  team: string
  items: SectionItem[]
}

// "presence" string: any non-empty value flips the section into the sidebar.
// For debate sections, we collapse the multiple speakers into one entry.
const TEAMS: TeamGroup[] = [
  {
    team: 'Analyst Team',
    items: [
      { key: 'market_report',       label: 'Market Analyst',       kind: 'markdown', getter: (s) => s.market_report },
      { key: 'sentiment_report',    label: 'Social Analyst',       kind: 'markdown', getter: (s) => s.sentiment_report },
      { key: 'news_report',         label: 'News Analyst',         kind: 'markdown', getter: (s) => s.news_report },
      { key: 'fundamentals_report', label: 'Fundamentals Analyst', kind: 'markdown', getter: (s) => s.fundamentals_report },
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

function extractDecision(s: SavedState): string | null {
  if (s.meta?.decision) return s.meta.decision
  const text = s.final_trade_decision ?? s.risk_debate_state?.judge_decision ?? ''
  const match = text.match(/\*\*Rating\*\*:\s*([A-Za-z]+)/)
  if (!match) return null
  const word = match[1].charAt(0).toUpperCase() + match[1].slice(1).toLowerCase()
  return RATING_STYLES[word] ? word : null
}

function fmtDuration(seconds?: number): string {
  if (!seconds || seconds <= 0) return '—'
  const m = Math.floor(seconds / 60)
  const s = Math.floor(seconds % 60)
  return m > 0 ? `${m}m ${s}s` : `${s}s`
}

function fmtTokens(n?: number): string {
  if (n == null) return '—'
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}k`
  return String(n)
}

function fmtCost(n?: number | null): string {
  if (n == null || n <= 0) return '—'
  if (n >= 0.01) return `$${n.toFixed(2)}`
  return `$${n.toFixed(4)}`
}

function buildResearchDebate(s: SavedState): ResearchDebate | null {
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

function buildRiskDebate(s: SavedState): RiskDebate | null {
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

function fmtTime(unix?: number): string {
  if (!unix) return '—'
  const d = new Date(unix * 1000)
  return d.toLocaleString(undefined, {
    year: 'numeric', month: 'short', day: '2-digit',
    hour: '2-digit', minute: '2-digit',
  })
}

export default function ReportViewerPage() {
  const { ticker, tradeDate } = useParams<{ ticker: string; tradeDate: string }>()
  const navigate = useNavigate()
  const [state, setState] = useState<SavedState | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [activeKey, setActiveKey] = useState<string | null>(null)
  const [card, setCard] = useState<RecommendationCardData | null>(null)

  useEffect(() => {
    if (!ticker || !tradeDate) return
    fetch(`${API_BASE}/api/reports/by-key/${ticker}/${tradeDate}`)
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`)
        return r.json()
      })
      .then((d) => {
        const runId = d.run_id as string | undefined
        if (runId) {
          fetch(`${API_BASE}/api/reports/${runId}/card`)
            .then((r) => (r.ok ? r.json() : null))
            .then((c) => setCard(c))
            .catch(() => setCard(null))
        }
        // Merge DB summary into state.meta so the viewer's metadata strip
        // works for both fresh runs (meta in JSON) and backfilled runs
        // (meta only in DB summary).
        const stateData = d.state as SavedState | null
        if (stateData) {
          const summary = d.summary ?? {}
          stateData.meta = {
            ...summary,
            ...(stateData.meta ?? {}),
            // DB-derived fields take precedence for stale meta blocks.
            decision: stateData.meta?.decision ?? summary.decision,
            llm_provider: stateData.meta?.llm_provider ?? summary.llm_provider,
            deep_think_llm: stateData.meta?.deep_think_llm ?? summary.deep_think_llm,
            quick_think_llm: stateData.meta?.quick_think_llm ?? summary.quick_think_llm,
            duration_seconds: stateData.meta?.duration_seconds ?? summary.duration_seconds,
            run_completed_at: stateData.meta?.run_completed_at ?? summary.completed_at,
            run_started_at: stateData.meta?.run_started_at ?? summary.started_at,
            llm_calls: stateData.meta?.llm_calls ?? summary.llm_calls,
            tool_calls: stateData.meta?.tool_calls ?? summary.tool_calls,
            tokens_in: stateData.meta?.tokens_in ?? summary.tokens_in,
            tokens_out: stateData.meta?.tokens_out ?? summary.tokens_out,
            cost_usd: stateData.meta?.cost_usd ?? summary.cost_usd,
            // DB-only fields
            price_target: summary.price_target,
            horizon_raw: summary.horizon_raw,
            return_pct: summary.return_pct,
            alpha_vs_market: summary.alpha_vs_market,
            alpha_vs_sector: summary.alpha_vs_sector,
            was_correct: summary.was_correct,
          }
        }
        setState(stateData)
      })
      .catch((e) => setError(e instanceof Error ? e.message : 'Load failed'))
  }, [ticker, tradeDate])

  const populatedTeams = useMemo(() => {
    if (!state) return []
    return TEAMS
      .map((g) => ({ ...g, items: g.items.filter((i) => i.getter(state) && i.getter(state)!.trim()) }))
      .filter((g) => g.items.length > 0)
  }, [state])

  // Default-select the Portfolio Manager decision when state arrives.
  useEffect(() => {
    if (state && activeKey === null) {
      const flatItems = populatedTeams.flatMap((g) => g.items)
      const pm = flatItems.find((i) => i.key === 'final_trade_decision')
      setActiveKey(pm?.key ?? flatItems[0]?.key ?? null)
    }
  }, [state, populatedTeams, activeKey])

  if (error) {
    return (
      <div className="min-h-screen bg-bg flex items-center justify-center p-4">
        <div className="bg-negative/10 border border-negative/40 text-negative p-4 rounded font-mono text-sm">
          Failed to load report: {error}
        </div>
      </div>
    )
  }

  if (!state) {
    return (
      <div className="min-h-screen bg-bg flex items-center justify-center gap-2 text-muted font-mono text-sm">
        <LoaderCircle size={14} className="animate-spin motion-reduce:animate-none" />
        Loading report...
      </div>
    )
  }

  const flatItems = populatedTeams.flatMap((g) => g.items)
  const active = flatItems.find((i) => i.key === activeKey) ?? flatItems[0]
  const activeContent = active?.getter(state) ?? ''
  const decision = extractDecision(state)
  const meta = state.meta ?? {}
  const isBackfilled = meta.source === 'backfill'

  return (
    <div className="grid grid-rows-[48px_36px_1fr_28px] h-full bg-bg overflow-hidden">
      {/* Header */}
      <div className="flex items-center justify-between px-4 border-b border-border-neutral bg-surface">
        <div className="flex items-center gap-3">
          <button
            onClick={() => navigate('/tradingagents')}
            className="inline-flex items-center gap-1.5 text-xs font-mono text-muted hover:text-fg px-2 py-1 border border-border-neutral rounded hover:border-accent/50 transition-colors"
          >
            <ArrowLeft size={14} className="shrink-0" />
            Back
          </button>
          <span className="text-accent font-bold font-mono text-sm">TradingAgents</span>
          <span className="text-muted">|</span>
          <span className="font-mono text-fg font-bold">{state.company_of_interest}</span>
          <span className="text-muted text-sm">{state.trade_date}</span>
          <span className="text-xs text-muted font-mono ml-2">(saved)</span>
          {isBackfilled && (
            <span
              className="text-[10px] text-warning font-mono ml-1 border border-warning/40 px-1.5 py-0.5 rounded"
              title="Reconstructed from per-section markdown; metadata limited"
            >
              backfilled
            </span>
          )}
        </div>
        <div className="flex items-center gap-3">
          <PoweredByBadge variant="chip" />
          {decision && (
            <span className={`text-xs font-bold px-3 py-1 rounded font-mono ${ratingStyle(decision)}`}>
              {decision.toUpperCase()}
            </span>
          )}
        </div>
      </div>

      {/* Metadata strip */}
      <div className="flex items-center px-3 border-b border-border-neutral bg-surface text-[11px] font-mono text-muted overflow-x-auto whitespace-nowrap">
        {meta.price_target != null && (
          <>
            <span className="mr-1">Target:</span>
            <span className="text-positive mr-3">${meta.price_target}</span>
          </>
        )}
        {meta.horizon_raw && (
          <>
            <span className="mr-1">Horizon:</span>
            <span className="text-info mr-3">{meta.horizon_raw}</span>
          </>
        )}
        {(meta.price_target != null || meta.horizon_raw) && (
          <span className="text-muted/50 mr-3">|</span>
        )}
        {meta.return_pct != null && (
          <>
            <span className="mr-1">Realized:</span>
            <span className={meta.return_pct >= 0 ? 'text-positive mr-3' : 'text-negative mr-3'}>
              {meta.return_pct >= 0 ? '+' : ''}{meta.return_pct.toFixed(2)}%
            </span>
            {meta.alpha_vs_market != null && (
              <>
                <span className="mr-1">α(SPY):</span>
                <span className={meta.alpha_vs_market >= 0 ? 'text-positive mr-3' : 'text-negative mr-3'}>
                  {meta.alpha_vs_market >= 0 ? '+' : ''}{meta.alpha_vs_market.toFixed(2)}%
                </span>
              </>
            )}
            <span className="text-muted/50 mr-3">|</span>
          </>
        )}
        <span className="mr-1">Provider:</span>
        <span className="text-fg mr-3">{meta.llm_provider ?? '—'}</span>
        <span className="mr-1">Deep:</span>
        <span className="text-fg mr-3">{meta.deep_think_llm ?? '—'}</span>
        <span className="mr-1">Quick:</span>
        <span className="text-fg mr-3">{meta.quick_think_llm ?? '—'}</span>
        <span className="text-muted/50 mr-3">|</span>
        <Timer size={11} className="shrink-0 mr-1 text-warning" />
        <span className="text-warning mr-3">{fmtDuration(meta.duration_seconds)}</span>
        <span className="mr-1">Completed:</span>
        <span className="text-fg mr-3">{fmtTime(meta.run_completed_at)}</span>
        <span className="text-muted/50 mr-3">|</span>
        <span className="mr-1">LLM:</span>
        <span className="text-fg mr-3">{meta.llm_calls ?? '—'}</span>
        <span className="mr-1">Tools:</span>
        <span className="text-fg mr-3">{meta.tool_calls ?? '—'}</span>
        <span className="mr-1">Tokens:</span>
        <span className="text-positive mr-1">{fmtTokens(meta.tokens_in)}↑</span>
        <span className="text-info mr-3">{fmtTokens(meta.tokens_out)}↓</span>
        <span className="mr-1">Cost:</span>
        <span className="text-positive">{fmtCost(meta.cost_usd)}</span>
      </div>

      {/* Body */}
      <div className="grid grid-cols-[280px_1fr] overflow-hidden">
        {/* Team-grouped sidebar */}
        <div className="border-r border-border-neutral bg-surface overflow-y-auto p-2">
          <div className="text-xs font-bold text-info uppercase tracking-wider px-2 pt-1 pb-2">
            Agent Reports
          </div>
          {populatedTeams.map((g) => (
            <div key={g.team} className="mb-3">
              <div className="text-[10px] text-muted uppercase tracking-widest px-2 py-1 border-b border-border-neutral">
                {g.team}
              </div>
              {g.items.map((item) => {
                const isActive = activeKey === item.key
                const isFinal = item.key === 'final_trade_decision'
                return (
                  <button
                    key={item.key}
                    onClick={() => setActiveKey(item.key)}
                    className={`w-full text-left px-2 py-1.5 text-xs rounded-md transition-colors flex items-center justify-between border-l-2 ${
                      isActive
                        ? 'bg-accent/10 text-accent border-accent font-medium'
                        : 'text-fg/80 border-transparent hover:bg-fg/5'
                    }`}
                  >
                    <span className="truncate">{item.label}</span>
                    {isFinal && decision && (
                      <span className={`text-[9px] px-1.5 py-0.5 rounded ml-1 ${ratingStyle(decision)}`}>
                        {decision.toUpperCase()}
                      </span>
                    )}
                  </button>
                )
              })}
            </div>
          ))}
          {populatedTeams.length === 0 && (
            <div className="text-muted text-xs font-mono px-2 py-4">
              No agent outputs found in this run.
            </div>
          )}
        </div>

        {/* Content */}
        <div className="overflow-hidden flex flex-col">
          {active && (
            <div className="mb-3 pb-2 border-b border-border-neutral px-6 pt-6 shrink-0">
              <div className="text-[10px] uppercase tracking-widest text-muted font-mono">
                {populatedTeams.find((g) => g.items.some((i) => i.key === active.key))?.team}
              </div>
              <div className="text-sm font-semibold text-fg">
                {active.label}
              </div>
            </div>
          )}
          <div className="flex-1 min-h-0 overflow-hidden">
            <div key={active?.key ?? 'none'} className="h-full animate-fade-in motion-reduce:animate-none">
              {active?.kind === 'research-debate' ? (
                <DebateView team="research" debate={buildResearchDebate(state)} streamDone />
              ) : active?.kind === 'risk-debate' ? (
                <DebateView team="risk" debate={buildRiskDebate(state)} streamDone />
              ) : activeContent ? (
                <div className="overflow-y-auto h-full p-6 pt-0">
                  {active?.key === 'final_trade_decision' && card && (
                    <RecommendationCard card={card} />
                  )}
                  <MarkdownRenderer content={activeContent} />
                </div>
              ) : (
                <div className="text-muted text-sm font-mono p-6">No content for this section</div>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Footer */}
      <div className="flex items-center px-3 border-t border-border-neutral bg-surface text-[10px] font-mono text-muted">
        <span className="text-accent mr-2">TradingAgents</span>
        <span className="text-muted/50 mr-2">|</span>
        <span>Saved analysis · {state.company_of_interest} · {state.trade_date}</span>
        {meta.job_id && (
          <>
            <span className="text-muted/50 mx-2">|</span>
            <span title="Web job ID">job: {meta.job_id.slice(0, 8)}</span>
          </>
        )}
      </div>
    </div>
  )
}
