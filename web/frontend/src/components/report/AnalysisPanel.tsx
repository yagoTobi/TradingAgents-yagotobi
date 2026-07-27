import type { ReportSectionKey, ReportSection, ResearchDebate, RiskDebate } from '../../types'
import { SECTION_TITLES } from '../../types'
import ReportSectionComponent from './ReportSection'
import DebateView from './DebateView'
import { TabList } from '@astryxdesign/core/TabList'
import { Tab } from '@astryxdesign/core/TabList'
import { StatusDot } from '@astryxdesign/core/StatusDot'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Text } from '@astryxdesign/core/Text'

interface Props {
  sections: Map<ReportSectionKey, ReportSection>
  activeSection: ReportSectionKey | null
  liveSection: ReportSectionKey | null
  streamDone: boolean
  researchDebate: ResearchDebate | null
  riskDebate: RiskDebate | null
  onSelectSection?: (key: ReportSectionKey) => void
}

export default function AnalysisPanel({
  sections,
  activeSection,
  liveSection,
  streamDone,
  researchDebate,
  riskDebate,
  onSelectSection,
}: Props) {
  const sectionOrder: ReportSectionKey[] = [
    'market_report', 'sentiment_report', 'news_report', 'fundamentals_report',
    'investment_plan', 'trader_investment_plan', 'final_trade_decision',
  ]
  const populated = sectionOrder.filter(
    (k) =>
      sections.has(k) ||
      (k === 'investment_plan' && researchDebate) ||
      (k === 'final_trade_decision' && riskDebate),
  )
  const current = activeSection ? sections.get(activeSection) : null
  const showResearchDebate = activeSection === 'investment_plan' && researchDebate
  const showRiskDebate = activeSection === 'final_trade_decision' && riskDebate

  return (
    <div className="h-full flex flex-col border-t border-border bg-surface">
      <div className="flex items-center justify-between px-3 pt-2 pb-1 shrink-0">
        <Text type="label" size="xsm" weight="semibold">Analysis Reports</Text>
        {!streamDone && (
          <div className="inline-flex items-center gap-1.5" data-testid="live-indicator">
            <StatusDot variant="accent" isPulsing label="Live" />
            <Text type="code" size="2xs" color="accent">LIVE</Text>
          </div>
        )}
      </div>

      {populated.length > 0 && (
        <div className="shrink-0 border-b border-border overflow-x-auto">
          <TabList
            value={activeSection ?? ''}
            onChange={(v) => onSelectSection?.(v as ReportSectionKey)}
          >
            {populated.map((key) => {
              const isLive = liveSection === key && !streamDone
              return (
                <Tab
                  key={key}
                  value={key}
                  label={SECTION_TITLES[key]}
                  endContent={isLive ? <StatusDot variant="accent" isPulsing label="Live" /> : undefined}
                />
              )
            })}
          </TabList>
        </div>
      )}

      <div className="flex-1 overflow-hidden">
        <div key={activeSection ?? 'empty'} className="h-full">
          {showResearchDebate ? (
            <DebateView team="research" debate={researchDebate} streamDone={streamDone} />
          ) : showRiskDebate ? (
            <DebateView team="risk" debate={riskDebate} streamDone={streamDone} />
          ) : current ? (
            <ReportSectionComponent section={current} />
          ) : (
            <div className="h-full flex items-center justify-center">
              <EmptyState
                title={
                  sections.size === 0
                    ? 'Analysis in progress — waiting for first report…'
                    : 'Select a report section above'
                }
              />
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
