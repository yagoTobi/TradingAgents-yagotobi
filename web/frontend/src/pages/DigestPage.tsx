import { useState, useEffect, useCallback } from 'react'
import { BookOpen, RefreshCw, LoaderCircle, AlertTriangle, ExternalLink } from 'lucide-react'

const API_BASE = import.meta.env.VITE_API_BASE ?? ''
const POLL_INTERVAL_MS = 2000

// ── Types ─────────────────────────────────────────────────────────────────────

interface TickerTag {
  ticker: string
  stance: string
  held: boolean
  matched_symbol: string | null
  ticker_unverified: boolean
  cross_ref_status: string | null
}

interface BulletsPayload {
  status: 'ok' | 'error'
  partial: boolean
  bullets: string[]
}

interface VideoReport {
  summary: string
  bullets_json: BulletsPayload
  overall_stance: string | null
}

interface VideoItem {
  video_id: string
  title: string
  channel_id: string
  published_at: string
  report: VideoReport | null
  tickers: TickerTag[]
  wallet_relevant: boolean
  freshness: string | null
}

interface AnalystItem {
  channel_id: string
  rolling_summary: string
  window_n: number
  updated_at: string
}

interface DataromaItem {
  kind: string
  investor_code: string
  derived_summary: string
  source_url: string
  as_of: string | null
  last_checked_at: string | null
  lag_note: string | null
}

interface PullResult {
  job_id: string
  status: 'queued' | 'running' | 'done' | 'error'
  sources?: string[]
  counts?: Record<string, number>
  errors?: string[]
}

// ── Helpers ───────────────────────────────────────────────────────────────────

function stanceClasses(stance: string): string {
  const s = stance.toLowerCase()
  if (s === 'bullish') return 'bg-positive/10 text-positive border border-positive/30'
  if (s === 'bearish') return 'bg-negative/10 text-negative border border-negative/30'
  if (s === 'mixed')   return 'bg-warning/10 text-warning border border-warning/30'
  return 'bg-neutral-100 dark:bg-neutral-800 text-muted border border-neutral-300 dark:border-neutral-600'
}

function relativeTime(iso: string): string {
  const ms   = Date.now() - new Date(iso).getTime()
  const mins = Math.floor(ms / 60_000)
  if (mins < 1)  return 'just now'
  if (mins < 60) return `${mins} min ago`
  const hrs = Math.floor(mins / 60)
  if (hrs < 24)  return `${hrs} hr ago`
  return `${Math.floor(hrs / 24)} d ago`
}

// ── Sub-components ────────────────────────────────────────────────────────────

