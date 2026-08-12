import { requestJson } from './client'
import type {
  ReportEnvelope as GeneratedReportEnvelope,
  ReportSummary,
} from '../generated/analysis'

export type { ReportSummary }

export interface ReportEnvelope<TState> extends Omit<GeneratedReportEnvelope, 'state'> {
  state: TState | null
}

export async function listReports(signal?: AbortSignal): Promise<ReportSummary[]> {
  const response = await requestJson<{ reports?: ReportSummary[] }>('/api/reports', { signal })
  return response.reports ?? []
}

export function getReportByRunId<TState>(
  runId: string,
  signal?: AbortSignal,
): Promise<ReportEnvelope<TState>> {
  return requestJson(`/api/reports/${encodeURIComponent(runId)}`, { signal })
}

export function getReportByKey<TState>(
  ticker: string,
  tradeDate: string,
  signal?: AbortSignal,
): Promise<ReportEnvelope<TState>> {
  return requestJson(
    `/api/reports/by-key/${encodeURIComponent(ticker)}/${encodeURIComponent(tradeDate)}`,
    { signal },
  )
}

export async function loadReportState<TState>(
  envelope: ReportEnvelope<TState>,
  signal?: AbortSignal,
): Promise<TState | null> {
  if (envelope.state) return envelope.state
  if (!envelope.state_url) return null
  return requestJson<TState>(envelope.state_url, { signal })
}

export function getReportCard<TCard>(
  runId: string,
  signal?: AbortSignal,
): Promise<TCard> {
  return requestJson(`/api/reports/${encodeURIComponent(runId)}/card`, { signal })
}
