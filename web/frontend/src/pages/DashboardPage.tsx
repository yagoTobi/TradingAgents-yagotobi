import { useEffect, useState } from 'react'
import { useParams, useLocation, useNavigate } from 'react-router-dom'
import DashboardLayout from '../components/layout/DashboardLayout'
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
    <div className="relative">
      {sseError && (
        <div className="fixed top-2 right-2 bg-warning/10 border border-warning/40 text-warning backdrop-blur text-xs px-3 py-1.5 rounded-md shadow-lg font-mono z-50 animate-slide-up-fade motion-reduce:animate-none">
          {sseError}
        </div>
      )}

      <DashboardLayout
        ticker={ticker}
        analysisDate={analysisDate}
        decision={analysisState.decision}
        status={analysisState.status}
        teams={analysisState.agentTeams}
        messages={analysisState.messages}
        sections={analysisState.reportSections}
        activeSection={activeSection}
        liveSection={analysisState.activeReportSection}
        streamDone={analysisState.streamDone}
        stats={analysisState.stats}
        researchDebate={analysisState.researchDebate}
        riskDebate={analysisState.riskDebate}
        onSelectSection={handleSelectSection}
        onNewAnalysis={handleNewAnalysis}
        onCancel={handleCancel}
      />
    </div>
  )
}
