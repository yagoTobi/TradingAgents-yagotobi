import { Circle, CircleCheck, CircleX, LoaderCircle } from 'lucide-react'
import type { AgentStatusValue } from '../../types'

const ICONS: Record<AgentStatusValue, React.ReactNode> = {
  pending:     <Circle size={12} className="text-muted shrink-0" />,
  in_progress: <LoaderCircle size={12} className="text-info shrink-0 animate-spin motion-reduce:animate-none" />,
  completed:   <CircleCheck size={12} className="text-positive shrink-0" />,
  error:       <CircleX size={12} className="text-negative shrink-0" />,
}

interface Props {
  status: AgentStatusValue
}

export default function StatusBadge({ status }: Props) {
  return (
    <span className="inline-flex items-center" role="status" aria-label={status}>
      {ICONS[status]}
    </span>
  )
}
