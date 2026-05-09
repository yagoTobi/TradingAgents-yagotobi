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
    <div className="h-full flex flex-col border border-green-800 bg-gray-900">
      <div className="flex items-center justify-between px-3 pt-2 pb-1 shrink-0">
        <div className="text-xs font-bold text-green-400 uppercase tracking-wider">
          Analysis Reports
        </div>
        {!streamDone && (
          <div className="text-[10px] text-blue-400 font-mono animate-pulse">● LIVE</div>
        )}
      </div>

      {populated.length > 0 && (
        <div className="flex gap-0 overflow-x-auto shrink-0 border-b border-gray-700">
          {populated.map((key) => {
            const isActive = activeSection === key
            const isLive = liveSection === key && !streamDone
            return (
              <button
                key={key}
                onClick={() => onSelectSection?.(key)}
                className={`px-3 py-1.5 text-xs whitespace-nowrap border-r border-gray-700 transition-colors flex items-center gap-1.5 ${
                  isActive
                    ? 'bg-green-900 text-green-300'
                    : 'text-gray-400 hover:bg-gray-800 hover:text-gray-200'
                }`}
              >
                {SECTION_TITLES[key]}
                {isLive && <span className="w-1.5 h-1.5 rounded-full bg-blue-400 animate-pulse" />}
              </button>
            )
          })}
        </div>
      )}

      <div className="flex-1 overflow-hidden">
        {showResearchDebate ? (
          <DebateView team="research" debate={researchDebate} streamDone={streamDone} />
        ) : showRiskDebate ? (
          <DebateView team="risk" debate={riskDebate} streamDone={streamDone} />
        ) : current ? (
          <ReportSectionComponent section={current} />
        ) : (
          <div className="h-full flex items-center justify-center text-gray-500 text-sm">
            {sections.size === 0 ? 'Analysis in progress — waiting for first report...' : 'Select a report section above'}
          </div>
        )}
      </div>
    </div>
  )
}
