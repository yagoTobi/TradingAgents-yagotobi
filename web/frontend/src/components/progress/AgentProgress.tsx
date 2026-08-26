import type { TeamGroup } from '../../types'
import { Collapsible } from '@astryxdesign/core/Collapsible'
import { List } from '@astryxdesign/core/List'
import { ListItem } from '@astryxdesign/core/List'
import { Text } from '@astryxdesign/core/Text'
import { Section } from '@astryxdesign/core/Section'
import { StatusDot } from '@astryxdesign/core/StatusDot'
import {
  AGENT_STATUS_COLOR_TOKEN_NAMES,
  type SemanticColorTokenName,
} from '../../theme/semanticColors'

type StatusDotVariant = 'success' | 'warning' | 'error' | 'accent' | 'neutral'

const TOKEN_TO_STATUS_DOT_VARIANT = {
  '--color-success': 'success',
  '--color-error': 'error',
  '--color-warning': 'warning',
  '--color-data-categorical-blue': 'accent',
} as const satisfies Record<SemanticColorTokenName, StatusDotVariant>

interface Props {
  teams: TeamGroup[]
}

export default function AgentProgress({ teams }: Props) {
  return (
    <Section
      height="100%"
      variant="section"
      padding={2}
      dividers={['end']}
      className="overflow-y-auto"
    >
      <Text type="label" size="xsm" color="accent" weight="bold" as="div">Agent Progress</Text>
      {teams.map((group) => (
        <Collapsible
          key={group.team}
          defaultIsOpen
          trigger={
            <Text type="label" size="2xs" color="secondary" weight="semibold">
              {group.team}
            </Text>
          }
        >
          <List>
            {group.agents.map((agent) => (
              <ListItem
                key={agent.agent}
                label={<Text size="2xs">{agent.agent}</Text>}
                endContent={(
                  <span role="status" aria-label={agent.status}>
                    <StatusDot
                      variant={TOKEN_TO_STATUS_DOT_VARIANT[
                        AGENT_STATUS_COLOR_TOKEN_NAMES[agent.status]
                      ]}
                      label={agent.status}
                      isPulsing={agent.status === 'in_progress'}
                    />
                  </span>
                )}
              />
            ))}
          </List>
        </Collapsible>
      ))}
    </Section>
  )
}
