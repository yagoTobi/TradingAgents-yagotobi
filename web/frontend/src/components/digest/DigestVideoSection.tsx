import { Badge } from '@astryxdesign/core/Badge'
import { Banner } from '@astryxdesign/core/Banner'
import { Card } from '@astryxdesign/core/Card'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Heading } from '@astryxdesign/core/Heading'
import { List, ListItem } from '@astryxdesign/core/List'
import type { TickerTag, VideoItem } from './digestTypes'
import { DigestVideoEmbed } from './DigestVideoEmbed'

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
      variant={stanceToBadgeVariant(tag.stance)}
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
  const bullets = video.report?.bullets?.bullets ?? []
  const isError =
    video.report?.bullets?.status === 'error' ||
    video.report?.overall_stance === 'error'
  const isPartial = video.report?.bullets?.partial === true

  return (
    <Card padding={4} data-testid="video-card">
      <DigestVideoEmbed video={video} />

      <div className="flex items-start justify-between gap-2 mt-2">
        <div className="flex-1 min-w-0">
          <Heading level={5} textWrap="wrap">
            {video.title}
          </Heading>
          <p className="text-sm text-secondary mt-0.5">
            {video.channel_name ?? video.channel_id}
            {video.published_at && <> · {relativeTime(video.published_at)}</>}
          </p>
        </div>
        {video.wallet_relevant && <Badge variant="info" label="Wallet" />}
      </div>

      {isError ? (
        <div data-testid="summary-error">
          <Banner status="error" title="Summary failed" />
        </div>
      ) : bullets.length > 0 ? (
        <div data-testid="bullets-list" className="mt-1">
          <List density="compact" listStyle="disc">
            {bullets.map((b, i) => (
              <ListItem key={i} label={b} />
            ))}
          </List>
        </div>
      ) : video.report?.summary ? (
        <p className="text-sm text-secondary mt-1" data-testid="summary-fallback">
          {video.report.summary}
        </p>
      ) : null}

      {isPartial && !isError && (
        <Badge variant="warning" label="Partial" data-testid="partial-badge" />
      )}

      {video.tickers.length > 0 && (
        <div className="flex flex-wrap gap-1.5 mt-2" data-testid="tickers-row">
          {video.tickers.map((t, i) => (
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
