import { ArrowLeft, Square, XCircle } from 'lucide-react'
import type { Stats, TeamGroup, MessageEntry, ReportSectionKey, ReportSection, ResearchDebate, RiskDebate } from '../../types'
import { ratingStyle } from '../../lib/ratings'
import AgentProgress from '../progress/AgentProgress'
import MessageFeed from '../messages/MessageFeed'
import AnalysisPanel from '../report/AnalysisPanel'
import Footer from './Footer'

interface Props {
  ticker: string
  analysisDate: string
  decision: string | null
  status: string
  teams: TeamGroup[]
  messages: MessageEntry[]
  sections: Map<ReportSectionKey, ReportSection>
  activeSection: ReportSectionKey | null
  liveSection: ReportSectionKey | null
  streamDone: boolean
  stats: Stats
  researchDebate: ResearchDebate | null
  riskDebate: RiskDebate | null
  onSelectSection: (key: ReportSectionKey) => void
  onNewAnalysis: () => void
  onCancel: () => void
}

export default function DashboardLayout({
  ticker, analysisDate, decision, status,
  teams, messages, sections, activeSection, liveSection, streamDone, stats,
  researchDebate, riskDebate,
  onSelectSection, onNewAnalysis, onCancel,
}: Props) {
  return (
    <div className="grid grid-rows-[48px_1fr_40px] h-full bg-bg overflow-hidden">
      {/* Header */}
      <div className="flex items-center justify-between px-4 border-b border-border-neutral bg-surface">
        <div className="flex items-center gap-3">
          <button
            onClick={onNewAnalysis}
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
          {status === 'running' && (
            <>
              <span className="inline-flex items-center gap-1.5 text-xs text-info font-mono">
                <span className="w-1.5 h-1.5 rounded-full bg-info animate-pulse motion-reduce:animate-none" />
                ANALYZING
              </span>
              <button
                onClick={onCancel}
                className="inline-flex items-center gap-1.5 text-xs font-mono text-negative px-2 py-1 border border-negative/40 rounded hover:bg-negative/10 transition-colors"
              >
                <Square size={12} className="shrink-0 fill-current" />
                Halt
              </button>
            </>
          )}
          {status === 'error' && (
            <span className="inline-flex items-center gap-1.5 text-xs text-negative font-mono">
              <XCircle size={14} className="shrink-0" />
              ERROR
            </span>
          )}
          {decision && (
            <span className={`text-xs font-bold px-3 py-1 rounded font-mono ${ratingStyle(decision)}`}>
              {decision.toUpperCase()}
            </span>
          )}
        </div>
      </div>

      {/* Main content */}
      <div className="grid grid-cols-[280px_1fr] overflow-hidden">
        <AgentProgress teams={teams} />
        <div className="grid grid-rows-[35%_65%] overflow-hidden">
          <MessageFeed messages={messages} />
          <AnalysisPanel
            sections={sections}
            activeSection={activeSection}
            liveSection={liveSection}
            streamDone={streamDone}
            researchDebate={researchDebate}
            riskDebate={riskDebate}
            onSelectSection={onSelectSection}
          />
        </div>
      </div>

      {/* Footer */}
      <Footer stats={stats} ticker={ticker} />
    </div>
  )
}
