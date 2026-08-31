import { useState, useEffect, useCallback } from 'react'
import { Banner } from '@astryxdesign/core/Banner'
import { Button } from '@astryxdesign/core/Button'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Heading } from '@astryxdesign/core/Heading'
import { Section } from '@astryxdesign/core/Section'
import { Spinner } from '@astryxdesign/core/Spinner'
import { Tab, TabList } from '@astryxdesign/core/TabList'
import { DigestAnalystDataroma } from '../components/digest/DigestAnalystDataroma'
import { DigestVideoSection } from '../components/digest/DigestVideoSection'
import type { AnalystItem, PullResult, VideoItem } from '../components/digest/digestTypes'
import type {
  DigestAnalystsResponse,
  DigestRefreshCreatedResponse,
  DigestVideosResponse,
  LocalOnlyUnavailable,
} from '../generated/digest'
import { PageContainer } from '../components/layout/PageContainer'
import { ApiError, requestJson } from '../api/client'
import { useRefreshJob } from '../utils/useRefreshJob'

function formatStageCount(value: unknown): string {
  if (typeof value === 'number' || typeof value === 'string') return String(value)
  if (value == null || typeof value !== 'object') return '—'
  const obj = value as Record<string, unknown>
  if (typeof obj.added === 'number') return `${obj.added} new`
  if (typeof obj.produced === 'number') return `${obj.produced}`
  if (typeof obj.ok === 'number' && typeof obj.attempted === 'number') return `${obj.ok}/${obj.attempted} ok`
  if (typeof obj.summarized === 'number' && typeof obj.total === 'number') return `${obj.summarized}/${obj.total}`
  return `${Object.keys(obj).length} item${Object.keys(obj).length === 1 ? '' : 's'}`
}

function formatPullCounts(counts: Record<string, unknown>): string {
  return Object.entries(counts)
    .map(([stage, value]) => `${stage}: ${formatStageCount(value)}`)
    .join(', ')
}

function formatPullErrors(errors: PullResult['errors']): string {
  return Object.entries(errors)
    .map(([stage, value]) => `${stage}: ${typeof value === 'string' ? value : JSON.stringify(value)}`)
    .join('; ')
}

function isUnavailable(value: object): value is LocalOnlyUnavailable {
  return 'available' in value && value.available === false
}

type DigestView = 'videos' | 'creators'

