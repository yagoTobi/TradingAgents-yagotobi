import { useMemo } from 'react'
import { Outline } from '@astryxdesign/core/Outline'
import { Badge } from '@astryxdesign/core/Badge'
import { Text } from '@astryxdesign/core/Text'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import type { TeamGroup } from './reportData'
import { ratingVariant } from './reportData'

interface Props {
  populatedTeams: TeamGroup[]
  activeKey: string | null
  decision: string | null
  onSelect: (key: string) => void
}

// Team-prefixed IDs create visual group headers in the Outline; clicks on
// them are ignored so only real section keys change the active content.
const TEAM_PREFIX = 'team:'

export default function ReportOutlinePanel({
  populatedTeams,
  activeKey,
  decision,
  onSelect,
}: Props) {
  const items = useMemo(
    () =>
      populatedTeams.flatMap((g) => [
        // level 1 = team group header (non-content)
        { id: `${TEAM_PREFIX}${g.team}`, label: g.team, level: 1 },
        // level 2 = selectable section items
        ...g.items.map((item) => ({ id: item.key, label: item.label, level: 2 })),
      ]),
    [populatedTeams],
  )

  function handleChange(id: string) {
    if (id.startsWith(TEAM_PREFIX)) return
    onSelect(id)
  }

  if (populatedTeams.length === 0) {
    return (
      <div className="h-full flex items-center justify-center p-4">
        <EmptyState title="No agent outputs found in this run." />
      </div>
    )
  }

  return (
    <div className="h-full flex flex-col overflow-y-auto p-2" data-testid="report-outline">
      <div className="flex items-center justify-between px-2 pt-1 pb-2 shrink-0">
        <Text type="label" size="xsm" weight="bold" color="accent">Agent Reports</Text>
        {decision && activeKey === 'final_trade_decision' && (
          <Badge variant={ratingVariant(decision)} label={decision.toUpperCase()} />
        )}
      </div>
      <Outline
        items={items}
        activeId={activeKey ?? ''}
        onActiveIdChange={handleChange}
        hasScrollOnClick={false}
        density="compact"
        label="Agent Reports"
      />
    </div>
  )
}
