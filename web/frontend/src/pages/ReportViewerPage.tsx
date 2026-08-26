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
import {
  getReportByKey,
  getReportByRunId,
  getReportCard,
  loadReportState,
} from '../api/reports'

export default function ReportViewerPage() {
  const { runId, ticker, tradeDate } = useParams<{
    runId: string
    ticker: string
    tradeDate: string
  }>()
  const navigate = useNavigate()
  const [state, setState] = useState<SavedState | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [activeKey, setActiveKey] = useState<string | null>(null)
  const [card, setCard] = useState<RecommendationCardData | null>(null)

  useEffect(() => {
    if (!runId && (!ticker || !tradeDate)) return
    const controller = new AbortController()

    async function load() {
      try {
        const envelope = runId
          ? await getReportByRunId<SavedState>(runId, controller.signal)
          : await getReportByKey<SavedState>(ticker!, tradeDate!, controller.signal)
        const stateData = await loadReportState(envelope, controller.signal)
        getReportCard<RecommendationCardData>(envelope.run_id, controller.signal)
          .then(setCard)
          .catch(() => setCard(null))

        // Merge DB summary into state.meta so the metadata strip works for
        // both fresh runs (meta in JSON) and backfilled runs (meta in DB only).
        if (stateData) {
          const summary = envelope.summary ?? {}
          const stateWithMeta: SavedState = {
            ...stateData,
            meta: {
              ...(stateData.meta ?? {}),
              decision: stateData.meta?.decision ?? summary.decision ?? undefined,
              decision_bucket: stateData.meta?.decision_bucket ?? summary.decision_bucket ?? undefined,
              source: stateData.meta?.source ?? summary.source ?? undefined,
              llm_provider: stateData.meta?.llm_provider ?? summary.llm_provider ?? undefined,
              deep_think_llm: stateData.meta?.deep_think_llm ?? summary.deep_think_llm ?? undefined,
              quick_think_llm: stateData.meta?.quick_think_llm ?? summary.quick_think_llm ?? undefined,
              duration_seconds: stateData.meta?.duration_seconds ?? summary.duration_seconds ?? undefined,
              run_completed_at: stateData.meta?.run_completed_at ?? summary.completed_at ?? undefined,
              run_started_at: stateData.meta?.run_started_at ?? summary.started_at ?? undefined,
              llm_calls: stateData.meta?.llm_calls ?? summary.llm_calls ?? undefined,
              tool_calls: stateData.meta?.tool_calls ?? summary.tool_calls ?? undefined,
              tokens_in: stateData.meta?.tokens_in ?? summary.tokens_in ?? undefined,
              tokens_out: stateData.meta?.tokens_out ?? summary.tokens_out ?? undefined,
              cost_usd: stateData.meta?.cost_usd ?? summary.cost_usd,
              price_target: summary.price_target,
              horizon_raw: summary.horizon_raw,
              return_pct: summary.return_pct,
              alpha_vs_market: summary.alpha_vs_market,
              alpha_vs_sector: summary.alpha_vs_sector,
              was_correct: summary.was_correct,
            },
          }
          setState(stateWithMeta)
        } else {
          setError('Report state is unavailable')
        }
      } catch (e) {
        if (e instanceof Error && e.name === 'AbortError') return
        setError(e instanceof Error ? e.message : 'Load failed')
      }
    }

    load()
    return () => controller.abort()
  }, [runId, ticker, tradeDate])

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
        <Text size="sm" color="secondary">Loading report…</Text>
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
            {meta.llm_provider && meta.deep_think_llm && meta.quick_think_llm && (
              <PoweredByBadge
                provider={meta.llm_provider}
                deepModel={meta.deep_think_llm}
                quickModel={meta.quick_think_llm}
                variant="chip"
              />
            )}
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
                <Section padding={6} height="100%" className="overflow-y-auto">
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
            <Text size="2xs">Saved · {state.company_of_interest} · {state.trade_date}</Text>
          </MetadataListItem>
          {meta.job_id && (
            <MetadataListItem label="Job">
              <Text size="2xs">{meta.job_id.slice(0, 8)}</Text>
            </MetadataListItem>
          )}
        </MetadataList>
      </Section>
    </div>
  )
}
