import { useState, useEffect, useCallback, useRef } from 'react'
import { RefreshCw, WalletCards } from 'lucide-react'
import { Banner } from '@astryxdesign/core/Banner'
import { Button } from '@astryxdesign/core/Button'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Heading } from '@astryxdesign/core/Heading'
import { Icon } from '@astryxdesign/core/Icon'
import { Section } from '@astryxdesign/core/Section'
import { Spinner } from '@astryxdesign/core/Spinner'
import { HStack, StackItem, VStack } from '@astryxdesign/core/Stack'
import { Text } from '@astryxdesign/core/Text'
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
import { pollUntil } from '../api/polling'

const POLL_INTERVAL_MS = 2000
const POLL_TIMEOUT_MS = 10 * 60 * 1000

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

export default function DigestPage() {
  const [videos, setVideos] = useState<VideoItem[]>([])
  const [analysts, setAnalysts] = useState<AnalystItem[]>([])
  const [loading, setLoading] = useState(true)
  const [localOnly, setLocalOnly] = useState(false)
  const [localOnlyReason, setLocalOnlyReason] = useState('')
  const [walletFilter, setWalletFilter] = useState(false)
  const [pulling, setPulling] = useState(false)
  const [pullResult, setPullResult] = useState<PullResult | null>(null)
  const [pullError, setPullError] = useState<string | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const pullControllerRef = useRef<AbortController | null>(null)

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
    return () => {
      controller.abort()
      pullControllerRef.current?.abort()
    }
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
    const controller = new AbortController()
    pullControllerRef.current?.abort()
    pullControllerRef.current = controller
    try {
      const postJson = await requestJson<DigestRefreshCreatedResponse | LocalOnlyUnavailable>('/api/digest/youtube/refresh', {
        method: 'POST',
        signal: controller.signal,
      })
      if (isUnavailable(postJson)) {
        setPullError(typeof postJson.reason === 'string' ? postJson.reason : 'Not available')
        return
      }
      const jobId = postJson.job_id
      const result = await pollUntil({
        load: (signal) => requestJson<PullResult>(
          `/api/digest/refresh/${encodeURIComponent(jobId)}`,
          { signal },
        ),
        isTerminal: (value) => value.status === 'done' || value.status === 'error',
        intervalMs: POLL_INTERVAL_MS,
        timeoutMs: POLL_TIMEOUT_MS,
        signal: controller.signal,
      })
      setPullResult(result)
      if (result.status === 'done') { await fetchAll(walletFilter, controller.signal) }
      else { setPullError(formatPullErrors(result.errors) || 'Refresh error') }
    } catch (e) {
      if (e instanceof Error && e.name === 'AbortError') return
      setPullError(
        e instanceof ApiError && e.status === 409
          ? 'a refresh is already running'
          : e instanceof Error ? e.message : 'Pull failed',
      )
    } finally {
      if (pullControllerRef.current === controller) pullControllerRef.current = null
      setPulling(false)
    }
  }

  if (!loading && localOnly) {
    return (
      <VStack height="100%" hAlign="center" vAlign="center" padding={6} data-testid="digest-page">
        <EmptyState
          title="Analyst Digest"
          description={`Digest is local-only — unavailable in the cloud deployment.${localOnlyReason && localOnlyReason !== 'local-only' ? ` (${localOnlyReason})` : ''}`}
          data-testid="local-only-message"
        />
      </VStack>
    )
  }

  return (
    <VStack height="100%" gap={0} data-testid="digest-page">
      <Section dividers={['bottom']} padding={4}>
        <HStack hAlign="between" vAlign="center" gap={4} wrap="wrap">
          <VStack gap={0.5}>
            <Heading level={3}>Analyst Digest</Heading>
            <Text type="supporting" color="secondary">
              Compare one YouTube channel at a time and use the trend as research context, not advice.
            </Text>
          </VStack>
          <HStack gap={2} vAlign="center">
            <Button
              label="Wallet only"
              icon={<Icon icon={WalletCards} size="sm" />}
              variant={walletFilter ? 'secondary' : 'ghost'}
              onClick={handleWalletToggle}
              data-testid="wallet-filter-toggle"
            />
            <Button
              label={pulling ? 'Pulling' : 'Pull now'}
              icon={<Icon icon={RefreshCw} size="sm" />}
              variant="ghost"
              isDisabled={pulling}
              isLoading={pulling}
              onClick={handlePullNow}
              data-testid="pull-now-button"
            />
          </HStack>
        </HStack>
      </Section>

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

      <StackItem size="fill" isScrollable>
        <PageContainer className="px-6 py-4">
          {loading ? (
            <HStack gap={2} vAlign="center">
              <Spinner />
              <Text type="supporting" color="secondary">Loading analyst reports</Text>
            </HStack>
          ) : (
            <DigestVideoSection
              videos={videos}
              analysts={analysts}
              walletFilter={walletFilter}
            />
          )}
        </PageContainer>
      </StackItem>
    </VStack>
  )
}
