export type AgentStatusValue = 'pending' | 'in_progress' | 'completed' | 'error'

export interface AgentInfo {
  agent: string
  team: string
  status: AgentStatusValue
}

export interface TeamGroup {
  team: string
  agents: AgentInfo[]
}

export interface MessageEntry {
  id: string
  timestamp: string
  msg_type: 'User' | 'Agent' | 'Data' | 'Control' | 'System' | 'Tool'
  content: string
}

export type ReportSectionKey =
  | 'market_report'
  | 'sentiment_report'
  | 'news_report'
  | 'fundamentals_report'
  | 'investment_plan'
  | 'trader_investment_plan'
  | 'final_trade_decision'

export interface ReportSection {
  key: ReportSectionKey
  title: string
  content: string
  is_final: boolean
}

export interface Stats {
  llm_calls: number
  tool_calls: number
  tokens_in: number
  tokens_out: number
  cost_usd: number
  elapsed_seconds: number
  agents_completed: number
  agents_total: number
}

export type ResearchSpeaker = 'bull' | 'bear' | 'manager'
export type RiskSpeaker = 'aggressive' | 'conservative' | 'neutral' | 'judge'

export interface ResearchDebate {
  round: number
  total_rounds: number
  bull: string
  bear: string
  manager: string | null
  latest_speaker: ResearchSpeaker
  is_final: boolean
}

export interface RiskDebate {
  round: number
  total_rounds: number
  aggressive: string
  conservative: string
  neutral: string
  judge: string | null
  latest_speaker: RiskSpeaker
  is_final: boolean
}

export interface AnalysisState {
  status: 'idle' | 'running' | 'completed' | 'error' | 'interrupted' | 'cancelled' | 'queued'
  jobId: string | null
  ticker: string
  analysisDate: string
  decision: string | null
  agentTeams: TeamGroup[]
  messages: MessageEntry[]
  reportSections: Map<ReportSectionKey, ReportSection>
  activeReportSection: ReportSectionKey | null
  researchDebate: ResearchDebate | null
  riskDebate: RiskDebate | null
  stats: Stats
  errorMessage: string | null
  streamDone: boolean
}

export type SSEEventType =
  | 'agent_status'
  | 'message'
  | 'tool_call'
  | 'report_update'
  | 'debate_update'
  | 'stats_update'
  | 'analysis_complete'
  | 'error'
  | 'stream_end'

export interface SSEEvent {
  type: SSEEventType
  payload: Record<string, unknown>
}

export interface AnalysisFormData {
  ticker: string
  analysis_date: string
  output_language: string
  analysts: string[]
  research_depth: number
  llm_provider: string
  deep_think_llm: string
  quick_think_llm: string
  backend_url: string
  google_thinking_level?: string
  openai_reasoning_effort?: string
  anthropic_effort?: string
}

export const SECTION_TITLES: Record<ReportSectionKey, string> = {
  market_report: 'Market Analysis',
  sentiment_report: 'Social Sentiment',
  news_report: 'News Analysis',
  fundamentals_report: 'Fundamentals Analysis',
  investment_plan: 'Research Team Decision',
  trader_investment_plan: 'Trading Team Plan',
  final_trade_decision: 'Portfolio Manager Decision',
}

export interface ProgressSnapshot {
  status: string
  jobId: string | null
  ticker: string
  analysisDate: string
  decision: string | null
  agentTeams: Array<{
    team: string
    agents: Array<{ agent: string; team: string; status: string }>
  }>
  messages: Array<{
    id: string
    timestamp: string
    msg_type: string
    content: string
  }>
  reportSections: Record<
    string,
    { key: string; title: string; content: string; is_final: boolean }
  >
  activeReportSection: string | null
  researchDebate: ResearchDebate | null
  riskDebate: RiskDebate | null
  stats: Stats
  errorMessage: string | null
  streamDone: boolean
}

export interface ProgressResponse {
  job_id: string
  status: string
  snapshot: ProgressSnapshot | null
  progress_updated_at: number | null
}

export const TEAM_ORDER = [
  'Analyst Team',
  'Research Team',
  'Trading Team',
  'Risk Management',
  'Portfolio Management',
]
