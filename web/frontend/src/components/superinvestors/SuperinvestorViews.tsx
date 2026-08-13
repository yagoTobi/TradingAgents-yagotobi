import { Badge } from '@astryxdesign/core/Badge'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Heading } from '@astryxdesign/core/Heading'
import { Link } from '@astryxdesign/core/Link'
import { List, ListItem } from '@astryxdesign/core/List'
import { MetadataList, MetadataListItem } from '@astryxdesign/core/MetadataList'
import { VStack } from '@astryxdesign/core/Stack'
import { Table, pixel, proportional } from '@astryxdesign/core/Table'
import type { TableColumn } from '@astryxdesign/core/Table'
import { Text } from '@astryxdesign/core/Text'
import type {
  SuperinvestorActivityItem,
  SuperinvestorOpportunity,
  SuperinvestorOverviewResponse,
} from '../../generated/digest'
import { SuperinvestorManagerTable } from './SuperinvestorManagerTable'

export type SuperinvestorViewName =
  'overview' | 'opportunities' | 'portfolio' | 'activity' | 'managers'

type OpportunityRow = SuperinvestorOpportunity & Record<string, unknown>

function relativeDate(value?: string | null): string {
  if (!value) return 'No date'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  const days = Math.max(0, Math.floor((Date.now() - date.getTime()) / 86_400_000))
  if (days === 0) return 'Today'
  if (days === 1) return 'Yesterday'
  if (days < 60) return `${days} days ago`
  return date.toLocaleDateString()
}

function actionSummary(actions: Record<string, number>): string {
  return Object.entries(actions)
    .filter(([, count]) => count > 0)
    .map(([action, count]) => `${count} ${action}`)
    .join(' · ')
}

const opportunityColumns: TableColumn<OpportunityRow>[] = [
  {
    key: 'symbol',
    header: 'Company',
    width: proportional(2),
    renderCell: (row) => (
      <VStack gap={0.5}>
        <Text type="label" weight="semibold">{row.symbol}</Text>
        {row.company_name && <Text type="supporting" color="secondary">{row.company_name}</Text>}
      </VStack>
    ),
  },
  {
    key: 'score',
    header: 'Score',
    width: pixel(76),
    align: 'end',
    renderCell: (row) => <Text hasTabularNumbers weight="semibold">{row.score}</Text>,
  },
  {
    key: 'action_counts',
    header: 'Signal',
    width: proportional(2),
    renderCell: (row) => (
      <VStack gap={0.5}>
        <Text>{actionSummary(row.action_counts)}</Text>
        <Text type="supporting" color="secondary" maxLines={2}>{row.rationale.join(' · ')}</Text>
      </VStack>
    ),
  },
  {
    key: 'managers',
    header: 'Managers',
    width: proportional(1),
    renderCell: (row) => <Text>{row.managers.join(', ')}</Text>,
  },
  {
    key: 'owned',
    header: 'Portfolio',
    width: pixel(108),
    renderCell: (row) => (
      row.owned
        ? <Badge variant="blue" label="Owned" />
        : row.watchlisted
          ? <Badge variant="yellow" label="Watchlist" />
          : <Text type="supporting" color="secondary">New idea</Text>
    ),
  },
  {
    key: 'filing_quarter',
    header: 'Filing',
    width: pixel(110),
    renderCell: (row) => (
      <VStack gap={0.5}>
        <Text>{row.filing_quarter ?? 'Unknown'}</Text>
        <Text type="supporting" color="secondary">{relativeDate(row.latest_at)}</Text>
      </VStack>
    ),
  },
]

function OpportunityTable({
  rows,
  emptyTitle,
}: {
  rows: SuperinvestorOpportunity[]
  emptyTitle: string
}) {
  if (rows.length === 0) return <EmptyState title={emptyTitle} />
  return (
    <Table
      data={rows as OpportunityRow[]}
      columns={opportunityColumns}
      idKey="symbol"
      density="compact"
      dividers="rows"
      hasHover
      verticalAlign="top"
      textOverflow="wrap"
    />
  )
}

function ActivityList({ rows }: { rows: SuperinvestorActivityItem[] }) {
  if (rows.length === 0) return <EmptyState title="No filing activity has been pulled yet." />
  return (
    <List
      density="compact"
      hasDividers
      header={<Heading level={4}>Latest manager activity</Heading>}
    >
      {rows.map((item) => (
        <ListItem
          key={item.guid}
          label={`${item.manager_name} · ${item.filing_quarter ?? '13F update'}`}
          description={
            <VStack gap={1}>
              <Text type="supporting">
                {Object.entries(item.actions)
                  .map(([action, symbols]) => `${action}: ${symbols.join(', ')}`)
                  .join(' · ')}
              </Text>
              {item.source_url && (
                <Link href={item.source_url} isExternalLink isStandalone>
                  Dataroma filing update
                </Link>
              )}
            </VStack>
          }
          endContent={<Text type="supporting" color="secondary">{relativeDate(item.published_at)}</Text>}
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
          <MetadataListItem label="New candidates">
            <Text type="large" weight="semibold" hasTabularNumbers>{data.stats.candidate_count}</Text>
          </MetadataListItem>
          <MetadataListItem label="Portfolio overlap">
            <Text type="large" weight="semibold" hasTabularNumbers>{data.stats.portfolio_signal_count}</Text>
          </MetadataListItem>
          <MetadataListItem label="Tracked managers">
            <Text type="large" weight="semibold" hasTabularNumbers>{data.stats.active_manager_count}</Text>
          </MetadataListItem>
          <MetadataListItem label="Latest filing quarter">
            <Text type="large" weight="semibold">{data.stats.latest_quarter ?? 'No data'}</Text>
          </MetadataListItem>
        </MetadataList>
        <VStack gap={2}>
          <Heading level={4}>Highest-conviction opportunities</Heading>
          <OpportunityTable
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
      <VStack gap={2}>
        <Heading level={4}>Buying opportunities</Heading>
        <Text type="supporting" color="secondary">
          Candidates are ranked by new buys, adds, manager breadth, recency, priority, and SEC confirmation.
        </Text>
        <OpportunityTable
          rows={data.opportunities.filter((row) => !row.owned)}
          emptyTitle="No candidate buying signals have been discovered yet."
        />
      </VStack>
    )
  }
  if (view === 'portfolio') {
    return (
      <VStack gap={2}>
        <Heading level={4}>Portfolio and watchlist overlap</Heading>
        <OpportunityTable
          rows={data.portfolio_signals}
          emptyTitle="No current holdings or watchlist names overlap with recent signals."
        />
      </VStack>
    )
  }
  if (view === 'activity') return <ActivityList rows={data.recent_activity} />
  return (
    <VStack gap={2}>
      <Heading level={4}>Manager registry</Heading>
      <Text type="supporting" color="secondary">
        SEC confirmation activates when a manager has a CIK configured; otherwise RSS activity remains available.
      </Text>
      <SuperinvestorManagerTable managers={data.managers} />
    </VStack>
  )
}
