import type { TeamGroup } from '../../types'
import StatusBadge from '../common/StatusBadge'

interface Props {
  teams: TeamGroup[]
}

export default function AgentProgress({ teams }: Props) {
  return (
    <div className="h-full overflow-y-auto border border-cyan-800 bg-gray-900 p-3">
      <div className="text-xs font-bold text-cyan-400 uppercase tracking-wider mb-3">
        Agent Progress
      </div>
      {teams.map((group) => (
        <div key={group.team} className="mb-4">
          <div className="text-xs text-gray-400 uppercase tracking-widest mb-1 border-b border-gray-700 pb-1">
            {group.team}
          </div>
          {group.agents.map((agent) => (
            <div key={agent.agent} className="flex items-center justify-between py-1 px-1 hover:bg-gray-800 rounded">
              <span className="text-xs text-gray-200 truncate">{agent.agent}</span>
              <StatusBadge status={agent.status} />
            </div>
          ))}
        </div>
      ))}
    </div>
  )
}
