import { v4 as uuidv4 } from 'uuid'
import type {
  AnalysisState,
  ReportSectionKey,
  ReportSection,
  AgentStatusValue,
  MessageEntry,
  ProgressSnapshot,
} from '../types'

export function initialStats() {
  return {
    llm_calls: 0,
    tool_calls: 0,
    tokens_in: 0,
    tokens_out: 0,
    cost_usd: 0,
    elapsed_seconds: 0,
    agents_completed: 0,
    agents_total: 0,
  }
}

export function snapshotToState(snap: ProgressSnapshot): AnalysisState {
  const reportSections = new Map<ReportSectionKey, ReportSection>()
  for (const [key, section] of Object.entries(snap.reportSections ?? {})) {
    reportSections.set(key as ReportSectionKey, {
      key: key as ReportSectionKey,
      title: section.title,
      content: section.content,
      is_final: section.is_final,
    })
  }

  return {
    status: (snap.status as AnalysisState['status']) ?? 'running',
    jobId: snap.jobId ?? null,
    ticker: snap.ticker ?? '',
    analysisDate: snap.analysisDate ?? '',
    decision: snap.decision ?? null,
    agentTeams: (snap.agentTeams ?? []).map((t) => ({
      team: t.team,
      agents: t.agents.map((a) => ({
        agent: a.agent,
        team: a.team,
        status: (a.status ?? 'pending') as AgentStatusValue,
      })),
    })),
    messages: (snap.messages ?? []).map((m) => ({
      id: m.id || uuidv4(),
      timestamp: m.timestamp ?? '',
      msg_type: (m.msg_type ?? 'Agent') as MessageEntry['msg_type'],
      content: m.content ?? '',
    })),
    reportSections,
    activeReportSection: (snap.activeReportSection as ReportSectionKey | null) ?? null,
    researchDebate: snap.researchDebate ?? null,
    riskDebate: snap.riskDebate ?? null,
    stats: snap.stats ?? initialStats(),
    errorMessage: snap.errorMessage ?? null,
    streamDone: snap.streamDone ?? false,
  }
}
