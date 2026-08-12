// GENERATED - DO NOT EDIT. Run: .venv/bin/python scripts/generate_analysis_ts.py

export type JsonValue = string | number | boolean | null | JsonValue[] | { [key: string]: JsonValue }

export interface AgentStatusPayload {
  agent: string
  team?: string | null
  status: 'pending' | 'in_progress' | 'completed' | 'error'
}

export interface AgentStatusEvent {
  type: 'agent_status'
  payload: AgentStatusPayload
}

export interface MessagePayload {
  timestamp: string
  msg_type: 'User' | 'Agent' | 'Data' | 'Control' | 'System' | 'Tool'
  content: string
}

export interface MessageEvent {
  type: 'message'
  payload: MessagePayload
}

export interface ToolCallPayload {
  timestamp: string
  tool_name: string
  args: string
}

export interface ToolCallEvent {
  type: 'tool_call'
  payload: ToolCallPayload
}

export interface ReportUpdatePayload {
  section: string
  title: string
  content: string
  is_final: boolean
}

export interface ReportUpdateEvent {
  type: 'report_update'
  payload: ReportUpdatePayload
}

export interface StatsUpdatePayload {
  llm_calls_delta?: number | null
  tool_calls_delta?: number | null
  tokens_in_delta?: number | null
  tokens_out_delta?: number | null
  cost_delta?: number | null
  elapsed_seconds?: number | null
}

export interface StatsUpdateEvent {
  type: 'stats_update'
  payload: StatsUpdatePayload
}

export interface DebateUpdatePayload {
  team: 'research' | 'risk'
  round: number
  total_rounds: number
  bull?: string | null
  bear?: string | null
  manager?: string | null
  aggressive?: string | null
  conservative?: string | null
  neutral?: string | null
  judge?: string | null
  latest_speaker: string
  is_final: boolean
}

export interface DebateUpdateEvent {
  type: 'debate_update'
  payload: DebateUpdatePayload
}

export interface AnalysisCompletePayload {
  decision: string
}

export interface AnalysisCompleteEvent {
  type: 'analysis_complete'
  payload: AnalysisCompletePayload
}

export interface ErrorPayload {
  message: string
  status?: 'error' | 'interrupted' | 'cancelled'
}

export interface ErrorEvent {
  type: 'error'
  payload: ErrorPayload
}

export interface EmptyPayload {
}

export interface StreamEndEvent {
  type: 'stream_end'
  payload: EmptyPayload
}

export interface AgentInfo {
  agent: string
  team: string
  status: 'pending' | 'in_progress' | 'completed' | 'error'
}

export interface TeamGroup {
  team: string
  agents: Array<AgentInfo>
}

export interface MessageEntry {
  id: string
  timestamp: string
  msg_type: 'User' | 'Agent' | 'Data' | 'Control' | 'System' | 'Tool'
  content: string
}

export interface ReportSection {
  key: string
  title: string
  content: string
  is_final: boolean
}

export interface ResearchDebate {
  round: number
  total_rounds: number
  bull: string
  bear: string
  manager: string | null
  latest_speaker: 'bull' | 'bear' | 'manager'
  is_final: boolean
}

export interface RiskDebate {
  round: number
  total_rounds: number
  aggressive: string
  conservative: string
  neutral: string
  judge: string | null
  latest_speaker: 'aggressive' | 'conservative' | 'neutral' | 'judge'
  is_final: boolean
}

export interface AnalysisStats {
  llm_calls: number
  tool_calls: number
  tokens_in: number
  tokens_out: number
  cost_usd: number
  elapsed_seconds: number
  agents_completed: number
  agents_total: number
}

export interface ProgressSnapshot {
  status: 'idle' | 'queued' | 'running' | 'completed' | 'error' | 'interrupted' | 'cancelled'
  jobId: string | null
  ticker: string
  analysisDate: string
  decision: string | null
  agentTeams: Array<TeamGroup>
  messages: Array<MessageEntry>
  reportSections: Record<string, ReportSection>
  activeReportSection: string | null
  researchDebate: ResearchDebate | null
  riskDebate: RiskDebate | null
  stats: AnalysisStats
  errorMessage: string | null
  streamDone: boolean
}

export interface ProgressResponse {
  job_id: string
  status: 'idle' | 'queued' | 'running' | 'completed' | 'error' | 'interrupted' | 'cancelled'
  snapshot: ProgressSnapshot | null
  progress_updated_at: number | null
}

export interface ReportSummary {
  run_id: string
  ticker: string
  trade_date: string
  modified_at: number | null
  started_at?: number | null
  completed_at?: number | null
  duration_seconds?: number | null
  status: 'idle' | 'queued' | 'running' | 'completed' | 'error' | 'interrupted' | 'cancelled'
  decision?: string | null
  decision_bucket?: string | null
  price_target?: number | null
  horizon_days_min?: number | null
  horizon_days_max?: number | null
  horizon_raw?: string | null
  llm_provider?: string | null
  deep_think_llm?: string | null
  quick_think_llm?: string | null
  llm_calls?: number | null
  tool_calls?: number | null
  tokens_in?: number | null
  tokens_out?: number | null
  cost_usd?: number | null
  source?: string | null
  return_pct?: number | null
  alpha_vs_market?: number | null
  alpha_vs_sector?: number | null
  was_correct?: number | null
}

export interface ReportEnvelope {
  run_id: string
  ticker: string
  trade_date: string
  summary: ReportSummary
  state: JsonValue | null
  state_url?: string | null
}

export interface ReportListResponse {
  reports: Array<ReportSummary>
}

export type AnalysisEvent = AgentStatusEvent | MessageEvent | ToolCallEvent | ReportUpdateEvent | StatsUpdateEvent | DebateUpdateEvent | AnalysisCompleteEvent | ErrorEvent | StreamEndEvent
