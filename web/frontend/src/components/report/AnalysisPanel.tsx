import type { ReportSectionKey, ReportSection, ResearchDebate, RiskDebate } from '../../types'
import { SECTION_TITLES } from '../../types'
import ReportSectionComponent from './ReportSection'
import DebateView from './DebateView'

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
  const populated = sectionOrder.filter((k) => sections.has(k) || (k === 'investment_plan' && researchDebate) || (k === 'final_trade_decision' && riskDebate))
  const current = activeSection ? sections.get(activeSection) : null

  const showResearchDebate = activeSection === 'investment_plan' && researchDebate
  const showRiskDebate = activeSection === 'final_trade_decision' && riskDebate

  return (
    <div className="h-full flex flex-col border-t border-border-neutral bg-surface">
      <div className="flex items-center justify-between px-3 pt-2 pb-1 shrink-0">
        <div className="text-xs font-semibold text-fg uppercase tracking-wider">
          Analysis Reports
        </div>
        {!streamDone && (
          <div className="inline-flex items-center gap-1.5 text-[10px] text-info font-mono">
            <span className="w-1.5 h-1.5 rounded-full bg-info animate-pulse motion-reduce:animate-none" />
            LIVE
          </div>
        )}
      </div>

      {populated.length > 0 && (
        <div className="flex gap-0 overflow-x-auto shrink-0 border-b border-border-neutral">
          {populated.map((key) => {
            const isActive = activeSection === key
            const isLive = liveSection === key && !streamDone
            return (
              <button
                key={key}
                onClick={() => onSelectSection?.(key)}
                className={`px-3 py-1.5 text-xs whitespace-nowrap transition-colors flex items-center gap-1.5 border-b-2 ${
                  isActive
                    ? 'text-accent border-accent bg-accent/5 font-medium'
                    : 'text-muted border-transparent hover:text-fg hover:bg-fg/5'
                }`}
              >
                {SECTION_TITLES[key]}
                {isLive && <span className="w-1.5 h-1.5 rounded-full bg-info animate-pulse motion-reduce:animate-none" />}
              </button>
            )
          })}
        </div>
      )}

      <div className="flex-1 overflow-hidden">
        <div key={activeSection ?? 'empty'} className="h-full animate-fade-in motion-reduce:animate-none">
          {showResearchDebate ? (
            <DebateView team="research" debate={researchDebate} streamDone={streamDone} />
          ) : showRiskDebate ? (
            <DebateView team="risk" debate={riskDebate} streamDone={streamDone} />
          ) : current ? (
            <ReportSectionComponent section={current} />
          ) : (
            <div className="h-full flex items-center justify-center text-muted text-sm">
              {sections.size === 0 ? 'Analysis in progress — waiting for first report...' : 'Select a report section above'}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
