import type { AgentStatusValue } from '../../types'

const CONFIG: Record<AgentStatusValue, { dot: string; label: string; animate?: boolean }> = {
  pending:     { dot: 'bg-yellow-400', label: 'text-yellow-400' },
  in_progress: { dot: 'bg-blue-400 animate-pulse', label: 'text-blue-400', animate: true },
  completed:   { dot: 'bg-green-400', label: 'text-green-400' },
  error:       { dot: 'bg-red-400', label: 'text-red-400' },
}

const ICON: Record<AgentStatusValue, string> = {
  pending: '○',
  in_progress: '◉',
  completed: '✓',
  error: '✗',
}

interface Props {
  status: AgentStatusValue
}

export default function StatusBadge({ status }: Props) {
  const cfg = CONFIG[status]
  return (
    <span className={`text-xs font-mono ${cfg.label}`}>
      {ICON[status]}
    </span>
  )
}
