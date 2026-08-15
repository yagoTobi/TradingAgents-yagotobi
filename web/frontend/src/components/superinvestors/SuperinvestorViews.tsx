import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Heading } from '@astryxdesign/core/Heading'
import { Link } from '@astryxdesign/core/Link'
import { List, ListItem } from '@astryxdesign/core/List'
import { MetadataList, MetadataListItem } from '@astryxdesign/core/MetadataList'
import { VStack } from '@astryxdesign/core/Stack'
import { Text } from '@astryxdesign/core/Text'
import type {
  SuperinvestorActivityItem,
  SuperinvestorOverviewResponse,
} from '../../generated/digest'
import { SuperinvestorManagerTable } from './SuperinvestorManagerTable'
import {
  formatFilingQuarter,
  relativeFilingDate,
  SuperinvestorOpportunityRows,
  SuperinvestorSignalGuide,
} from './SuperinvestorOpportunityRows'

export type SuperinvestorViewName =
  'overview' | 'opportunities' | 'portfolio' | 'activity' | 'managers'

function activitySummary(actions: Record<string, string[]>): string {
  return Object.entries(actions)
    .filter(([, symbols]) => symbols.length > 0)
    .map(([action, symbols]) => {
      const label =
        action === 'bought'
          ? 'Started positions'
          : action === 'added'
            ? 'Increased positions'
            : action === 'sold'
              ? 'Exited positions'
              : action === 'reduced'
                ? 'Reduced positions'
                : action.replace(/_/g, ' ')
      return `${label}: ${symbols.join(', ')}`
    })
    .join(' · ')
}

function ActivityList({ rows }: { rows: SuperinvestorActivityItem[] }) {
  if (rows.length === 0) return <EmptyState title="No filing activity has been pulled yet." />
  return (
    <List
      density="compact"
      hasDividers
      header={<Heading level={4}>Latest filing changes</Heading>}
    >
      {rows.map((item) => (
        <ListItem
          key={item.guid}
          label={`${item.manager_name} · ${formatFilingQuarter(item.filing_quarter)}`}
          description={
            <VStack gap={1}>
              <Text type="supporting">{activitySummary(item.actions)}</Text>
              {item.source_url && (
                <Link href={item.source_url} isExternalLink isStandalone>
                  View filing update on Dataroma
                </Link>
              )}
            </VStack>
          }
          endContent={(
            <Text type="supporting" color="secondary">
              {relativeFilingDate(item.published_at)}
            </Text>
          )}
        />
      ))}
    </List>
  )
}

export function SuperinvestorView({
  view,
  data,
}: {
  view: SuperinvestorViewName
  data: SuperinvestorOverviewResponse
}) {
  if (view === 'overview') {
    return (
      <VStack gap={6}>
        <MetadataList columns="multi" orientation="horizontal">
          <MetadataListItem label="Ideas outside your portfolio">
            <Text type="large" weight="semibold" hasTabularNumbers>{data.stats.candidate_count}</Text>
          </MetadataListItem>
          <MetadataListItem label="Portfolio or watchlist matches">
            <Text type="large" weight="semibold" hasTabularNumbers>{data.stats.portfolio_signal_count}</Text>
          </MetadataListItem>
          <MetadataListItem label="Managers tracked">
            <Text type="large" weight="semibold" hasTabularNumbers>{data.stats.active_manager_count}</Text>
          </MetadataListItem>
          <MetadataListItem label="Managers with SEC checks">
            <Text type="large" weight="semibold" hasTabularNumbers>
              {data.stats.sec_manager_count} of {data.stats.active_manager_count}
            </Text>
          </MetadataListItem>
          <MetadataListItem label="Latest filing period">
            <Text type="large" weight="semibold">
              {formatFilingQuarter(data.stats.latest_quarter)}
            </Text>
          </MetadataListItem>
        </MetadataList>
        <VStack gap={3}>
          <VStack gap={1}>
            <Heading level={4}>Strongest recent buying signals</Heading>
            <Text type="supporting" color="secondary">
              Ranked research leads from disclosed manager activity. A high score is not a buy recommendation.
            </Text>
          </VStack>
          <SuperinvestorSignalGuide />
          <SuperinvestorOpportunityRows
            rows={data.opportunities.slice(0, 10)}
            emptyTitle="Refresh Dataroma RSS to discover manager buying activity."
          />
        </VStack>
        <ActivityList rows={data.recent_activity.slice(0, 5)} />
      </VStack>
    )
  }
  if (view === 'opportunities') {
    return (
      <VStack gap={3}>
        <VStack gap={1}>
          <Heading level={4}>Ideas outside your portfolio</Heading>
          <Text type="supporting" color="secondary">
            Compare recent buying signals before deciding which companies deserve further research.
          </Text>
        </VStack>
        <SuperinvestorSignalGuide />
        <SuperinvestorOpportunityRows
          rows={data.opportunities.filter((row) => !row.owned)}
          emptyTitle="No candidate buying signals have been discovered yet."
        />
      </VStack>
    )
  }
  if (view === 'portfolio') {
    return (
      <VStack gap={2}>
        <Heading level={4}>Signals connected to your portfolio or watchlist</Heading>
        <Text type="supporting" color="secondary">
          Use these filings to revisit an existing holding or a company you are already watching.
        </Text>
        <SuperinvestorOpportunityRows
          rows={data.portfolio_signals}
          emptyTitle="No current holdings or watchlist names overlap with recent signals."
        />
      </VStack>
    )
  }
  if (view === 'activity') return <ActivityList rows={data.recent_activity} />
  return (
    <VStack gap={2}>
      <Heading level={4}>Tracked manager sources</Heading>
      <Text type="supporting" color="secondary">
        Enabled managers contribute signals. SEC-connected managers can be checked against official 13F filings;
        research weight only helps order otherwise similar signals.
      </Text>
      <SuperinvestorManagerTable managers={data.managers} />
    </VStack>
  )
}
