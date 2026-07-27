import { MetadataList, MetadataListItem } from '@astryxdesign/core/MetadataList'
import { Text } from '@astryxdesign/core/Text'
import { Timestamp } from '@astryxdesign/core/Timestamp'
import type { RunMeta } from './reportData'
import { fmtDuration, fmtTokens, fmtCost } from './reportData'

interface Props {
  meta: RunMeta
}

export default function ReportMetaStrip({ meta }: Props) {
  const hasReturn = meta.return_pct != null
  const hasPerf = meta.price_target != null || meta.horizon_raw != null || hasReturn

  return (
    <div className="overflow-x-auto shrink-0 border-b border-border px-3 py-1">
      <MetadataList orientation="horizontal" columns="multi">
        {meta.price_target != null && (
          <MetadataListItem label="Target">
            <Text type="code" size="2xs" className="text-green-vivid">
              ${meta.price_target}
            </Text>
          </MetadataListItem>
        )}
        {meta.horizon_raw != null && (
          <MetadataListItem label="Horizon">
            <Text type="code" size="2xs" color="accent">{meta.horizon_raw}</Text>
          </MetadataListItem>
        )}
        {hasReturn && (
          <MetadataListItem label="Realized">
            <Text
              type="code"
              size="2xs"
              className={meta.return_pct! >= 0 ? 'text-green-vivid' : 'text-red-vivid'}
            >
              {meta.return_pct! >= 0 ? '+' : ''}{meta.return_pct!.toFixed(2)}%
            </Text>
          </MetadataListItem>
        )}
        {hasReturn && meta.alpha_vs_market != null && (
          <MetadataListItem label="α(SPY)">
            <Text
              type="code"
              size="2xs"
              className={meta.alpha_vs_market >= 0 ? 'text-green-vivid' : 'text-red-vivid'}
            >
              {meta.alpha_vs_market >= 0 ? '+' : ''}{meta.alpha_vs_market.toFixed(2)}%
            </Text>
          </MetadataListItem>
        )}
        {hasPerf && (
          <MetadataListItem label="">
            <Text type="code" size="2xs" color="secondary">|</Text>
          </MetadataListItem>
        )}
        <MetadataListItem label="Provider">
          <Text type="code" size="2xs">{meta.llm_provider ?? '—'}</Text>
        </MetadataListItem>
        <MetadataListItem label="Deep">
          <Text type="code" size="2xs">{meta.deep_think_llm ?? '—'}</Text>
        </MetadataListItem>
        <MetadataListItem label="Quick">
          <Text type="code" size="2xs">{meta.quick_think_llm ?? '—'}</Text>
        </MetadataListItem>
        <MetadataListItem label="Duration">
          <Text type="code" size="2xs" className="text-warning">
            {fmtDuration(meta.duration_seconds)}
          </Text>
        </MetadataListItem>
        {meta.run_completed_at != null && (
          <MetadataListItem label="Completed">
            <Timestamp
              value={meta.run_completed_at * 1000}
              format="system_date_time"
              type="code"
              size="2xs"
            />
          </MetadataListItem>
        )}
        <MetadataListItem label="">
          <Text type="code" size="2xs" color="secondary">|</Text>
        </MetadataListItem>
        <MetadataListItem label="LLM">
          <Text type="code" size="2xs">{meta.llm_calls ?? '—'}</Text>
        </MetadataListItem>
        <MetadataListItem label="Tools">
          <Text type="code" size="2xs">{meta.tool_calls ?? '—'}</Text>
        </MetadataListItem>
        <MetadataListItem label="Tok↑">
          <Text type="code" size="2xs" className="text-green-vivid">{fmtTokens(meta.tokens_in)}</Text>
        </MetadataListItem>
        <MetadataListItem label="Tok↓">
          <Text type="code" size="2xs" color="accent">{fmtTokens(meta.tokens_out)}</Text>
        </MetadataListItem>
        <MetadataListItem label="Cost">
          <Text type="code" size="2xs" className="text-green-vivid">{fmtCost(meta.cost_usd)}</Text>
        </MetadataListItem>
      </MetadataList>
    </div>
  )
}
