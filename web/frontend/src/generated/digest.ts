// GENERATED - DO NOT EDIT. Run: .venv/bin/python scripts/generate_digest_ts.py

export type JsonValue = string | number | boolean | null | JsonValue[] | { [key: string]: JsonValue }

export interface LocalOnlyUnavailable {
  available?: false
  reason?: string
}

export interface DigestBulletsOk {
  status: 'ok'
  partial: boolean
  headline?: string | null
  bullets: Array<string>
}

export interface DigestBulletsError {
  status: 'error'
  partial: boolean
  bullets: Array<string>
  error: string
  error_type: string
}

export interface DigestVideoReport {
  summary?: string | null
  bullets?: DigestBulletsOk | DigestBulletsError | null
  overall_stance?: string | null
  summary_model?: string | null
  summary_provider?: string | null
  summary_cost_usd?: number | null
  cost_estimated?: boolean | null
  summarized_at?: string | null
}

export interface DigestVideoTicker {
  ticker: string
  ticker_unverified?: boolean | null
  stance?: string | null
  held?: boolean | null
  matched_symbol?: string | null
  cross_ref_status?: string | null
}

export interface DigestVideoFreshness {
  fetched_at?: string | null
  summarized_at?: string | null
}

export interface DigestVideoItem {
  video_id: string
  channel_id?: string | null
  channel_name?: string | null
  lang?: string | null
  title?: string | null
  published_at?: string | null
  url?: string | null
  transcript_status?: string | null
  fetched_at?: string | null
  report?: DigestVideoReport | null
  tickers: Array<DigestVideoTicker>
  wallet_relevant: boolean
  freshness: DigestVideoFreshness
}

export interface DigestVideosResponse {
  items: Array<DigestVideoItem>
  total: number
  limit: number
  offset: number
  generated_at: string
}

export interface DigestAnalystView {
  channel_id: string
  channel_name?: string | null
  rolling_summary?: string | null
  window_n?: number | null
  updated_at?: string | null
}

export interface DigestAnalystsResponse {
  items: Array<DigestAnalystView>
  total: number
  generated_at: string
}

export interface DigestDataromaItem {
  kind: string
  investor_code: string
  derived_summary?: string | null
  source_url?: string | null
  as_of: string
  last_checked_at?: string | null
  lag_note: string
}

export interface DigestDataromaResponse {
  items: Array<DigestDataromaItem>
  total: number
  as_of?: string | null
  lag_note: string
  generated_at: string
}

export interface DigestRefreshCreatedResponse {
  available?: true
  job_id: string
  status: 'queued'
}

export interface DigestRefreshStatusResponse {
  job_id: string
  status: 'queued' | 'running' | 'done' | 'error'
  sources: Array<string>
  counts: Record<string, JsonValue>
  errors: Record<string, JsonValue>
  started_at?: string | null
  ended_at?: string | null
  generated_at: string
}
