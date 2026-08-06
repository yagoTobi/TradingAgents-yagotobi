import { useState, useEffect, useCallback } from 'react'
import { Banner } from '@astryxdesign/core/Banner'
import { Button } from '@astryxdesign/core/Button'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Heading } from '@astryxdesign/core/Heading'
import { Section } from '@astryxdesign/core/Section'
import { Spinner } from '@astryxdesign/core/Spinner'
import { DigestAnalystDataroma } from '../components/digest/DigestAnalystDataroma'
import { DigestVideoSection } from '../components/digest/DigestVideoSection'
import type { AnalystItem, DataromaItem, PullResult, VideoItem } from '../components/digest/digestTypes'
import { PageContainer } from '../components/layout/PageContainer'

const API_BASE = import.meta.env.VITE_API_BASE ?? ''
const POLL_INTERVAL_MS = 2000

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

export default function DigestPage() {
  const [videos, setVideos] = useState<VideoItem[]>([])
  const [analysts, setAnalysts] = useState<AnalystItem[]>([])
  const [dataroma, setDataroma] = useState<DataromaItem[]>([])
  const [loading, setLoading] = useState(true)
  const [localOnly, setLocalOnly] = useState(false)
  const [localOnlyReason, setLocalOnlyReason] = useState('')
  const [walletFilter, setWalletFilter] = useState(false)
  const [pulling, setPulling] = useState(false)
  const [pullResult, setPullResult] = useState<PullResult | null>(null)
  const [pullError, setPullError] = useState<string | null>(null)

  const fetchVideos = useCallback(async (wallet: boolean) => {
    const qs = new URLSearchParams()
    if (wallet) qs.set('wallet_relevant', 'true')
    const query = qs.toString() ? `?${qs.toString()}` : ''
    const r = await fetch(`${API_BASE}/api/digest/videos${query}`)
    const data = await r.json() as Record<string, unknown>
    if (data.available === false) {
      setLocalOnly(true)
      setLocalOnlyReason(typeof data.reason === 'string' ? data.reason : 'local-only')
      return
    }
    setVideos(Array.isArray(data.items) ? (data.items as VideoItem[]) : [])
  }, [])

  const fetchAnalysts = useCallback(async () => {
    const r = await fetch(`${API_BASE}/api/digest/analysts`)
    const data = await r.json() as Record<string, unknown>
    if (data.available === false) return
    setAnalysts(Array.isArray(data.items) ? (data.items as AnalystItem[]) : [])
  }, [])

  const fetchDataroma = useCallback(async () => {
    const r = await fetch(`${API_BASE}/api/digest/dataroma`)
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

  useEffect(() => { fetchAll(false) }, [fetchAll])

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
      const postRes = await fetch(`${API_BASE}/api/digest/refresh`, { method: 'POST' })
      const postJson = await postRes.json() as Record<string, unknown>
      if (postRes.status === 409) { setPullError('a refresh is already running'); return }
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
      if (result.status === 'done') { await fetchAll(walletFilter) }
      else { setPullError(result.errors?.join('; ') ?? 'Refresh error') }
    } catch (e) {
      setPullError(e instanceof Error ? e.message : 'Pull failed')
    } finally {
      setPulling(false)
    }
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
            <Button
              label="★ Wallet only"
              variant={walletFilter ? 'secondary' : 'ghost'}
              onClick={handleWalletToggle}
              data-testid="wallet-filter-toggle"
            />
            <Button
              label={pulling ? 'Pulling…' : 'Pull now'}
              variant="ghost"
              isDisabled={pulling}
              isLoading={pulling}
              onClick={handlePullNow}
              data-testid="pull-now-button"
            />
          </div>
        </div>
      </Section>

      {pullError && (
        <Banner
          status="error"
          title={pullError}
          container="section"
          data-testid="pull-error"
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
            <>
              <DigestVideoSection videos={videos} walletFilter={walletFilter} />
              <DigestAnalystDataroma analysts={analysts} dataroma={dataroma} />
            </>
          )}
        </PageContainer>
      </div>
    </div>
  )
}
