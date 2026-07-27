import type { TeamGroup } from '../../types'
import StatusBadge from '../common/StatusBadge'
import { Collapsible } from '@astryxdesign/core/Collapsible'
import { List } from '@astryxdesign/core/List'
import { ListItem } from '@astryxdesign/core/List'
import { Text } from '@astryxdesign/core/Text'
import { Section } from '@astryxdesign/core/Section'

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
                label={<Text type="code" size="2xs">{agent.agent}</Text>}
                endContent={<StatusBadge status={agent.status} />}
              />
            ))}
          </List>
        </Collapsible>
      ))}
    </Section>
  )
}
