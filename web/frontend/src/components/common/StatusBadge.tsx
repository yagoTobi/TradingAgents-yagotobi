import { StatusDot } from '@astryxdesign/core/StatusDot'
import type { AgentStatusValue } from '../../types'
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
  status: AgentStatusValue
}

export default function StatusBadge({ status }: Props) {
  const tokenName = AGENT_STATUS_COLOR_TOKEN_NAMES[status]
  const variant = TOKEN_TO_STATUS_DOT_VARIANT[tokenName]
  const isPulsing = status === 'in_progress'

  return (
    <span className="inline-flex items-center" role="status" aria-label={status}>
      <StatusDot variant={variant} label={status} isPulsing={isPulsing} />
    </span>
  )
}
