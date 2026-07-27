import type { MessageEntry } from '../../types'
import { List } from '@astryxdesign/core/List'
import { ListItem } from '@astryxdesign/core/List'
import { Badge } from '@astryxdesign/core/Badge'
import { Timestamp } from '@astryxdesign/core/Timestamp'
import { Text } from '@astryxdesign/core/Text'
import { EmptyState } from '@astryxdesign/core/EmptyState'

const TYPE_VARIANT: Record<string, 'neutral' | 'info' | 'success' | 'warning' | 'error' | 'purple'> = {
  User: 'neutral',
  Agent: 'info',
  Data: 'success',
  Tool: 'purple',
  Control: 'warning',
  System: 'neutral',
}

interface Props {
  messages: MessageEntry[]
}

export default function MessageFeed({ messages }: Props) {
  const visible = messages.slice(0, 12)

  return (
    <div className="h-full overflow-y-auto border-b border-border bg-surface p-2">
      <Text type="label" size="xsm" color="accent" weight="bold" as="div">Live Feed</Text>
      {visible.length === 0 ? (
        <EmptyState title="Waiting for analysis to start…" />
      ) : (
        <List>
          {visible.map((msg) => (
            <ListItem
              key={msg.id}
              startContent={
                <Timestamp value={msg.timestamp} format="time" size="2xs" color="secondary" />
              }
              label={
                <Text type="code" size="2xs" maxLines={1}>{msg.content}</Text>
              }
              endContent={
                <Badge
                  variant={TYPE_VARIANT[msg.msg_type] ?? 'neutral'}
                  label={msg.msg_type}
                />
              }
            />
          ))}
        </List>
      )}
    </div>
  )
}
