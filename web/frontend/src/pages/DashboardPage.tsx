import { useEffect, useState } from 'react'
import { useParams, useLocation, useNavigate } from 'react-router-dom'
import { ArrowLeft, Square, XCircle } from 'lucide-react'
import { ratingStyle } from '../lib/ratings'
import AgentProgress from '../components/progress/AgentProgress'
import MessageFeed from '../components/messages/MessageFeed'
import AnalysisPanel from '../components/report/AnalysisPanel'
import Footer from '../components/layout/Footer'
import { useSSE } from '../hooks/useSSE'
import { useAnalysisState } from '../hooks/useAnalysisState'
import type { ReportSectionKey } from '../types'

const API_BASE = import.meta.env.VITE_API_BASE ?? ''

export default function DashboardPage() {
  const { jobId } = useParams<{ jobId: string }>()
  const location = useLocation()
  const navigate = useNavigate()

  const state = location.state as {
    ticker?: string
    analysisDate?: string
    analysts?: string[]
  } | null

  const ticker = state?.ticker ?? 'UNKNOWN'
  const analysisDate = state?.analysisDate ?? ''
  const analysts = state?.analysts ?? ['market', 'social', 'news', 'fundamentals']

  const [analysisState, dispatch] = useAnalysisState(analysts, ticker, analysisDate, jobId ?? null)
  const { error: sseError } = useSSE(jobId ?? null, dispatch)

  // User's explicitly selected tab. When null, follow the live section.
  const [pinnedSection, setPinnedSection] = useState<ReportSectionKey | null>(null)

  // Auto-follow live section while running, unless user has pinned a tab
  const activeSection = pinnedSection ?? analysisState.activeReportSection

  // Once stream ends, jump to final_trade_decision if available
  useEffect(() => {
    if (analysisState.streamDone && pinnedSection === null) {
      if (analysisState.reportSections.has('final_trade_decision')) {
        setPinnedSection('final_trade_decision')
      }
    }
  }, [analysisState.streamDone, analysisState.reportSections, pinnedSection])

  function handleSelectSection(key: ReportSectionKey) {
    setPinnedSection(key)
  }

  async function handleCancel() {
    if (!jobId) return
    if (!confirm('Halt this analysis? Reports already generated will be lost.')) return
    try {
      await fetch(`${API_BASE}/api/analysis/${jobId}/cancel`, { method: 'POST' })
    } catch {
      // ignore
    }
  }

  function handleNewAnalysis() {
    if (analysisState.status === 'running') {
      if (!confirm('An analysis is in progress. Leave anyway?')) return
    }
    navigate('/tradingagents')
  }

  return (
    <div className="relative h-full">
      {sseError && (
        <div className="fixed top-2 right-2 bg-warning/10 border border-warning/40 text-warning backdrop-blur text-xs px-3 py-1.5 rounded-md shadow-lg font-mono z-50 animate-slide-up-fade motion-reduce:animate-none">
          {sseError}
        </div>
      )}

      <div className="grid grid-rows-[48px_1fr_40px] h-full bg-bg overflow-hidden">
        <div className="flex items-center justify-between px-4 border-b border-border-neutral bg-surface">
          <div className="flex items-center gap-3">
            <button
              onClick={handleNewAnalysis}
              className="inline-flex items-center gap-1.5 text-xs font-mono text-muted hover:text-fg px-2 py-1 border border-border-neutral rounded hover:border-accent/50 transition-colors"
              title="Start a new analysis"
            >
              <ArrowLeft size={14} className="shrink-0" />
              New
            </button>
            <span className="text-accent font-bold font-mono text-sm">TradingAgents</span>
            <span className="text-muted">|</span>
            <span className="font-mono text-fg font-bold">{ticker}</span>
            <span className="text-muted text-sm">{analysisDate}</span>
          </div>
          <div className="flex items-center gap-3">
            {analysisState.status === 'running' && (
              <>
                <span className="inline-flex items-center gap-1.5 text-xs text-info font-mono">
                  <span className="w-1.5 h-1.5 rounded-full bg-info animate-pulse motion-reduce:animate-none" />
                  ANALYZING
                </span>
                <button
                  onClick={handleCancel}
                  className="inline-flex items-center gap-1.5 text-xs font-mono text-negative px-2 py-1 border border-negative/40 rounded hover:bg-negative/10 transition-colors"
                >
                  <Square size={12} className="shrink-0 fill-current" />
                  Halt
                </button>
              </>
            )}
            {analysisState.status === 'error' && (
              <span className="inline-flex items-center gap-1.5 text-xs text-negative font-mono">
                <XCircle size={14} className="shrink-0" />
                ERROR
              </span>
            )}
            {analysisState.decision && (
              <span className={`text-xs font-bold px-3 py-1 rounded font-mono ${ratingStyle(analysisState.decision)}`}>
                {analysisState.decision.toUpperCase()}
              </span>
            )}
          </div>
        </div>

        <div className="grid grid-cols-[280px_1fr] overflow-hidden">
          <AgentProgress teams={analysisState.agentTeams} />
          <div className="grid grid-rows-[35%_65%] overflow-hidden">
            <MessageFeed messages={analysisState.messages} />
            <AnalysisPanel
              sections={analysisState.reportSections}
              activeSection={activeSection}
              liveSection={analysisState.activeReportSection}
              streamDone={analysisState.streamDone}
              researchDebate={analysisState.researchDebate}
              riskDebate={analysisState.riskDebate}
              onSelectSection={handleSelectSection}
            />
          </div>
        </div>

        <Footer stats={analysisState.stats} ticker={ticker} />
      </div>
    </div>
  )
}