function TickerChip({ tag }: { tag: TickerTag }) {
  return (
    <span
      className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium ${stanceClasses(tag.stance)}`}
      data-testid="ticker-chip"
    >
      {tag.ticker}
      {tag.held && tag.matched_symbol && (
        <span
          className="ml-0.5 px-1 rounded text-[10px] bg-accent/20 text-accent font-semibold"
          data-testid="wallet-badge"
        >
          {tag.matched_symbol}★
        </span>
      )}
    </span>
  )
}

function VideoCard({ video }: { video: VideoItem }) {
  const bullets   = video.report?.bullets_json?.bullets ?? []
  const isError   = video.report?.bullets_json?.status === 'error' || video.report?.overall_stance === 'error'
  const isPartial = video.report?.bullets_json?.partial === true

  return (
    <div className="rounded-lg border border-border-neutral bg-surface p-4 flex flex-col gap-2" data-testid="video-card">
      <div className="flex items-start justify-between gap-2">
        <div className="flex-1 min-w-0">
          <p className="text-sm font-medium text-fg leading-snug">{video.title}</p>
          <p className="text-xs text-muted mt-0.5">
            {video.channel_id}
            {video.published_at && <> · {relativeTime(video.published_at)}</>}
          </p>
        </div>
        {video.wallet_relevant && (
          <span className="shrink-0 px-1.5 py-0.5 rounded text-[10px] font-semibold bg-accent/15 text-accent border border-accent/30">
            Wallet
          </span>
        )}
      </div>

      {isError ? (
        <div className="flex items-center gap-1.5 text-xs text-negative" data-testid="summary-error">
          <AlertTriangle size={12} />
          Summary failed
        </div>
      ) : bullets.length > 0 ? (
        <ul className="space-y-1" data-testid="bullets-list">
          {bullets.map((b, i) => (
            <li key={i} className="text-xs text-fg flex gap-1.5">
              <span className="text-muted mt-0.5 shrink-0">·</span>
              <span>{b}</span>
            </li>
          ))}
        </ul>
      ) : null}

      {isPartial && !isError && (
        <span
          className="text-[10px] text-warning px-1.5 py-0.5 rounded bg-warning/10 border border-warning/20 w-fit"
          data-testid="partial-badge"
        >
          Partial
        </span>
      )}

      {video.tickers.length > 0 && (
        <div className="flex flex-wrap gap-1.5" data-testid="tickers-row">
          {video.tickers.map((t, i) => (
            <TickerChip key={i} tag={t} />
          ))}
        </div>
      )}
    </div>
  )
}

// ── Page ──────────────────────────────────────────────────────────────────────

export default function DigestPage() {
  const [videos,   setVideos]   = useState<VideoItem[]>([])
  const [analysts, setAnalysts] = useState<AnalystItem[]>([])
  const [dataroma, setDataroma] = useState<DataromaItem[]>([])
  const [loading,  setLoading]  = useState(true)

  const [localOnly,       setLocalOnly]       = useState(false)
  const [localOnlyReason, setLocalOnlyReason] = useState('')

  const [walletFilter, setWalletFilter] = useState(false)
  const [pulling,      setPulling]      = useState(false)
  const [pullResult,   setPullResult]   = useState<PullResult | null>(null)
  const [pullError,    setPullError]    = useState<string | null>(null)

  const fetchVideos = useCallback(async (wallet: boolean) => {
    const qs    = new URLSearchParams()
    if (wallet) qs.set('wallet_relevant', 'true')
    const query = qs.toString() ? `?${qs.toString()}` : ''
    const r     = await fetch(`${API_BASE}/api/digest/videos${query}`)
    const data  = await r.json() as Record<string, unknown>
    if (data.available === false) {
      setLocalOnly(true)
      setLocalOnlyReason(typeof data.reason === 'string' ? data.reason : 'local-only')
      return
    }
    setVideos(Array.isArray(data.items) ? (data.items as VideoItem[]) : [])
  }, [])

  const fetchAnalysts = useCallback(async () => {
    const r    = await fetch(`${API_BASE}/api/digest/analysts`)
    const data = await r.json() as Record<string, unknown>
    if (data.available === false) return
    setAnalysts(Array.isArray(data.items) ? (data.items as AnalystItem[]) : [])
  }, [])

  const fetchDataroma = useCallback(async () => {
    const r    = await fetch(`${API_BASE}/api/digest/dataroma`)
    const data = await r.json() as Record<string, unknown>
    if (data.available === false) return
    setDataroma(Array.isArray(data.items) ? (data.items as DataromaItem[]) : [])
  }, [])

  const fetchAll = useCallback(async (wallet: boolean) => {
    setLoading(true)
    try {
      await Promise.all([fetchVideos(wallet), fetchAnalysts(), fetchDataroma()])
    } catch { /* errors handled per-fetch */ } finally {
      setLoading(false)
    }
  }, [fetchVideos, fetchAnalysts, fetchDataroma])

  useEffect(() => {
    fetchAll(false)
  }, [fetchAll])

  async function handleWalletToggle() {
    const next = !walletFilter
    setWalletFilter(next)
    await fetchVideos(next)
  }

  async function handlePullNow() {
    if (pulling) return
    setPulling(true)
    setPullError(null)
    setPullResult(null)
    try {
      const postRes  = await fetch(`${API_BASE}/api/digest/refresh`, { method: 'POST' })
      const postJson = await postRes.json() as Record<string, unknown>

      if (postRes.status === 409) {
        setPullError('a refresh is already running')
        return
      }
      if (postJson.available === false) {
        setPullError(typeof postJson.reason === 'string' ? postJson.reason : 'Not available')
        return
      }

      const jobId = String(postJson.job_id)

      const poll = async (): Promise<PullResult> => {
        const r = await fetch(`${API_BASE}/api/digest/refresh/${jobId}`)
        const j = (await r.json()) as PullResult
        if (j.status === 'done' || j.status === 'error') return j
        await new Promise<void>((res) => setTimeout(res, POLL_INTERVAL_MS))
        return poll()
      }

      const result = await poll()
      setPullResult(result)
      if (result.status === 'done') {
        await fetchAll(walletFilter)
      } else {
        setPullError(result.errors?.join('; ') ?? 'Refresh error')
      }
    } catch (e) {
      setPullError(e instanceof Error ? e.message : 'Pull failed')
    } finally {
      setPulling(false)
    }
  }

  // ── Cloud guard ───────────────────────────────────────────────────────────
  if (!loading && localOnly) {
    return (
      <div
        className="flex flex-col items-center justify-center h-full text-center px-6"
        data-testid="digest-page"
      >
        <div className="max-w-md">
          <div className="w-16 h-16 mx-auto mb-6 rounded-2xl bg-neutral-100 dark:bg-neutral-800 flex items-center justify-center">
            <BookOpen className="w-8 h-8 text-neutral-400" />
          </div>
          <h1 className="text-2xl font-semibold text-fg mb-2">Analyst Digest</h1>
          <p className="text-muted text-sm" data-testid="local-only-message">
            Digest is local-only — unavailable in the cloud deployment.
            {localOnlyReason && localOnlyReason !== 'local-only' && (
              <span> ({localOnlyReason})</span>
            )}
          </p>
        </div>
      </div>
    )
  }

  return (
    <div className="flex flex-col h-full" data-testid="digest-page">
      {/* ── Header ── */}
      <div className="flex items-center justify-between px-6 py-4 border-b border-border-neutral">
        <div className="flex items-center gap-3">
          <BookOpen className="w-5 h-5 text-accent" />
          <h1 className="text-lg font-semibold text-fg">Analyst Digest</h1>
        </div>
        <div className="flex items-center gap-2">
          {/* Wallet-only filter */}
          <button
            onClick={handleWalletToggle}
            aria-pressed={walletFilter}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 text-sm rounded border transition-colors ${
              walletFilter
                ? 'border-accent text-accent bg-accent/10'
                : 'border-border-neutral text-muted hover:border-accent hover:text-accent'
            }`}
            data-testid="wallet-filter-toggle"
          >
            ★ Wallet only
          </button>
          {/* Pull now */}
          <button
            onClick={handlePullNow}
            disabled={pulling}
            className="inline-flex items-center gap-2 px-3 py-1.5 text-sm rounded border border-border-neutral text-fg hover:border-accent hover:text-accent disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
            data-testid="pull-now-button"
          >
            {pulling
              ? <LoaderCircle className="w-3.5 h-3.5 animate-spin" aria-hidden="true" />
              : <RefreshCw className="w-3.5 h-3.5" aria-hidden="true" />
            }
            {pulling ? 'Pulling…' : 'Pull now'}
          </button>
        </div>
      </div>

      {/* ── Pull error ── */}
      {pullError && (
        <div
          role="alert"
          className="mx-6 mt-3 px-3 py-2 bg-negative/10 border border-negative/40 text-negative text-sm rounded"
          data-testid="pull-error"
        >
          {pullError}
        </div>
      )}

      {/* ── Pull result counts ── */}
      {pullResult?.status === 'done' && pullResult.counts && (
        <div
          className="mx-6 mt-3 px-3 py-2 bg-positive/10 border border-positive/30 text-positive text-sm rounded"
          data-testid="pull-counts"
        >
          Pull complete:{' '}
          {Object.entries(pullResult.counts).map(([k, v]) => `${k}: ${v}`).join(', ')}
        </div>
      )}

      {/* ── Body ── */}
      <div className="flex-1 overflow-auto px-6 py-4 space-y-8">
        {loading ? (
          <div className="flex items-center gap-2 text-muted text-sm">
            <LoaderCircle size={14} className="animate-spin" />
            Loading digest…
          </div>
        ) : (
          <>
            {/* Videos section */}
            <section>
              <h2 className="text-xs text-muted uppercase tracking-wider mb-3">
                Per-video reports
                {walletFilter && <span className="text-accent ml-1">· Wallet only</span>}
              </h2>
              {videos.length === 0 ? (
                <p className="text-muted text-sm">No video reports yet.</p>
              ) : (
                <div className="grid gap-3 sm:grid-cols-2" data-testid="videos-grid">
                  {videos.map((v) => (
                    <VideoCard key={v.video_id} video={v} />
                  ))}
                </div>
              )}
            </section>

            {/* Analysts section */}
            <section>
              <h2 className="text-xs text-muted uppercase tracking-wider mb-3">
                Analyst rolling views
              </h2>
              {analysts.length === 0 ? (
                <p className="text-muted text-sm">No analyst summaries yet.</p>
              ) : (
                <div className="space-y-3">
                  {analysts.map((a, i) => (
                    <div
                      key={i}
                      className="rounded-lg border border-border-neutral bg-surface p-4"
                      data-testid="analyst-card"
                    >
                      <div className="flex items-center justify-between mb-2">
                        <span className="text-sm font-medium text-fg">{a.channel_id}</span>
                        <span className="text-xs text-muted">
                          {a.window_n} videos · {relativeTime(a.updated_at)}
                        </span>
                      </div>
                      <p className="text-xs text-fg leading-relaxed">{a.rolling_summary}</p>
                    </div>
                  ))}
                </div>
              )}
            </section>

            {/* Dataroma section */}
            <section>
              <h2 className="text-xs text-muted uppercase tracking-wider mb-3">
                Dataroma aggregates
              </h2>
              {dataroma.length === 0 ? (
                <p className="text-muted text-sm">No Dataroma data yet.</p>
              ) : (
                <div className="space-y-3">
                  {dataroma.map((d, i) => (
                    <div
                      key={i}
                      className="rounded-lg border border-border-neutral bg-surface p-4"
                      data-testid="dataroma-card"
                    >
                      <div className="flex items-start justify-between gap-2 mb-2">
                        <span className="text-sm font-medium text-fg">{d.investor_code}</span>
                        <div className="flex items-center gap-2 shrink-0">
                          {d.lag_note && (
                            <span
                              className="text-[10px] px-1.5 py-0.5 rounded bg-neutral-100 dark:bg-neutral-800 text-muted border border-neutral-300 dark:border-neutral-600"
                              data-testid="lag-note"
                            >
                              {d.lag_note}
                            </span>
                          )}
                          {d.source_url && (
                            <a
                              href={d.source_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="inline-flex items-center gap-0.5 text-xs text-muted hover:text-accent transition-colors"
                              data-testid="dataroma-citation"
                            >
                              Source
                              <ExternalLink size={10} className="shrink-0 ml-0.5" />
                            </a>
                          )}
                        </div>
                      </div>
                      <p className="text-xs text-fg leading-relaxed">{d.derived_summary}</p>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </>
        )}
      </div>
    </div>
  )
}
