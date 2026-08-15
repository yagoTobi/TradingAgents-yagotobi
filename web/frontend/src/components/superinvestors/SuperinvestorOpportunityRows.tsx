import { Badge } from '@astryxdesign/core/Badge'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Grid } from '@astryxdesign/core/Grid'
import { Heading } from '@astryxdesign/core/Heading'
import { List, ListItem } from '@astryxdesign/core/List'
import { HStack, VStack } from '@astryxdesign/core/Stack'
import { StatusDot } from '@astryxdesign/core/StatusDot'
import { Table, pixel, proportional } from '@astryxdesign/core/Table'
import type { TableColumn } from '@astryxdesign/core/Table'
import { Text } from '@astryxdesign/core/Text'
import { Tooltip } from '@astryxdesign/core/Tooltip'
import { VisuallyHidden } from '@astryxdesign/core/VisuallyHidden'
import { useMediaQuery } from '@astryxdesign/core/hooks'
import type { SuperinvestorOpportunity } from '../../generated/digest'

type OpportunityRow = SuperinvestorOpportunity & Record<string, unknown>

const SCORE_EXPLANATION =
  'A research ranking based on buying type, manager agreement, recency, SEC checks, and portfolio relevance.'

const SIGNAL_GUIDE = [
  {
    label: 'Signal score',
    description:
      'A 0-100 research ranking, not a return forecast or recommendation.',
  },
  {
    label: 'Bought / added',
    description:
      'Bought means a new position; added means an existing position was increased.',
  },
  {
    label: 'Manager agreement',
    description:
      'Two or more tracked managers reported buying or adding the same company.',
  },
  {
    label: 'SEC confirmed',
    description:
      'The Dataroma signal was matched to an official SEC 13F filing for that manager.',
  },
  {
    label: 'Filing recency',
    description:
      'How recently the filing update arrived here, not when the shares were traded.',
  },
  {
    label: 'New idea',
    description:
      'The company is not currently in your portfolio or watchlist.',
  },
]

export function relativeFilingDate(value?: string | null): string {
  if (!value) return 'Date unavailable'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  const days = Math.max(0, Math.floor((Date.now() - date.getTime()) / 86_400_000))
  if (days === 0) return 'Today'
  if (days === 1) return 'Yesterday'
  if (days < 60) return `${days} days ago`
  return date.toLocaleDateString()
}

export function formatFilingQuarter(value?: string | null): string {
  if (!value) return 'Quarter unavailable'
  const match = /^(\d{4})Q([1-4])$/.exec(value)
  return match ? `Q${match[2]} ${match[1]}` : value
}

function actionLabel(action: string, count: number): string {
  if (action === 'bought') {
    return count === 1 ? '1 new position' : `${count} new positions`
  }
  if (action === 'added') {
    return count === 1 ? '1 position increase' : `${count} position increases`
  }
  return `${count} ${action.replace(/_/g, ' ')}`
}

function BuyingActivity({ actions }: { actions: Record<string, number> }) {
  const activeActions = Object.entries(actions).filter(([, count]) => count > 0)
  if (activeActions.length === 0) {
    return <Text type="supporting" color="secondary">No buying change reported</Text>
  }
  return (
    <HStack gap={1} wrap="wrap">
      {activeActions.map(([action, count]) => (
        <Badge
          key={action}
          variant={action === 'bought' ? 'teal' : action === 'added' ? 'blue' : 'neutral'}
          label={actionLabel(action, count)}
        />
      ))}
    </HStack>
  )
}

function ManagerAgreement({ row }: { row: SuperinvestorOpportunity }) {
  return (
    <VStack gap={0.5}>
      <Text weight="semibold">
        {row.manager_count > 1
          ? `${row.manager_count} managers agree`
          : '1 manager reported it'}
      </Text>
      <Text type="supporting" color="secondary">
        {row.managers.join(', ')}
      </Text>
    </VStack>
  )
}

function PortfolioFit({ row }: { row: SuperinvestorOpportunity }) {
  if (row.owned) {
    return (
      <VStack gap={0.5}>
        <Badge variant="blue" label="Owned" />
        <Text type="supporting" color="secondary">Already in your portfolio</Text>
      </VStack>
    )
  }
  if (row.watchlisted) {
    return (
      <VStack gap={0.5}>
        <Badge variant="yellow" label="Watchlist" />
        <Text type="supporting" color="secondary">Already being watched</Text>
      </VStack>
    )
  }
  return (
    <VStack gap={0.5}>
      <Badge variant="neutral" label="New idea" />
      <Text type="supporting" color="secondary">Not owned or watchlisted</Text>
    </VStack>
  )
}

