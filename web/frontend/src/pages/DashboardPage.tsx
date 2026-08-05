import { useCallback, useEffect, useState } from 'react'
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
import type { ProgressResponse, ReportSectionKey } from '../types'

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
  const { jobId } = useParams<{ jobId: string }>()
  const location = useLocation()
  const navigate = useNavigate()

  const locationState = location.state as {
    ticker?: string
    analysisDate?: string
    analysts?: string[]
  } | null

  const initAnalysts = locationState?.analysts ?? ['market', 'social', 'news', 'fundamentals']
  const initTicker = locationState?.ticker ?? 'UNKNOWN'
  const initDate = locationState?.analysisDate ?? ''

  const [seedPhase, setSeedPhase] = useState<'loading' | 'seeded' | 'error'>('loading')

  const [analysisState, dispatch, hydrate] = useAnalysisState(
    initAnalysts,
    initTicker,
    initDate,
    jobId ?? null,
  )

  const handleReconnect = useCallback(async () => {
    if (!jobId) return
    try {
      const res = await fetch(`${API_BASE}/api/analysis/${jobId}/progress`)
      if (!res.ok) return
      const data = (await res.json()) as ProgressResponse
      if (data.snapshot) hydrate(data.snapshot)
    } catch {
      // best-effort; SSE continues regardless
    }
  }, [jobId, hydrate])

  const { error: sseError, reconnecting } = useSSE(jobId ?? null, dispatch, {
    enabled: seedPhase === 'seeded',
    onReconnect: handleReconnect,
  })

  useEffect(() => {
    if (!jobId) {
      setSeedPhase('seeded')
      return
    }

    const controller = new AbortController()

    async function seed() {
      try {
        const res = await fetch(`${API_BASE}/api/analysis/${jobId}/progress`, {
          signal: controller.signal,
        })

        if (res.status === 404) {
          setSeedPhase(locationState ? 'seeded' : 'error')
          return
        }

        if (!res.ok) {
          setSeedPhase('seeded')
          return
        }

        const data = (await res.json()) as ProgressResponse
        if (data.snapshot) hydrate(data.snapshot)
        setSeedPhase('seeded')
      } catch (err) {
        if (err instanceof Error && err.name === 'AbortError') return
        setSeedPhase('seeded')
      }
    }

    seed()
    return () => controller.abort()
  }, [jobId]) // eslint-disable-line react-hooks/exhaustive-deps

  const [pinnedSection, setPinnedSection] = useState<ReportSectionKey | null>(null)

  const activeSection = pinnedSection ?? analysisState.activeReportSection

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

  if (seedPhase === 'loading') {
    return (
      <div
        className="flex h-full items-center justify-center"
        data-testid="seed-loading"
      >
        <Text color="secondary">Loading analysis…</Text>
      </div>
    )
  }

  if (seedPhase === 'error') {
    return (
      <div
        className="flex h-full flex-col items-center justify-center gap-4"
        data-testid="seed-error"
      >
        <Text color="secondary">Analysis not found.</Text>
        <Button
          label="Back to Setup"
          variant="secondary"
          onClick={() => navigate('/tradingagents')}
        />
      </div>
    )
  }

  const displayTicker = analysisState.ticker || initTicker
  const displayDate = analysisState.analysisDate || initDate

  return (
    <div className="relative h-full">
      {reconnecting && (
        <div className="absolute top-0 left-0 right-0 z-50" data-testid="reconnecting-banner">
          <Banner status="warning" title="Reconnecting to analysis stream…" />
        </div>
      )}

      {sseError && !reconnecting && (
        <div className="absolute top-0 left-0 right-0 z-50">
          <Banner status="warning" title={sseError} />
        </div>
      )}

      {analysisState.status === 'interrupted' && (
        <div className="absolute top-0 left-0 right-0 z-50" data-testid="interrupted-banner">
          <Banner
            status="warning"
            title="Analysis was interrupted before completing"
          />
        </div>
      )}

      <div className="grid grid-rows-[48px_1fr_40px] h-full bg-body overflow-hidden">
        <Section
          variant="section"
          padding={0}
          dividers={['bottom']}
          className="flex items-center justify-between px-4"
        >
          <div className="flex items-center gap-3">
            <Button
              label="New"
              variant="ghost"
              size="sm"
              onClick={handleNewAnalysis}
            />
            <Text size="sm" color="accent" weight="bold">TradingAgents</Text>
            <Text size="2xs" color="secondary">|</Text>
            <Heading level={5} maxLines={1}>{displayTicker}</Heading>
            {displayDate && (
              <Timestamp value={displayDate} format="date" size="2xs" color="secondary" />
            )}
          </div>

          <div className="flex items-center gap-3">
            {analysisState.status === 'running' && (
              <>
                <div className="inline-flex items-center gap-1.5" data-testid="analyzing-indicator">
                  <StatusDot variant="accent" isPulsing label="Analyzing" />
                  <Token label="ANALYZING" color="blue" />
                </div>
                <Button
                  label="Halt"
                  variant="destructive"
                  size="sm"
                  onClick={handleCancel}
                />
              </>
            )}

            {analysisState.status === 'interrupted' && (
              <div className="inline-flex items-center gap-1.5" data-testid="interrupted-indicator">
                <StatusDot variant="error" label="Interrupted" />
                <Token label="INTERRUPTED" color="red" />
              </div>
            )}

            {analysisState.status === 'error' && (
              <div className="inline-flex items-center gap-1.5" data-testid="error-indicator">
                <StatusDot variant="error" label="Error" />
                <Token label="ERROR" color="red" />
              </div>
            )}

            {analysisState.decision && (
              <Badge
                variant={decisionVariant(analysisState.decision)}
                label={analysisState.decision.toUpperCase()}
              />
            )}
          </div>
        </Section>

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

        <Footer stats={analysisState.stats} ticker={displayTicker} />
      </div>
    </div>
  )
}
