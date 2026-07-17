import type { Stats, TeamGroup, MessageEntry, ReportSectionKey, ReportSection, ResearchDebate, RiskDebate } from '../../types'
import AgentProgress from '../progress/AgentProgress'
import MessageFeed from '../messages/MessageFeed'
import AnalysisPanel from '../report/AnalysisPanel'
import Footer from './Footer'

const DECISION_COLORS: Record<string, string> = {
  Buy:         'bg-green-800 text-green-200 border border-green-600',
  Overweight:  'bg-emerald-800 text-emerald-200 border border-emerald-600',
  Hold:        'bg-yellow-800 text-yellow-200 border border-yellow-600',
  Underweight: 'bg-orange-800 text-orange-200 border border-orange-600',
  Sell:        'bg-red-800 text-red-200 border border-red-600',
}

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
  const decisionColor = decision ? (DECISION_COLORS[decision] ?? 'bg-gray-700 text-gray-200') : null

  return (
    <div className="grid grid-rows-[48px_1fr_40px] h-full bg-gray-950 overflow-hidden">
      {/* Header */}
      <div className="flex items-center justify-between px-4 border-b border-neutral-200 dark:border-neutral-700 bg-white dark:bg-neutral-900">
        <div className="flex items-center gap-3">
          <button
            onClick={onNewAnalysis}
            className="text-xs font-mono text-muted hover:text-fg px-2 py-1 border border-neutral-200 dark:border-neutral-700 rounded hover:border-neutral-400 transition-colors"
            title="Start a new analysis"
          >
            ← New
          </button>
          <span className="text-accent font-bold font-mono text-sm">TradingAgents</span>
          <span className="text-muted">|</span>
          <span className="font-mono text-fg font-bold">{ticker}</span>
          <span className="text-muted text-sm">{analysisDate}</span>
        </div>
        <div className="flex items-center gap-3">
          {status === 'running' && (
            <>
              <span className="text-xs text-blue-400 animate-pulse font-mono">● ANALYZING</span>
              <button
                onClick={onCancel}
                className="text-xs font-mono text-red-400 hover:text-red-300 px-2 py-1 border border-red-200 dark:border-red-800 rounded hover:bg-red-50 dark:hover:bg-red-950 transition-colors"
              >
                ■ Halt
              </button>
            </>
          )}
          {status === 'error' && (
            <span className="text-xs text-red-400 font-mono">✗ ERROR</span>
          )}
          {decision && decisionColor && (
            <span className={`text-xs font-bold px-3 py-1 rounded font-mono ${decisionColor}`}>
              {decision.toUpperCase()}
            </span>
          )}
        </div>
      </div>

      {/* Main content */}
      <div className="grid grid-cols-[280px_1fr] overflow-hidden">
        {/* Left: agent progress */}
        <AgentProgress teams={teams} />

        {/* Right: messages + report */}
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
