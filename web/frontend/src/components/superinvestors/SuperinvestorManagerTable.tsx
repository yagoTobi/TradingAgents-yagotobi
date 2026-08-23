import { HStack, VStack } from '@astryxdesign/core/Stack'
import { StatusDot } from '@astryxdesign/core/StatusDot'
import { Table, pixel, proportional } from '@astryxdesign/core/Table'
import type { TableColumn } from '@astryxdesign/core/Table'
import { Text } from '@astryxdesign/core/Text'
import type { SuperinvestorManagerItem } from '../../generated/digest'

type ManagerRow = SuperinvestorManagerItem & Record<string, unknown>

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
    header: 'Status',
    width: pixel(100),
    renderCell: (row) => (
      <HStack gap={1} vAlign="center">
        <StatusDot
          variant={row.enabled ? 'success' : 'neutral'}
          label={row.enabled ? 'Enabled' : 'Disabled'}
        />
        <Text>{row.enabled ? 'Enabled' : 'Disabled'}</Text>
      </HStack>
    ),
  },
  {
    key: 'cik_configured',
    header: 'SEC 13F',
    width: pixel(112),
    renderCell: (row) => (
      <Text color={row.cik_configured ? 'primary' : 'secondary'}>
        {row.cik_configured ? 'Configured' : 'RSS only'}
      </Text>
    ),
  },
  {
    key: 'latest_quarter',
    header: 'Latest activity',
    width: proportional(1),
    renderCell: (row) => (
      <VStack gap={0.5}>
        <Text>{row.latest_quarter ?? 'No filing yet'}</Text>
        <Text type="supporting" color="secondary">{relativeDate(row.last_activity_at)}</Text>
      </VStack>
    ),
  },
  {
    key: 'priority',
    header: 'Priority',
    width: pixel(84),
    align: 'end',
    renderCell: (row) => <Text hasTabularNumbers>{row.priority}</Text>,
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
      density="compact"
      dividers="rows"
      hasHover
      verticalAlign="top"
    />
  )
}
