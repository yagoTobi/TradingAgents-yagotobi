import { useEffect, useState } from 'react'
import { Card } from '@astryxdesign/core/Card'
import { Divider } from '@astryxdesign/core/Divider'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { HStack } from '@astryxdesign/core/HStack'
import { List, ListItem } from '@astryxdesign/core/List'
import { MetadataList, MetadataListItem } from '@astryxdesign/core/MetadataList'
import { Tab, TabList } from '@astryxdesign/core/TabList'
import { Text } from '@astryxdesign/core/Text'
import { VStack } from '@astryxdesign/core/VStack'
import { Badge } from '@astryxdesign/core/Badge'
import { Heading } from '@astryxdesign/core/Heading'
import MarkdownRenderer from '../common/MarkdownRenderer'
import type { AnalystItem, VideoItem } from './digestTypes'
import { formatRelativeTime } from '../../utils/relativeTime'

interface Props {
  analysts: AnalystItem[]
  videos: VideoItem[]
}

type ReportStance = 'bullish' | 'bearish' | 'mixed' | 'neutral' | 'unknown' | 'error'

const STANCE_ORDER: ReportStance[] = [
  'bullish',
  'bearish',
  'mixed',
  'neutral',
  'unknown',
  'error',
]

function reportStance(video: VideoItem): ReportStance {
  const stance = video.report?.overall_stance?.toLowerCase()
  if (stance === 'bullish' || stance === 'bearish' || stance === 'mixed' || stance === 'neutral') {
    return stance
  }
  return stance === 'error' ? 'error' : 'unknown'
}

function stanceVariant(stance: ReportStance): 'neutral' | 'success' | 'error' | 'warning' {
  if (stance === 'bullish') return 'success'
  if (stance === 'bearish' || stance === 'error') return 'error'
  if (stance === 'mixed') return 'warning'
  return 'neutral'
}

function videoTimestamp(video: VideoItem): number {
  const timestamp = Date.parse(video.published_at ?? '')
  return Number.isNaN(timestamp) ? 0 : timestamp
}

function videoDate(video: VideoItem): string {
  return video.published_at?.slice(0, 10) ?? 'Date unavailable'
}

function videoInsight(video: VideoItem): string {
  const bullets = video.report?.bullets
  if (bullets?.status === 'ok') {
    return bullets.headline ?? bullets.bullets[0] ?? video.report?.summary ?? 'No summary detail available.'
  }
  return video.report?.summary ?? 'No summary detail available.'
}

function videoTickers(video: VideoItem): string | null {
  const tickers = [...new Set(video.tickers.map((ticker) => ticker.ticker))]
  return tickers.length > 0 ? tickers.join(' · ') : null
}

function tallyTickers(videos: VideoItem[]): Array<{ ticker: string; mentions: number }> {
  const counts = new Map<string, number>()
  for (const video of videos) {
    for (const ticker of new Set(video.tickers.map((item) => item.ticker))) {
      counts.set(ticker, (counts.get(ticker) ?? 0) + 1)
    }
  }
  return [...counts.entries()]
    .map(([ticker, mentions]) => ({ ticker, mentions }))
    .sort((a, b) => b.mentions - a.mentions || a.ticker.localeCompare(b.ticker))
    .slice(0, 8)
}

function CreatorReportFallback({ analyst }: { analyst: AnalystItem }) {
  return (
    <Card padding={5} variant="muted" data-testid="creator-report-fallback">
      <VStack gap={2}>
        <Heading level={5}>Saved creator report</Heading>
        <Text type="supporting" color="secondary">
          The current page has no matching individual-video records for this creator, so this saved rolling report is shown instead.
        </Text>
        <MarkdownRenderer content={analyst.rolling_summary ?? ''} />
      </VStack>
    </Card>
  )
}

