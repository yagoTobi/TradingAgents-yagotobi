import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { History } from 'lucide-react'
import { ratingStyle } from '../../lib/ratings'

const API_BASE = import.meta.env.VITE_API_BASE ?? ''

interface ReportItem {
  run_id: string
  ticker: string
  trade_date: string
  modified_at: number
  decision?: string | null
  decision_bucket?: string | null
  llm_provider?: string | null
  deep_think_llm?: string | null
  duration_seconds?: number | null
  return_pct?: number | null
  was_correct?: number | null
  cost_usd?: number | null
  status?: string
}

function fmtCost(n?: number | null): string | null {
  if (n == null || n <= 0) return null
  if (n >= 0.01) return `$${n.toFixed(2)}`
  return `$${n.toFixed(4)}`
}

function formatRelative(ts: number): string {
  const diff = Date.now() / 1000 - ts
  if (diff < 60) return 'just now'
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`
  if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`
  return `${Math.floor(diff / 86400)}d ago`
}

export default function RecentReports() {
  const navigate = useNavigate()
  const [reports, setReports] = useState<ReportItem[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    fetch(`${API_BASE}/api/reports`)
      .then((r) => r.json())
      .then((d) => setReports(d.reports ?? []))
      .catch(() => setReports([]))
      .finally(() => setLoading(false))
  }, [])

  if (loading) return null
  if (reports.length === 0) return null

  return (
    <div className="mt-6 bg-surface border border-border-neutral rounded-lg p-4">
      <div className="flex items-center justify-between mb-3">
        <div className="inline-flex items-center gap-1.5 text-xs font-bold text-muted uppercase tracking-wider">
          <History size={14} className="shrink-0" />
          Recent Analyses
        </div>
        <div className="text-xs text-muted font-mono">{reports.length} on disk</div>
      </div>
      <div className="max-h-64 overflow-y-auto">
        {reports.slice(0, 20).map((r) => {
          const decision = r.decision ?? null
          const isRunning = r.status === 'running'
          const returnPct = r.return_pct
          return (
            <button
              key={r.run_id ?? `${r.ticker}-${r.trade_date}`}
              onClick={() => navigate(`/tradingagents/report/${r.ticker}/${r.trade_date}`)}
              className="w-full flex items-center justify-between py-2 px-2 rounded hover:bg-fg/5 text-left transition-colors border-b border-border-neutral/60 last:border-0"
            >
              <div className="flex items-center gap-3 min-w-0">
                <span className="font-mono text-fg font-bold text-sm w-16">{r.ticker}</span>
                <span className="font-mono text-muted text-xs">{r.trade_date}</span>
                {isRunning ? (
                  <span className="text-[10px] font-bold px-1.5 py-0.5 rounded font-mono bg-info/15 text-info border border-info/30 animate-pulse motion-reduce:animate-none">
                    RUNNING
                  </span>
                ) : decision ? (
                  <span className={`text-[10px] font-bold px-1.5 py-0.5 rounded font-mono ${ratingStyle(decision)}`}>
                    {decision.toUpperCase()}
                  </span>
                ) : null}
                {returnPct != null && (
                  <span
                    className={`text-[10px] font-mono px-1.5 py-0.5 rounded ${
                      returnPct >= 0 ? 'text-positive' : 'text-negative'
                    }`}
                    title={`Realized return ${r.was_correct === 1 ? '✓' : r.was_correct === 0 ? '✗' : ''}`}
                  >
                    {returnPct >= 0 ? '+' : ''}{returnPct.toFixed(1)}%
                  </span>
                )}
                {fmtCost(r.cost_usd) && (
                  <span className="text-[10px] font-mono text-positive" title="Session LLM cost">
                    {fmtCost(r.cost_usd)}
                  </span>
                )}
                {r.llm_provider && (
                  <span className="text-[10px] text-muted font-mono truncate">
                    {r.llm_provider}
                    {r.deep_think_llm ? ` · ${r.deep_think_llm}` : ''}
                  </span>
                )}
              </div>
              <span className="text-xs text-muted font-mono shrink-0">{formatRelative(r.modified_at)}</span>
            </button>
          )
        })}
      </div>
    </div>
  )
}
