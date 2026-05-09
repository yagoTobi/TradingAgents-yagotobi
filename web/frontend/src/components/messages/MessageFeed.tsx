import type { MessageEntry } from '../../types'

const TYPE_COLORS: Record<string, string> = {
  User:    'bg-gray-600 text-gray-200',
  Agent:   'bg-blue-900 text-blue-200',
  Data:    'bg-green-900 text-green-200',
  Tool:    'bg-purple-900 text-purple-200',
  Control: 'bg-yellow-900 text-yellow-200',
  System:  'bg-gray-700 text-gray-300',
}

interface Props {
  messages: MessageEntry[]
}

export default function MessageFeed({ messages }: Props) {
  const visible = messages.slice(0, 12)

  return (
    <div className="h-full overflow-y-auto border border-blue-800 bg-gray-900 p-2">
      <div className="text-xs font-bold text-blue-400 uppercase tracking-wider mb-2">
        Live Feed
      </div>
      {visible.length === 0 && (
        <div className="text-xs text-gray-500 italic">Waiting for analysis to start...</div>
      )}
      {visible.map((msg) => (
        <div key={msg.id} className="flex gap-2 py-0.5 text-xs font-mono border-b border-gray-800 last:border-0">
          <span className="text-gray-500 shrink-0 w-16">{msg.timestamp}</span>
          <span className={`shrink-0 px-1 rounded text-[10px] ${TYPE_COLORS[msg.msg_type] ?? TYPE_COLORS.System}`}>
            {msg.msg_type}
          </span>
          <span className="text-gray-300 truncate">{msg.content}</span>
        </div>
      ))}
    </div>
  )
}
