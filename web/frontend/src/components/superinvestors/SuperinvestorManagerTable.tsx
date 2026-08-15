import { HStack, VStack } from '@astryxdesign/core/Stack'
import { StatusDot } from '@astryxdesign/core/StatusDot'
import { Table, pixel, proportional } from '@astryxdesign/core/Table'
import type { TableColumn } from '@astryxdesign/core/Table'
import { Text } from '@astryxdesign/core/Text'
import type { SuperinvestorManagerItem } from '../../generated/digest'

type ManagerRow = SuperinvestorManagerItem & Record<string, unknown>

function relativeDate(value?: string | null): string {
  if (!value) return 'Date unavailable'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  const days = Math.max(0, Math.floor((Date.now() - date.getTime()) / 86_400_000))
  if (days === 0) return 'Today'
  if (days === 1) return 'Yesterday'
  if (days < 60) return `${days} days ago`
  return date.toLocaleDateString()
}

function formatFilingQuarter(value?: string | null): string {
  if (!value) return 'No filing yet'
  const match = /^(\d{4})Q([1-4])$/.exec(value)
  return match ? `Q${match[2]} ${match[1]}` : value
}

const columns: TableColumn<ManagerRow>[] = [
  {
    key: 'display_name',
    header: 'Manager',
    width: proportional(2),
    renderCell: (row) => (
      <VStack gap={0.5}>
        <Text type="label" weight="semibold">{row.display_name}</Text>
        <Text type="supporting" color="secondary">{row.manager_code}</Text>
      </VStack>
    ),
  },
  {
    key: 'enabled',
    header: 'Tracking',
    width: pixel(112),
    renderCell: (row) => (
      <HStack gap={1} vAlign="center">
        <StatusDot
          variant={row.enabled ? 'success' : 'neutral'}
          label={row.enabled ? 'Included in signals' : 'Not included in signals'}
        />
        <Text>{row.enabled ? 'Included' : 'Paused'}</Text>
      </HStack>
    ),
  },
  {
    key: 'cik_configured',
    header: 'Data sources',
    width: proportional(1.5),
    renderCell: (row) => (
      <VStack gap={0.5}>
        <HStack gap={1} vAlign="center">
          <StatusDot
            variant={row.cik_configured ? 'success' : 'neutral'}
            label={row.cik_configured ? 'SEC filing check available' : 'Dataroma only'}
          />
          <Text>{row.cik_configured ? 'Dataroma + SEC 13F' : 'Dataroma only'}</Text>
        </HStack>
        <Text type="supporting" color="secondary">
          {row.cik_configured ? 'Official filing checks available' : 'No SEC manager match configured'}
        </Text>
      </VStack>
    ),
  },
  {
    key: 'latest_quarter',
    header: 'Latest filing update',
    width: proportional(1.25),
    renderCell: (row) => (
      <VStack gap={0.5}>
        <Text>{formatFilingQuarter(row.latest_quarter)}</Text>
        <Text type="supporting" color="secondary">{relativeDate(row.last_activity_at)}</Text>
      </VStack>
    ),
  },
  {
    key: 'priority',
    header: 'Research weight',
    width: pixel(128),
    renderCell: (row) => (
      <VStack gap={0.5}>
        <Text hasTabularNumbers>{row.priority}</Text>
        <Text type="supporting" color="secondary">Signal tie-breaker</Text>
      </VStack>
    ),
  },
]

export function SuperinvestorManagerTable({
  managers,
}: {
  managers: SuperinvestorManagerItem[]
}) {
  return (
    <Table
      data={managers as ManagerRow[]}
      columns={columns}
      idKey="manager_code"
      density="balanced"
      dividers="rows"
      hasHover
      verticalAlign="top"
      textOverflow="wrap"
    />
  )
}
