import { useEffect, useState } from 'react'
import { Badge } from '@astryxdesign/core/Badge'
import { Banner } from '@astryxdesign/core/Banner'
import { Button } from '@astryxdesign/core/Button'
import { Card } from '@astryxdesign/core/Card'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Heading } from '@astryxdesign/core/Heading'
import { Text } from '@astryxdesign/core/Text'
import type { TickerTag, VideoItem } from './digestTypes'
import { DigestVideoEmbed } from './DigestVideoEmbed'
import MarkdownRenderer from '../common/MarkdownRenderer'
import { requestJson } from '../../api/client'

type BadgeVariant = 'neutral' | 'success' | 'error' | 'warning'

function stanceToBadgeVariant(stance: string): BadgeVariant {
  const s = stance.toLowerCase()
  if (s === 'bullish') return 'success'
  if (s === 'bearish') return 'error'
  if (s === 'mixed') return 'warning'
  return 'neutral'
}

function relativeTime(iso: string): string {
  const ms = Date.now() - new Date(iso).getTime()
  const mins = Math.floor(ms / 60_000)
  if (mins < 1) return 'just now'
  if (mins < 60) return `${mins} min ago`
  const hrs = Math.floor(mins / 60)
  if (hrs < 24) return `${hrs} hr ago`
  return `${Math.floor(hrs / 24)} d ago`
}

function TickerChip({ tag }: { tag: TickerTag }) {
  return (
    <Badge
      variant={stanceToBadgeVariant(tag.stance ?? 'neutral')}
      data-testid="ticker-chip"
      label={
        <>
          {tag.ticker}
          {tag.held && tag.matched_symbol && (
            <span data-testid="wallet-badge"> · {tag.matched_symbol}</span>
          )}
        </>
      }
    />
  )
}

function VideoCard({ video }: { video: VideoItem }) {
  const [current, setCurrent] = useState(video)
  const [retrying, setRetrying] = useState(false)
  const [retryFailed, setRetryFailed] = useState(false)
  useEffect(() => {
    setCurrent(video)
  }, [video])

  const bullets = current.report?.bullets?.bullets ?? []
  const headline =
    current.report?.bullets?.status === 'ok'
      ? current.report.bullets.headline
      : null
  const isError =
    current.report?.bullets?.status === 'error' ||
    current.report?.overall_stance === 'error'
  const isPartial = current.report?.bullets?.partial === true

  async function handleRetry() {
    if (retrying) return
    setRetrying(true)
    setRetryFailed(false)
    try {
      const data = await requestJson<VideoItem & { available?: boolean }>(
        `/api/digest/videos/${encodeURIComponent(current.video_id)}/resummarize`,
        { method: 'POST' },
      )
      if (data.available === false) {
        setRetryFailed(true)
        return
      }
      setCurrent(data)
    } catch {
      setRetryFailed(true)
    } finally {
      setRetrying(false)
    }
  }

  return (
    <Card padding={4} data-testid="video-card">
      <DigestVideoEmbed video={current} />

      <div className="flex items-start justify-between gap-2 mt-2">
        <div className="flex-1 min-w-0">
          <Heading level={5} textWrap="wrap">
            {current.title ?? current.video_id}
          </Heading>
          <p className="text-sm text-secondary mt-0.5">
            {current.channel_name ?? current.channel_id}
            {current.published_at && <> · {relativeTime(current.published_at)}</>}
          </p>
        </div>
        {current.wallet_relevant && <Badge variant="info" label="Wallet" />}
      </div>

      {isError ? (
        <Banner
          status="error"
          title="Summary failed"
          data-testid="summary-error"
          endContent={
            <Button
              label={retrying ? 'Retrying…' : retryFailed ? 'Retry failed — try again' : 'Retry'}
              variant="secondary"
              size="sm"
              isDisabled={retrying}
              isLoading={retrying}
              onClick={handleRetry}
              data-testid="summary-retry"
            />
          }
        />
      ) : bullets.length > 0 ? (
        <div data-testid="bullets-list" className="mt-1">
          {headline && (
            <Text as="p" type="large" weight="semibold" data-testid="video-headline" className="mb-1">
              {headline}
            </Text>
          )}
          <MarkdownRenderer content={bullets.map((b) => `- ${b}`).join('\n')} />
        </div>
      ) : current.report?.summary ? (
        <p className="text-sm text-secondary mt-1" data-testid="summary-fallback">
          {current.report.summary}
        </p>
      ) : null}

      {isPartial && !isError && (
        <Badge variant="warning" label="Partial" data-testid="partial-badge" />
      )}

      {current.tickers.length > 0 && (
        <div className="flex flex-wrap gap-1.5 mt-2" data-testid="tickers-row">
          {current.tickers.map((t, i) => (
            <TickerChip key={i} tag={t} />
          ))}
        </div>
      )}
    </Card>
  )
}

interface Props {
  videos: VideoItem[]
  walletFilter: boolean
}

export function DigestVideoSection({ videos, walletFilter }: Props) {
  return (
    <section aria-label="Per-video reports">
      <p className="text-xs text-secondary uppercase tracking-wider mb-3" aria-hidden="true">
        Per-video reports
        {walletFilter && (
          <> · <Badge variant="info" label="Wallet only" /></>
        )}
      </p>
      {videos.length === 0 ? (
        <EmptyState title="No video reports yet." />
      ) : (
        <div className="grid gap-3 sm:grid-cols-2" data-testid="videos-grid">
          {videos.map((v) => (
            <VideoCard key={v.video_id} video={v} />
          ))}
        </div>
      )}
    </section>
  )
}