export default function DigestPage() {
  const [videos, setVideos] = useState<VideoItem[]>([])
  const [analysts, setAnalysts] = useState<AnalystItem[]>([])
  const [activeView, setActiveView] = useState<DigestView>('videos')
  const [loading, setLoading] = useState(true)
  const [localOnly, setLocalOnly] = useState(false)
  const [localOnlyReason, setLocalOnlyReason] = useState('')
  const [walletFilter, setWalletFilter] = useState(false)
  const [loadError, setLoadError] = useState<string | null>(null)

  const fetchVideos = useCallback(async (wallet: boolean, signal?: AbortSignal) => {
    const qs = new URLSearchParams()
    if (wallet) qs.set('wallet_relevant', 'true')
    const query = qs.toString() ? `?${qs.toString()}` : ''
    const data = await requestJson<DigestVideosResponse | LocalOnlyUnavailable>(
      `/api/digest/videos${query}`,
      { signal },
    )
    if (isUnavailable(data)) {
      setLocalOnly(true)
      setLocalOnlyReason(typeof data.reason === 'string' ? data.reason : 'local-only')
      return
    }
    setVideos(data.items)
  }, [])

  const fetchAnalysts = useCallback(async (signal?: AbortSignal) => {
    const data = await requestJson<DigestAnalystsResponse | LocalOnlyUnavailable>(
      '/api/digest/analysts',
      { signal },
    )
    if (isUnavailable(data)) return
    setAnalysts(data.items)
  }, [])

  const fetchAll = useCallback(async (wallet: boolean, signal?: AbortSignal) => {
    setLoading(true)
    setLoadError(null)
    try {
      await Promise.all([
        fetchVideos(wallet, signal),
        fetchAnalysts(signal),
      ])
    } catch (e) {
      if (e instanceof Error && e.name === 'AbortError') return
      setLoadError(e instanceof Error ? e.message : 'Digest load failed')
    } finally {
      setLoading(false)
    }
  }, [fetchVideos, fetchAnalysts])

  useEffect(() => {
    const controller = new AbortController()
    fetchAll(false, controller.signal)
    return () => controller.abort()
  }, [fetchAll])

  const {
    isRefreshing: pulling,
    result: pullResult,
    error: pullError,
    refresh: handlePullNow,
  } = useRefreshJob<PullResult>({
    start: async (signal) => {
      const created = await requestJson<DigestRefreshCreatedResponse | LocalOnlyUnavailable>(
        '/api/digest/youtube/refresh',
        { method: 'POST', signal },
      )
      return isUnavailable(created)
        ? {
            unavailableReason:
              typeof created.reason === 'string' ? created.reason : 'Not available',
          }
        : { jobId: created.job_id }
    },
    loadStatus: (jobId, signal) => requestJson<PullResult>(
      `/api/digest/refresh/${encodeURIComponent(jobId)}`,
      { signal },
    ),
    isTerminal: (result) => result.status === 'done' || result.status === 'error',
    isSuccessful: (result) => result.status === 'done',
    onSuccess: (_result, signal) => fetchAll(walletFilter, signal),
    terminalError: (result) => formatPullErrors(result.errors) || 'Refresh error',
    formatError: (error) => (
      error instanceof ApiError && error.status === 409
        ? 'a refresh is already running'
        : error instanceof Error ? error.message : 'Pull failed'
    ),
  })

  async function handleWalletToggle() {
    const next = !walletFilter
    setWalletFilter(next)
    await fetchVideos(next)
  }

  if (!loading && localOnly) {
    return (
      <div
        className="flex flex-col items-center justify-center h-full text-center px-6"
        data-testid="digest-page"
      >
        <EmptyState
          title="Analyst Digest"
          description={`Digest is local-only — unavailable in the cloud deployment.${localOnlyReason && localOnlyReason !== 'local-only' ? ` (${localOnlyReason})` : ''}`}
          data-testid="local-only-message"
        />
      </div>
    )
  }

  return (
    <div className="flex flex-col h-full" data-testid="digest-page">
      <Section dividers={['bottom']} padding={4}>
        <div className="flex items-center justify-between">
          <Heading level={3}>Analyst Digest</Heading>
          <div className="flex items-center gap-2">
            {activeView === 'videos' && (
              <Button
                label="★ Wallet only"
                variant={walletFilter ? 'secondary' : 'ghost'}
                onClick={handleWalletToggle}
                data-testid="wallet-filter-toggle"
              />
            )}
            <Button
              label={pulling ? 'Pulling…' : 'Pull now'}
              variant="ghost"
              isDisabled={pulling}
              isLoading={pulling}
              onClick={() => void handlePullNow()}
              data-testid="pull-now-button"
            />
          </div>
        </div>
      </Section>

      <div className="px-6 pt-2">
        <TabList
          value={activeView}
          onChange={(value) => setActiveView(value as DigestView)}
          size="sm"
          hasDivider
          aria-label="Analyst digest views"
        >
          <Tab
            value="videos"
            label="Per-video summaries"
            data-testid="digest-tab-videos"
          />
          <Tab
            value="creators"
            label="Creator reports"
            data-testid="digest-tab-creators"
          />
        </TabList>
      </div>

      {pullError && (
        <Banner
          status="error"
          title={pullError}
          container="section"
          data-testid="pull-error"
        />
      )}

      {loadError && (
        <Banner
          status="error"
          title="Digest data could not be loaded"
          description={loadError}
          container="section"
          data-testid="digest-load-error"
        />
      )}

      {pullResult?.status === 'done' && pullResult.counts && (
        <Banner
          status="success"
          title={`Pull complete: ${formatPullCounts(pullResult.counts)}`}
          container="section"
          data-testid="pull-counts"
        />
      )}

      <div className="flex-1 overflow-auto px-6 py-4 space-y-8">
        <PageContainer className="space-y-8">
          {loading ? (
            <div className="flex items-center gap-2 text-secondary text-sm">
              <Spinner />
            </div>
          ) : (
            activeView === 'videos' ? (
              <DigestVideoSection videos={videos} walletFilter={walletFilter} />
            ) : (
              <DigestAnalystDataroma analysts={analysts} videos={videos} />
            )
          )}
        </PageContainer>
      </div>
    </div>
  )
}
