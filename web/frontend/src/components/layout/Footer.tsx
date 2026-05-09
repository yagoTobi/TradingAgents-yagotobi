import type { Stats } from '../../types'

function fmt(n: number, suffix = ''): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M${suffix}`
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}k${suffix}`
  return `${n}${suffix}`
}

function fmtCost(n: number): string {
  if (!n || n <= 0) return '$0'
  if (n >= 0.01) return `$${n.toFixed(2)}`
  return `$${n.toFixed(4)}`
}

function fmtTime(seconds: number): string {
  const m = Math.floor(seconds / 60)
  const s = Math.floor(seconds % 60)
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
}

interface Props {
  stats: Stats
  ticker: string
}

export default function Footer({ stats, ticker }: Props) {
  return (
    <div className="h-full flex items-center px-3 border-t border-gray-600 bg-gray-900 text-xs font-mono text-gray-400">
      <span className="text-green-400 mr-2">TradingAgents</span>
      <span className="text-gray-600 mr-2">|</span>
      <span>{ticker}</span>
      <span className="text-gray-600 mx-2">|</span>
      <span>Agents: <span className="text-gray-200">{stats.agents_completed}/{stats.agents_total}</span></span>
      <span className="text-gray-600 mx-2">|</span>
      <span>LLM: <span className="text-gray-200">{stats.llm_calls}</span></span>
      <span className="text-gray-600 mx-2">|</span>
      <span>Tools: <span className="text-gray-200">{stats.tool_calls}</span></span>
      <span className="text-gray-600 mx-2">|</span>
      <span>Tokens: <span className="text-green-300">{fmt(stats.tokens_in)}↑</span> <span className="text-blue-300">{fmt(stats.tokens_out)}↓</span></span>
      <span className="text-gray-600 mx-2">|</span>
      <span>Cost: <span className="text-emerald-300">{fmtCost(stats.cost_usd)}</span></span>
      <span className="text-gray-600 mx-2">|</span>
      <span className="text-yellow-400">⏱ {fmtTime(stats.elapsed_seconds)}</span>
    </div>
  )
}
