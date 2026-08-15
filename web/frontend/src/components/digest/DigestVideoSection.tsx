import { useEffect, useMemo, useState } from 'react'
import { Badge } from '@astryxdesign/core/Badge'
import { Banner } from '@astryxdesign/core/Banner'
import { Button } from '@astryxdesign/core/Button'
import { Card } from '@astryxdesign/core/Card'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Grid } from '@astryxdesign/core/Grid'
import { Heading } from '@astryxdesign/core/Heading'
import { Section } from '@astryxdesign/core/Section'
import { HStack, StackItem, VStack } from '@astryxdesign/core/Stack'
import { Tab, TabList } from '@astryxdesign/core/TabList'
import { Text } from '@astryxdesign/core/Text'
import type { AnalystItem, TickerTag, VideoItem } from './digestTypes'
import { DigestAnalystDataroma } from './DigestAnalystDataroma'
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
  const label = tag.held && tag.matched_symbol
    ? `${tag.ticker} · ${tag.matched_symbol}`
    : tag.ticker
  return (
    <Badge
      variant={stanceToBadgeVariant(tag.stance ?? 'neutral')}
      data-testid="ticker-chip"
      label={label}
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
      <VStack gap={3}>
        <DigestVideoEmbed video={current} />

        <HStack hAlign="between" vAlign="start" gap={2}>
          <StackItem size="fill">
            <VStack gap={0.5}>
              <Heading level={5} textWrap="wrap">
                {current.title ?? current.video_id}
              </Heading>
              <Text type="supporting" color="secondary">
                {current.published_at ? relativeTime(current.published_at) : 'Publication date unavailable'}
              </Text>
            </VStack>
          </StackItem>
          {current.wallet_relevant && <Badge variant="info" label="Wallet" />}
        </HStack>

        {isError ? (
          <Banner
            status="error"
            title="Summary failed"
            data-testid="summary-error"
            endContent={
              <Button
                label={retrying ? 'Retrying' : retryFailed ? 'Try again' : 'Retry'}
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
          <VStack gap={1} data-testid="bullets-list">
            {headline && (
              <Text as="p" type="large" weight="semibold" data-testid="video-headline">
                {headline}
              </Text>
            )}
            <MarkdownRenderer content={bullets.map((b) => `- ${b}`).join('\n')} />
          </VStack>
        ) : current.report?.summary ? (
          <Text type="supporting" color="secondary" data-testid="summary-fallback">
            {current.report.summary}
          </Text>
        ) : null}

        {isPartial && !isError && (
          <HStack>
            <Badge variant="warning" label="Partial" data-testid="partial-badge" />
          </HStack>
        )}

        {current.tickers.length > 0 && (
          <HStack gap={1.5} wrap="wrap" data-testid="tickers-row">
            {current.tickers.map((tag) => (
              <TickerChip key={`${tag.ticker}-${tag.stance ?? 'neutral'}`} tag={tag} />
            ))}
          </HStack>
        )}
      </VStack>
    </Card>
  )
}

interface ChannelOption {
  id: string
  name: string
  videoCount: number
}

interface Props {
  videos: VideoItem[]
  analysts?: AnalystItem[]
  walletFilter: boolean
}

function channelOptions(videos: VideoItem[], analysts: AnalystItem[]): ChannelOption[] {
  const analystNames = new Map(
    analysts.map((analyst) => [analyst.channel_id, analyst.channel_name ?? analyst.channel_id]),
  )
  const options = new Map<string, ChannelOption>()
  for (const video of videos) {
    const channelId = video.channel_id ?? 'unknown-channel'
    const current = options.get(channelId)
    if (current) {
      current.videoCount += 1
      continue
    }
    options.set(channelId, {
      id: channelId,
      name: video.channel_name ?? analystNames.get(channelId) ?? channelId,
      videoCount: 1,
    })
  }
  return [...options.values()]
}

export function DigestVideoSection({ videos, analysts = [], walletFilter }: Props) {
  const channels = useMemo(() => channelOptions(videos, analysts), [videos, analysts])
  const [selectedChannelId, setSelectedChannelId] = useState('')

  useEffect(() => {
    if (channels.length === 0) {
      setSelectedChannelId('')
      return
    }
    if (!channels.some((channel) => channel.id === selectedChannelId)) {
      setSelectedChannelId(channels[0].id)
    }
  }, [channels, selectedChannelId])

  const selectedChannel = channels.find((channel) => channel.id === selectedChannelId)
    ?? channels[0]
  const selectedVideos = selectedChannel
    ? videos.filter((video) => (video.channel_id ?? 'unknown-channel') === selectedChannel.id)
    : []
  const selectedAnalyst = selectedChannel
    ? analysts.find((analyst) => analyst.channel_id === selectedChannel.id)
    : undefined

  return (
    <VStack as="section" gap={5} aria-label="YouTube analyst reports">
      <HStack hAlign="between" vAlign="end" gap={4} wrap="wrap">
        <VStack gap={0.5}>
          <Heading level={4}>YouTube channels</Heading>
          <Text type="supporting" color="secondary">
            Select a channel to compare its recent view and reports without mixing analysts together.
          </Text>
        </VStack>
        {walletFilter && (
          <Text type="supporting" color="secondary">
            Showing wallet-relevant reports only
          </Text>
        )}
      </HStack>

      {channels.length === 0 ? (
        <EmptyState
          title={walletFilter ? 'No wallet-relevant video reports yet.' : 'No video reports yet.'}
        />
      ) : (
        <>
          <Section padding={0}>
            <TabList
              value={selectedChannel?.id ?? ''}
              onChange={setSelectedChannelId}
              size="sm"
              hasDivider
              data-testid="channel-tabs"
            >
              {channels.map((channel) => (
                <Tab
                  key={channel.id}
                  value={channel.id}
                  label={channel.name}
                  endContent={<Badge variant="neutral" label={channel.videoCount} />}
                />
              ))}
            </TabList>
          </Section>

          <DigestAnalystDataroma
            analyst={selectedAnalyst}
            channelName={selectedChannel?.name ?? 'Selected channel'}
          />

          <VStack gap={3}>
            <HStack hAlign="between" vAlign="center" gap={3} wrap="wrap">
              <Heading level={4}>Latest reports</Heading>
              <Text type="supporting" color="secondary">
                {selectedVideos.length} {selectedVideos.length === 1 ? 'video' : 'videos'}
              </Text>
            </HStack>
            <Grid
              columns={{ minWidth: 320, max: 2, repeat: 'fit' }}
              gap={3}
              data-testid="videos-grid"
            >
              {selectedVideos.map((video) => (
                <VideoCard key={video.video_id} video={video} />
              ))}
            </Grid>
          </VStack>
        </>
      )}
    </VStack>
  )
}
