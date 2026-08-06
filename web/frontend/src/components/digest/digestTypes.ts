export interface TickerTag {
  ticker: string
  stance: string
  held: boolean
  matched_symbol: string | null
  ticker_unverified: boolean
  cross_ref_status: string | null
}

export interface BulletsPayload {
  status: 'ok' | 'error'
  partial: boolean
  headline?: string
  bullets: string[]
}

export interface VideoReport {
  summary: string
  bullets: BulletsPayload
  overall_stance: string | null
}

export interface VideoItem {
  video_id: string
  url?: string
  title: string
  channel_id: string
  channel_name: string | null
  published_at: string
  report: VideoReport | null
  tickers: TickerTag[]
  wallet_relevant: boolean
  freshness: string | null
}

export interface AnalystItem {
  channel_id: string
  channel_name: string | null
  rolling_summary: string
  window_n: number
  updated_at: string
}

export interface DataromaItem {
  kind: string
  investor_code: string
  derived_summary: string
  source_url: string
  as_of: string | null
  last_checked_at: string | null
  lag_note: string | null
}

export interface PullResult {
  job_id: string
  status: 'queued' | 'running' | 'done' | 'error'
  sources?: string[]
  counts?: Record<string, unknown>
  errors?: string[]
}
