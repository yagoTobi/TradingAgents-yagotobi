import { useEffect, useMemo, useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { ArrowLeft } from 'lucide-react'
import { Section } from '@astryxdesign/core/Section'
import { Banner } from '@astryxdesign/core/Banner'
import { Spinner } from '@astryxdesign/core/Spinner'
import { Button } from '@astryxdesign/core/Button'
import { Heading } from '@astryxdesign/core/Heading'
import { Timestamp } from '@astryxdesign/core/Timestamp'
import { Badge } from '@astryxdesign/core/Badge'
import { Text } from '@astryxdesign/core/Text'
import { Tooltip } from '@astryxdesign/core/Tooltip'
import { MetadataList, MetadataListItem } from '@astryxdesign/core/MetadataList'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import MarkdownRenderer from '../components/common/MarkdownRenderer'
import DebateView from '../components/report/DebateView'
import RecommendationCard, { type RecommendationCardData } from '../components/report/RecommendationCard'
import PoweredByBadge from '../components/common/PoweredByBadge'
import ReportOutlinePanel from '../components/report/ReportOutlinePanel'
import ReportMetaStrip from '../components/report/ReportMetaStrip'
import {
  TEAMS, extractDecision, buildResearchDebate, buildRiskDebate, ratingVariant,
  type SavedState,
} from '../components/report/reportData'

const API_BASE = import.meta.env.VITE_API_BASE ?? ''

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
        // Merge DB summary into state.meta so the metadata strip works for
        // both fresh runs (meta in JSON) and backfilled runs (meta in DB only).
        const stateData = d.state as SavedState | null
        if (stateData) {
          const summary = d.summary ?? {}
          stateData.meta = {
            ...summary,
            ...(stateData.meta ?? {}),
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

  useEffect(() => {
    if (state && activeKey === null) {
      const flatItems = populatedTeams.flatMap((g) => g.items)
      const pm = flatItems.find((i) => i.key === 'final_trade_decision')
      setActiveKey(pm?.key ?? flatItems[0]?.key ?? null)
    }
  }, [state, populatedTeams, activeKey])

  if (error) {
    return (
      <div className="min-h-screen flex items-center justify-center p-8">
        <Banner status="error" title={`Failed to load report: ${error}`} />
      </div>
    )
  }

  if (!state) {
    return (
      <div className="min-h-screen flex items-center justify-center gap-2">
        <Spinner />
        <Text type="code" size="sm" color="secondary">Loading report…</Text>
      </div>
    )
  }

  const flatItems = populatedTeams.flatMap((g) => g.items)
  const active = flatItems.find((i) => i.key === activeKey) ?? flatItems[0]
  const activeContent = active?.getter(state) ?? ''
  const decision = extractDecision(state)
  const meta = state.meta ?? {}
  const isBackfilled = meta.source === 'backfill'
  const activeTeam = populatedTeams.find((g) => g.items.some((i) => i.key === active?.key))

  return (
    <div className="h-full flex flex-col overflow-hidden">
      {/* Header [A:Section A:Button A:Heading A:Timestamp A:Badge A:Tooltip] */}
      <Section dividers={['bottom']} padding={3} className="shrink-0">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <div className="flex items-center gap-2 flex-wrap min-w-0">
            <Button
              variant="ghost"
              label="Back"
              size="sm"
              icon={<ArrowLeft size={14} />}
              onClick={() => navigate('/tradingagents')}
            />
            <Text type="label" size="sm" weight="bold" color="accent">TradingAgents</Text>
            <Heading level={4}>{state.company_of_interest}</Heading>
            <Timestamp value={state.trade_date} format="date" size="sm" />
            <Badge variant="neutral" label="saved" />
            {isBackfilled && (
              <Tooltip content="Reconstructed from per-section markdown; metadata limited">
                <Badge variant="warning" label="backfilled" />
              </Tooltip>
            )}
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <PoweredByBadge variant="chip" />
            {decision && <Badge variant={ratingVariant(decision)} label={decision.toUpperCase()} />}
          </div>
        </div>
      </Section>

      {/* Metadata strip [A:MetadataList] */}
      <ReportMetaStrip meta={meta} />

      {/* Body: outline + content */}
      <div className="flex-1 flex overflow-hidden min-h-0">
        {/* Outline panel [A:Outline] */}
        <div className="w-[280px] shrink-0 overflow-hidden border-r border-border">
          <ReportOutlinePanel
            populatedTeams={populatedTeams}
            activeKey={activeKey}
            decision={decision}
            onSelect={setActiveKey}
          />
        </div>

        {/* Content area */}
        <div className="flex-1 overflow-hidden flex flex-col min-w-0" data-testid="report-content">
          {/* Hidden anchor targets for Outline [A:Outline] navigation.
              The Outline component's handleClick checks document.getElementById(id)
              and returns early if no element exists. These spans satisfy that check
              while hasScrollOnClick={false} prevents any scroll attempt. */}
          <div aria-hidden="true" style={{ display: 'none' }}>
            {populatedTeams.flatMap((g) => g.items.map((item) => (
              <span key={item.key} id={item.key} />
            )))}
          </div>
          {active && (
            <Section dividers={['bottom']} padding={3} className="shrink-0">
              <Text type="label" size="2xs" color="secondary">{activeTeam?.team}</Text>
              <Heading level={5}>{active.label}</Heading>
            </Section>
          )}
          <div className="flex-1 overflow-hidden min-h-0">
            <div key={active?.key ?? 'none'} className="h-full animate-fade-in motion-reduce:animate-none">
              {active?.kind === 'research-debate' ? (
                <DebateView team="research" debate={buildResearchDebate(state)} streamDone />
              ) : active?.kind === 'risk-debate' ? (
                <DebateView team="risk" debate={buildRiskDebate(state)} streamDone />
              ) : activeContent ? (
                <Section padding={6} variant="transparent" height="100%" className="overflow-y-auto">
                  {active?.key === 'final_trade_decision' && card && (
                    <RecommendationCard card={card} />
                  )}
                  <MarkdownRenderer content={activeContent} />
                </Section>
              ) : (
                <div className="h-full flex items-center justify-center">
                  <EmptyState title="No content for this section" />
                </div>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Footer [A:MetadataList] */}
      <Section dividers={['top']} padding={2} className="shrink-0">
        <MetadataList orientation="horizontal">
          <MetadataListItem label="Report">
            <Text type="code" size="2xs">Saved · {state.company_of_interest} · {state.trade_date}</Text>
          </MetadataListItem>
          {meta.job_id && (
            <MetadataListItem label="Job">
              <Text type="code" size="2xs">{meta.job_id.slice(0, 8)}</Text>
            </MetadataListItem>
          )}
        </MetadataList>
      </Section>
    </div>
  )
}
