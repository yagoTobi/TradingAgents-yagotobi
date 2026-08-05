import { useCallback, useState } from 'react'
import { v4 as uuidv4 } from 'uuid'
import type {
  AnalysisState,
  SSEEvent,
  TeamGroup,
  ReportSectionKey,
  ResearchDebate,
  RiskDebate,
  ProgressSnapshot,
  AgentStatusValue,
  MessageEntry,
} from '../types'
import { TEAM_ORDER, SECTION_TITLES } from '../types'

function buildInitialTeams(analysts: string[]): TeamGroup[] {
  const analystAgents: Record<string, string> = {
    market: 'Market Analyst',
    social: 'Social Analyst',
    news: 'News Analyst',
    fundamentals: 'Fundamentals Analyst',
  }
  const fixedTeams: Record<string, string[]> = {
    'Research Team': ['Bull Researcher', 'Bear Researcher', 'Research Manager'],
    'Trading Team': ['Trader'],
    'Risk Management': ['Aggressive Analyst', 'Neutral Analyst', 'Conservative Analyst'],
    'Portfolio Management': ['Portfolio Manager'],
  }
  const groups: Record<string, TeamGroup> = {}
  TEAM_ORDER.forEach((t) => { groups[t] = { team: t, agents: [] } })

  analysts.forEach((a) => {
    const name = analystAgents[a]
    if (name) groups['Analyst Team'].agents.push({ agent: name, team: 'Analyst Team', status: 'pending' })
  })
  Object.entries(fixedTeams).forEach(([team, agents]) => {
    agents.forEach((name) => groups[team].agents.push({ agent: name, team, status: 'pending' }))
  })

  return TEAM_ORDER.map((t) => groups[t]).filter((g) => g.agents.length > 0)
}

function initialStats() {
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
  const reportSections = new Map<ReportSectionKey, import('../types').ReportSection>()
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

export function useAnalysisState(
  analysts: string[],
  ticker: string,
  analysisDate: string,
  jobId: string | null,
): [AnalysisState, (event: SSEEvent) => void, (snapshot: ProgressSnapshot) => void] {
  const initialTeams = buildInitialTeams(analysts)
  const agentsTotal = initialTeams.reduce((s, t) => s + t.agents.length, 0)

  const [state, setState] = useState<AnalysisState>({
    status: 'running',
    jobId,
    ticker,
    analysisDate,
    decision: null,
    agentTeams: initialTeams,
    messages: [],
    reportSections: new Map(),
    activeReportSection: null,
    researchDebate: null,
    riskDebate: null,
    stats: { ...initialStats(), agents_total: agentsTotal },
    errorMessage: null,
    streamDone: false,
  })

  const dispatch = useCallback((event: SSEEvent) => {
    setState((prev) => {
      switch (event.type) {
        case 'agent_status': {
          const { agent, status } = event.payload as { agent: string; status: string }
          const teams = prev.agentTeams.map((group) => ({
            ...group,
            agents: group.agents.map((a) =>
              a.agent === agent ? { ...a, status: status as AnalysisState['agentTeams'][0]['agents'][0]['status'] } : a
            ),
          }))
          const completed = teams.flatMap((t) => t.agents).filter((a) => a.status === 'completed').length
          return {
            ...prev,
            agentTeams: teams,
            stats: { ...prev.stats, agents_completed: completed },
          }
        }

        case 'message': {
          const p = event.payload as { timestamp: string; msg_type: string; content: string }
          const entry = {
            id: uuidv4(),
            timestamp: p.timestamp,
            msg_type: p.msg_type as MessageEntry['msg_type'],
            content: p.content,
          }
          return {
            ...prev,
            messages: [entry, ...prev.messages].slice(0, 50),
          }
        }

        case 'tool_call': {
          const p = event.payload as { timestamp: string; tool_name: string; args: string }
          const entry = {
            id: uuidv4(),
            timestamp: p.timestamp,
            msg_type: 'Tool' as const,
            content: `${p.tool_name}(${p.args.slice(0, 80)})`,
          }
          return {
            ...prev,
            messages: [entry, ...prev.messages].slice(0, 50),
          }
        }

        case 'report_update': {
          const p = event.payload as { section: string; title: string; content: string; is_final: boolean }
          const key = p.section as ReportSectionKey
          const sections = new Map(prev.reportSections)
          sections.set(key, {
            key,
            title: SECTION_TITLES[key] ?? p.title,
            content: p.content,
            is_final: p.is_final,
          })
          return {
            ...prev,
            reportSections: sections,
            activeReportSection: key,
          }
        }

        case 'stats_update': {
          const p = event.payload as Record<string, number>
          const s = { ...prev.stats }
          if (p.llm_calls_delta != null) s.llm_calls += p.llm_calls_delta
          if (p.tool_calls_delta != null) s.tool_calls += p.tool_calls_delta
          if (p.tokens_in_delta != null) s.tokens_in += p.tokens_in_delta
          if (p.tokens_out_delta != null) s.tokens_out += p.tokens_out_delta
          if (p.cost_delta != null) s.cost_usd += p.cost_delta
          if (p.elapsed_seconds != null) s.elapsed_seconds = p.elapsed_seconds
          return { ...prev, stats: s }
        }

        case 'debate_update': {
          const p = event.payload as Record<string, unknown>
          if (p.team === 'research') {
            const debate: ResearchDebate = {
              round: (p.round as number) ?? 1,
              total_rounds: (p.total_rounds as number) ?? 0,
              bull: (p.bull as string) ?? '',
              bear: (p.bear as string) ?? '',
              manager: (p.manager as string | null) ?? null,
              latest_speaker: (p.latest_speaker as ResearchDebate['latest_speaker']) ?? 'bull',
              is_final: Boolean(p.is_final),
            }
            return { ...prev, researchDebate: debate }
          }
          if (p.team === 'risk') {
            const debate: RiskDebate = {
              round: (p.round as number) ?? 1,
              total_rounds: (p.total_rounds as number) ?? 0,
              aggressive: (p.aggressive as string) ?? '',
              conservative: (p.conservative as string) ?? '',
              neutral: (p.neutral as string) ?? '',
              judge: (p.judge as string | null) ?? null,
              latest_speaker: (p.latest_speaker as RiskDebate['latest_speaker']) ?? 'aggressive',
              is_final: Boolean(p.is_final),
            }
            return { ...prev, riskDebate: debate }
          }
          return prev
        }

        case 'analysis_complete': {
          const p = event.payload as { decision: string }
          return { ...prev, status: 'completed', decision: p.decision }
        }

        case 'error': {
          const p = event.payload as { message: string }
          const nextStatus =
            prev.status === 'interrupted' || prev.status === 'cancelled'
              ? prev.status
              : ('error' as const)
          return { ...prev, status: nextStatus, errorMessage: p.message }
        }

        case 'stream_end':
          return { ...prev, streamDone: true }

        default:
          return prev
      }
    })
  }, [])

  const hydrate = useCallback((snapshot: ProgressSnapshot) => {
    setState(snapshotToState(snapshot))
  }, [])

  return [state, dispatch, hydrate]
}
