import { useEffect, useState } from 'react'
import { useParams, useLocation, useNavigate } from 'react-router-dom'
import { Section } from '@astryxdesign/core/Section'
import { Heading } from '@astryxdesign/core/Heading'
import { Text } from '@astryxdesign/core/Text'
import { Timestamp } from '@astryxdesign/core/Timestamp'
import { Badge } from '@astryxdesign/core/Badge'
import { Banner } from '@astryxdesign/core/Banner'
import { Button } from '@astryxdesign/core/Button'
import { StatusDot } from '@astryxdesign/core/StatusDot'
import { Token } from '@astryxdesign/core/Token'
import AgentProgress from '../components/progress/AgentProgress'
import MessageFeed from '../components/messages/MessageFeed'
import AnalysisPanel from '../components/report/AnalysisPanel'
import Footer from '../components/layout/Footer'
import { useSSE } from '../hooks/useSSE'
import { useAnalysisState } from '../hooks/useAnalysisState'
import type { ReportSectionKey } from '../types'

const API_BASE = import.meta.env.VITE_API_BASE ?? ''

function decisionVariant(
  decision: string,
): 'neutral' | 'success' | 'warning' | 'error' {
  const d = decision.toLowerCase()
  if (d.includes('buy') || d.includes('overweight')) return 'success'
  if (d.includes('sell')) return 'error'
  if (d.includes('hold') || d.includes('underweight')) return 'warning'
  return 'neutral'
}

export default function DashboardPage() {
  // Row 1 — job ID route param (SSE data source)
  const { jobId } = useParams<{ jobId: string }>()
  const location = useLocation()
  const navigate = useNavigate()

  const state = location.state as {
    ticker?: string
    analysisDate?: string
    analysts?: string[]
  } | null

  // Rows 2-4 — location state: ticker, date, analysts
  const ticker = state?.ticker ?? 'UNKNOWN'
  const analysisDate = state?.analysisDate ?? ''
  const analysts = state?.analysts ?? ['market', 'social', 'news', 'fundamentals']

  const [analysisState, dispatch] = useAnalysisState(analysts, ticker, analysisDate, jobId ?? null)
  // Row 5 — SSE connection error (sseError)
  const { error: sseError } = useSSE(jobId ?? null, dispatch)

  // Row 8 — manual section pinning
  const [pinnedSection, setPinnedSection] = useState<ReportSectionKey | null>(null)

  // Row 6 — auto-follow live section
  const activeSection = pinnedSection ?? analysisState.activeReportSection

  // Row 7 — final decision auto-jump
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

  // Row 9 — cancel analysis confirm
  async function handleCancel() {
    if (!jobId) return
    if (!confirm('Halt this analysis? Reports already generated will be lost.')) return
    try {
      await fetch(`${API_BASE}/api/analysis/${jobId}/cancel`, { method: 'POST' })
    } catch {
      // ignore
    }
  }

  // Row 10 — new analysis confirm
  function handleNewAnalysis() {
    if (analysisState.status === 'running') {
      if (!confirm('An analysis is in progress. Leave anyway?')) return
    }
    navigate('/tradingagents')
  }

  return (
    <div className="relative h-full">
      {/* Row 5 — SSE connection error banner */}
      {sseError && (
        <div className="absolute top-0 left-0 right-0 z-50">
          <Banner status="warning" title={sseError} />
        </div>
      )}

      {/* Three-row layout: 48px header | flex-1 main | 40px footer */}
      <div className="grid grid-rows-[48px_1fr_40px] h-full bg-body overflow-hidden">

        {/* Row 11 — console header */}
        <Section
          variant="section"
          padding={0}
          dividers={['bottom']}
          className="flex items-center justify-between px-4"
        >
          {/* Left: back action, app label, ticker (row 2), date (row 3) */}
          <div className="flex items-center gap-3">
            {/* Row 10 — New Analysis button */}
            <Button
              label="New"
              variant="ghost"
              size="sm"
              onClick={handleNewAnalysis}
            />
            <Text type="code" size="sm" color="accent" weight="bold">TradingAgents</Text>
            <Text type="code" size="2xs" color="secondary">|</Text>
            {/* Row 2 — ticker heading */}
            <Heading level={5} maxLines={1}>{ticker}</Heading>
            {/* Row 3 — analysis date */}
            {analysisDate && (
              <Timestamp value={analysisDate} format="date" size="2xs" color="secondary" />
            )}
          </div>

          {/* Right: status indicators, actions, decision */}
          <div className="flex items-center gap-3">
            {/* Row 12 — running ANALYZING status */}
            {analysisState.status === 'running' && (
              <>
                <div className="inline-flex items-center gap-1.5" data-testid="analyzing-indicator">
                  <StatusDot variant="accent" isPulsing label="Analyzing" />
                  <Token label="ANALYZING" color="blue" />
                </div>
                {/* Row 13 — Halt button */}
                <Button
                  label="Halt"
                  variant="destructive"
                  size="sm"
                  onClick={handleCancel}
                />
              </>
            )}

            {/* Row 14 — error status */}
            {analysisState.status === 'error' && (
              <div className="inline-flex items-center gap-1.5" data-testid="error-indicator">
                <StatusDot variant="error" label="Error" />
                <Token label="ERROR" color="red" />
              </div>
            )}

            {/* Row 15 — decision badge */}
            {analysisState.decision && (
              <Badge
                variant={decisionVariant(analysisState.decision)}
                label={analysisState.decision.toUpperCase()}
              />
            )}
          </div>
        </Section>

        {/* Main content: agent rail (row 16) + right pane (rows 17–18) */}
        <div className="grid grid-cols-[280px_1fr] overflow-hidden">
          {/* Row 16 — agent progress left rail */}
          <AgentProgress teams={analysisState.agentTeams} />

          {/* Right pane: feed + analysis panel */}
          <div className="grid grid-rows-[35%_65%] overflow-hidden">
            {/* Row 17 — message feed (rows 22–25 covered in MessageFeed component) */}
            <MessageFeed messages={analysisState.messages} />

            {/* Row 18 — analysis panel (rows 26–33 covered in AnalysisPanel component) */}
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

        {/* Row 19 — stats footer (MetadataList) */}
        <Footer stats={analysisState.stats} ticker={ticker} />
      </div>
    </div>
  )
}
