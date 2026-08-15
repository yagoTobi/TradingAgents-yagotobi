import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Heading } from '@astryxdesign/core/Heading'
import { Section } from '@astryxdesign/core/Section'
import { HStack, VStack } from '@astryxdesign/core/Stack'
import { Text } from '@astryxdesign/core/Text'
import MarkdownRenderer from '../common/MarkdownRenderer'
import type { AnalystItem } from './digestTypes'

function relativeTime(iso: string): string {
  const ms = Date.now() - new Date(iso).getTime()
  const mins = Math.floor(ms / 60_000)
  if (mins < 1) return 'just now'
  if (mins < 60) return `${mins} min ago`
  const hrs = Math.floor(mins / 60)
  if (hrs < 24) return `${hrs} hr ago`
  return `${Math.floor(hrs / 24)} d ago`
}

interface Props {
  analyst?: AnalystItem
  channelName: string
}

export function DigestAnalystDataroma({ analyst, channelName }: Props) {
  return (
    <Section
      variant="muted"
      padding={4}
      data-testid="analyst-card"
      aria-label={`${channelName} trend analysis`}
    >
      <VStack gap={3}>
        <HStack hAlign="between" vAlign="start" gap={4} wrap="wrap">
          <VStack gap={0.5}>
            <Text type="label" size="xsm" weight="semibold" color="secondary">
              Channel trend
            </Text>
            <Heading level={4} data-testid="analyst-name">
              {channelName}
            </Heading>
          </VStack>
          {analyst && (
            <Text type="supporting" color="secondary">
              Latest {analyst.window_n ?? 0} available videos
              {analyst.updated_at ? ` · updated ${relativeTime(analyst.updated_at)}` : ''}
            </Text>
          )}
        </HStack>

        {analyst?.rolling_summary ? (
          <VStack gap={2} data-testid="rolling-summary">
            <MarkdownRenderer content={analyst.rolling_summary} />
          </VStack>
        ) : (
          <EmptyState
            title="Trend analysis is not available for this channel yet."
            description="Refresh the digest after more video summaries have been collected."
          />
        )}
      </VStack>
    </Section>
  )
}
