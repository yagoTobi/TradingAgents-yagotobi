import type { TeamGroup } from '../../types'
import StatusBadge from '../common/StatusBadge'

interface Props {
  teams: TeamGroup[]
}

export default function AgentProgress({ teams }: Props) {
  return (
    <div className="h-full overflow-y-auto border-r border-border-neutral bg-surface p-3">
      <div className="text-xs font-bold text-info uppercase tracking-wider mb-3">
        Agent Progress
      </div>
      {teams.map((group) => (
        <div key={group.team} className="mb-4 animate-fade-in motion-reduce:animate-none">
          <div className="text-xs text-muted uppercase tracking-widest mb-1 border-b border-border-neutral pb-1">
            {group.team}
          </div>
          {group.agents.map((agent) => (
            <div key={agent.agent} className="flex items-center justify-between py-1 px-1 hover:bg-fg/5 rounded transition-colors">
              <span className="text-xs text-fg truncate">{agent.agent}</span>
              <StatusBadge status={agent.status} />
            </div>
          ))}
        </div>
      ))}
    </div>
  )
}
