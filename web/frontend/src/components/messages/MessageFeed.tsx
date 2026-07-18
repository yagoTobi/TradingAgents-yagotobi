import type { MessageEntry } from '../../types'

const TYPE_COLORS: Record<string, string> = {
  User:    'bg-neutral-200 text-neutral-700 dark:bg-neutral-700 dark:text-neutral-200',
  Agent:   'bg-accent/15 text-accent',
  Data:    'bg-positive/15 text-positive',
  Tool:    'bg-purple-100 text-purple-700 dark:bg-purple-900/50 dark:text-purple-300',
  Control: 'bg-warning/15 text-warning',
  System:  'bg-neutral-100 text-neutral-500 dark:bg-neutral-800 dark:text-neutral-400',
}

interface Props {
  messages: MessageEntry[]
}

export default function MessageFeed({ messages }: Props) {
  const visible = messages.slice(0, 12)

  return (
    <div className="h-full overflow-y-auto border-b border-border-neutral bg-surface p-2">
      <div className="text-xs font-bold text-info uppercase tracking-wider mb-2">
        Live Feed
      </div>
      {visible.length === 0 && (
        <div className="text-xs text-muted italic">Waiting for analysis to start...</div>
      )}
      {visible.map((msg) => (
        <div key={msg.id} className="flex gap-2 py-0.5 text-xs font-mono border-b border-border-neutral/60 last:border-0 animate-slide-right-fade motion-reduce:animate-none">
          <span className="text-muted shrink-0 w-16">{msg.timestamp}</span>
          <span className={`shrink-0 px-1 rounded text-[10px] ${TYPE_COLORS[msg.msg_type] ?? TYPE_COLORS.System}`}>
            {msg.msg_type}
          </span>
          <span className="text-fg/80 truncate">{msg.content}</span>
        </div>
      ))}
    </div>
  )
}