function FilingEvidence({ row }: { row: SuperinvestorOpportunity }) {
  const isFullyConfirmed =
    row.sec_manager_count > 0 && row.sec_manager_count === row.manager_count
  const confirmation = isFullyConfirmed
    ? 'SEC confirmed'
    : row.sec_manager_count > 0
      ? `${row.sec_manager_count} of ${row.manager_count} SEC confirmed`
      : 'Dataroma only'

  return (
    <VStack gap={0.5}>
      <Text weight="semibold">{formatFilingQuarter(row.filing_quarter)}</Text>
      <Text type="supporting" color="secondary">
        Filing update: {relativeFilingDate(row.latest_at)}
      </Text>
      <HStack gap={1} vAlign="center">
        <StatusDot
          variant={row.sec_manager_count > 0 ? 'success' : 'neutral'}
          label={confirmation}
          tooltip={
            row.sec_manager_count > 0
              ? 'Matched to an official SEC 13F filing'
              : 'Available from Dataroma without an SEC manager match'
          }
        />
        <Text type="supporting" color="secondary">{confirmation}</Text>
      </HStack>
    </VStack>
  )
}

function SignalScore({ score }: { score: number }) {
  return (
    <VStack gap={0.5}>
      <Tooltip content={SCORE_EXPLANATION} hasHoverIndication>
        <Text weight="semibold" hasTabularNumbers>{score} / 100</Text>
      </Tooltip>
      <Text type="supporting" color="secondary">Research rank</Text>
    </VStack>
  )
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
    header: 'Signal score',
    width: pixel(112),
    renderCell: (row) => <SignalScore score={row.score} />,
  },
  {
    key: 'action_counts',
    header: 'Buying activity',
    width: proportional(1.5),
    renderCell: (row) => <BuyingActivity actions={row.action_counts} />,
  },
  {
    key: 'managers',
    header: 'Manager agreement',
    width: proportional(1.5),
    renderCell: (row) => <ManagerAgreement row={row} />,
  },
  {
    key: 'owned',
    header: 'Portfolio fit',
    width: proportional(1.25),
    renderCell: (row) => <PortfolioFit row={row} />,
  },
  {
    key: 'filing_quarter',
    header: 'Filing evidence',
    width: proportional(1.5),
    renderCell: (row) => <FilingEvidence row={row} />,
  },
]

export function SuperinvestorSignalGuide() {
  return (
    <VStack gap={2} data-testid="superinvestor-signal-guide">
      <Heading level={5}>Quick signal guide</Heading>
      <Grid columns={{ minWidth: 220, max: 3, repeat: 'fit' }} gap={3}>
        {SIGNAL_GUIDE.map((item) => (
          <VStack key={item.label} gap={0.5}>
            <Text type="label" weight="semibold">{item.label}</Text>
            <Text type="supporting" color="secondary">{item.description}</Text>
          </VStack>
        ))}
      </Grid>
    </VStack>
  )
}

function MobileOpportunityRows({ rows }: { rows: SuperinvestorOpportunity[] }) {
  return (
    <List
      density="balanced"
      hasDividers
      header={<VisuallyHidden>Superinvestor opportunity signals</VisuallyHidden>}
      data-testid="superinvestor-opportunity-list"
    >
      {rows.map((row) => (
        <ListItem
          key={row.symbol}
          data-testid={`superinvestor-opportunity-${row.symbol}`}
          label={row.symbol}
          endContent={<SignalScore score={row.score} />}
          description={(
            <VStack gap={2}>
              {row.company_name && (
                <Text type="supporting" color="secondary">{row.company_name}</Text>
              )}
              <Grid columns={{ minWidth: 160, max: 2, repeat: 'fit' }} gap={3}>
                <VStack gap={1}>
                  <Text type="label" weight="semibold">Buying activity</Text>
                  <BuyingActivity actions={row.action_counts} />
                </VStack>
                <VStack gap={1}>
                  <Text type="label" weight="semibold">Manager agreement</Text>
                  <ManagerAgreement row={row} />
                </VStack>
                <VStack gap={1}>
                  <Text type="label" weight="semibold">Portfolio fit</Text>
                  <PortfolioFit row={row} />
                </VStack>
                <VStack gap={1}>
                  <Text type="label" weight="semibold">Filing evidence</Text>
                  <FilingEvidence row={row} />
                </VStack>
              </Grid>
            </VStack>
          )}
        />
      ))}
    </List>
  )
}

export function SuperinvestorOpportunityRows({
  rows,
  emptyTitle,
}: {
  rows: SuperinvestorOpportunity[]
  emptyTitle: string
}) {
  const isNarrow = useMediaQuery('(max-width: 1100px)')

  if (rows.length === 0) return <EmptyState title={emptyTitle} />
  if (isNarrow) return <MobileOpportunityRows rows={rows} />

  return (
    <Table
      data={rows as OpportunityRow[]}
      columns={opportunityColumns}
      idKey="symbol"
      density="balanced"
      dividers="rows"
      hasHover
      verticalAlign="top"
      textOverflow="wrap"
      data-testid="superinvestor-opportunity-table"
    />
  )
}