function CreatorReportHero({
  analyst,
  videos,
}: {
  analyst: AnalystItem
  videos: VideoItem[]
}) {
  const stanceCounts = STANCE_ORDER
    .map((stance) => ({
      stance,
      count: videos.filter((video) => reportStance(video) === stance).length,
    }))
    .filter(({ count }) => count > 0)
  const topTickers = tallyTickers(videos)
  const lastVideo = videos[0]
  const windowSize = analyst.window_n ?? 10

  return (
    <Card padding={6} data-testid="creator-report-hero">
      <VStack gap={5}>
        <HStack hAlign="between" vAlign="start" gap={4} wrap="wrap">
          <VStack gap={1}>
            <Text type="supporting" color="secondary">Creator research</Text>
            <Heading level={4} data-testid="analyst-name">
              {analyst.channel_name ?? analyst.channel_id}
            </Heading>
            <Text type="supporting" color="secondary">
              {analyst.channel_name ? analyst.channel_id : 'YouTube creator'}
            </Text>
          </VStack>
          <VStack gap={1}>
            <Text type="supporting" color="secondary">Observed stance mix</Text>
            <HStack gap={1} wrap="wrap" data-testid="creator-stance-summary">
              {stanceCounts.map(({ stance, count }) => (
                <Badge
                  key={stance}
                  variant={stanceVariant(stance)}
                  label={`${count} ${stance}`}
                />
              ))}
            </HStack>
          </VStack>
        </HStack>

        <Divider />

        <MetadataList columns="multi" data-testid="creator-report-metadata">
          <MetadataListItem label="Rolling window">{windowSize} videos</MetadataListItem>
          <MetadataListItem label="Observed reports">{videos.length} loaded</MetadataListItem>
          <MetadataListItem label="Last video">{videoDate(lastVideo)}</MetadataListItem>
          <MetadataListItem label="Updated">
            {analyst.updated_at ? formatRelativeTime(analyst.updated_at) : 'Unknown'}
          </MetadataListItem>
        </MetadataList>

        {topTickers.length > 0 && (
          <>
            <Divider />
            <VStack gap={2}>
              <Text type="label" weight="semibold">Most-mentioned tickers</Text>
              <HStack gap={1} wrap="wrap" data-testid="creator-ticker-coverage">
                {topTickers.map(({ ticker, mentions }) => (
                  <Badge key={ticker} variant="neutral" label={`${ticker} · ${mentions}`} />
                ))}
              </HStack>
            </VStack>
          </>
        )}
      </VStack>
    </Card>
  )
}

function CreatorVideoReports({ videos }: { videos: VideoItem[] }) {
  return (
    <section aria-labelledby="creator-video-reports-heading">
      <VStack gap={3}>
        <VStack gap={0.5}>
          <Heading level={5} id="creator-video-reports-heading">Latest video reports</Heading>
          <Text type="supporting" color="secondary">
            Newest first. Each entry is the structured summary behind the rolling creator report.
          </Text>
        </VStack>
        <List
          density="spacious"
          hasDividers
          data-testid="creator-video-reports"
        >
          {videos.map((video) => {
            const tickers = videoTickers(video)
            const stance = reportStance(video)
            return (
              <ListItem
                key={video.video_id}
                label={
                  <VStack gap={0.5}>
                    <Text type="label" weight="semibold">
                      {video.title ?? video.video_id}
                    </Text>
                    <Text type="supporting" color="secondary">
                      {videoInsight(video)}
                    </Text>
                  </VStack>
                }
                description={
                  tickers ? (
                    <Text type="supporting" color="secondary">
                      Tickers: {tickers}
                    </Text>
                  ) : undefined
                }
                endContent={
                  <VStack gap={1} align="end">
                    <Badge variant={stanceVariant(stance)} label={stance} />
                    <Text type="supporting" color="secondary">{videoDate(video)}</Text>
                  </VStack>
                }
                data-testid={`creator-video-report-${video.video_id}`}
              />
            )
          })}
        </List>
      </VStack>
    </section>
  )
}

export function DigestAnalystDataroma({ analysts, videos }: Props) {
  const [activeChannelId, setActiveChannelId] = useState<string | null>(analysts[0]?.channel_id ?? null)

  useEffect(() => {
    if (!analysts.some((analyst) => analyst.channel_id === activeChannelId)) {
      setActiveChannelId(analysts[0]?.channel_id ?? null)
    }
  }, [activeChannelId, analysts])

  const activeAnalyst = analysts.find((analyst) => analyst.channel_id === activeChannelId) ?? analysts[0]
  const recentVideos = activeAnalyst
    ? videos
      .filter((video) => video.channel_id === activeAnalyst.channel_id && video.report != null)
      .sort((a, b) => videoTimestamp(b) - videoTimestamp(a))
      .slice(0, activeAnalyst.window_n ?? 10)
    : []

  return (
    <section aria-label="Creator reports">
      {analysts.length === 0 || !activeAnalyst ? (
        <EmptyState title="No creator reports yet." />
      ) : (
        <>
          <p className="text-xs text-secondary uppercase tracking-wider mb-3" aria-hidden="true">
            Latest creator reports
          </p>
          <div className="overflow-x-auto">
            <TabList
              value={activeAnalyst.channel_id}
              onChange={setActiveChannelId}
              size="sm"
              hasDivider
              aria-label="Creator reports"
            >
              {analysts.map((analyst) => (
                <Tab
                  key={analyst.channel_id}
                  value={analyst.channel_id}
                  label={analyst.channel_name ?? analyst.channel_id}
                  data-testid={`creator-tab-${analyst.channel_id}`}
                />
              ))}
            </TabList>
          </div>
          {recentVideos.length > 0 ? (
            <VStack gap={6} data-testid="analyst-card">
              <CreatorReportHero analyst={activeAnalyst} videos={recentVideos} />
              <CreatorVideoReports videos={recentVideos} />
            </VStack>
          ) : (
            <CreatorReportFallback analyst={activeAnalyst} />
          )}
        </>
      )}
    </section>
  )
}
