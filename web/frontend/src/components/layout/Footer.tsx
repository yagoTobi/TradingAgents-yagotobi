import { MetadataList, MetadataListItem } from '@astryxdesign/core/MetadataList'
import { Text } from '@astryxdesign/core/Text'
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
    <div tabIndex={0} className="h-full flex items-center px-3 border-t border-border bg-surface overflow-x-auto">
      <MetadataList orientation="horizontal" label={{ position: 'start' }}>
        <MetadataListItem label="TradingAgents">
          <Text size="2xs" color="accent">{ticker}</Text>
        </MetadataListItem>
        <MetadataListItem label="Agents">
          <Text size="2xs" className="tabular-nums">{stats.agents_completed}/{stats.agents_total}</Text>
        </MetadataListItem>
        <MetadataListItem label="LLM">
          <Text size="2xs" className="tabular-nums" data-testid="stat-llm">{stats.llm_calls}</Text>
        </MetadataListItem>
        <MetadataListItem label="Tools">
          <Text size="2xs" className="tabular-nums">{stats.tool_calls}</Text>
        </MetadataListItem>
        <MetadataListItem label="Tokens">
          <Text size="2xs" className="tabular-nums">{fmt(stats.tokens_in)}↑ {fmt(stats.tokens_out)}↓</Text>
        </MetadataListItem>
        <MetadataListItem label="Cost">
          <Text size="2xs" className="tabular-nums">{fmtCost(stats.cost_usd)}</Text>
        </MetadataListItem>
        <MetadataListItem label="Time">
          <Text size="2xs" className="tabular-nums">{fmtTime(stats.elapsed_seconds)}</Text>
        </MetadataListItem>
      </MetadataList>
    </div>
  )
}
