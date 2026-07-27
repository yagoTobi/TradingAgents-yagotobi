import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Badge } from '@astryxdesign/core/Badge'
import { HStack } from '@astryxdesign/core/HStack'
import { List, ListItem } from '@astryxdesign/core/List'
import { Section } from '@astryxdesign/core/Section'
import { Text } from '@astryxdesign/core/Text'
import { Timestamp } from '@astryxdesign/core/Timestamp'
import { VStack } from '@astryxdesign/core/VStack'

const API_BASE = import.meta.env.VITE_API_BASE ?? ''

interface ReportItem {
  run_id: string
  ticker: string
  trade_date: string
  modified_at: number
  decision?: string | null
  decision_bucket?: string | null
  llm_provider?: string | null
  deep_think_llm?: string | null
  duration_seconds?: number | null
  return_pct?: number | null
  was_correct?: number | null
  cost_usd?: number | null
  status?: string
}

function fmtCost(n?: number | null): string | null {
  if (n == null || n <= 0) return null
  if (n >= 0.01) return `$${n.toFixed(2)}`
  return `$${n.toFixed(4)}`
}

function decisionVariant(bucket?: string | null): 'success' | 'warning' | 'error' | 'info' | 'neutral' {
  if (!bucket) return 'neutral'
  if (bucket === 'buy') return 'success'
  if (bucket === 'sell') return 'error'
  if (bucket === 'hold') return 'warning'
  return 'neutral'
}

export default function RecentReports() {
  const navigate = useNavigate()
  const [reports, setReports] = useState<ReportItem[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    fetch(`${API_BASE}/api/reports`)
      .then((r) => r.json())
      .then((d) => setReports(d.reports ?? []))
      .catch(() => setReports([]))
      .finally(() => setLoading(false))
  }, [])

  if (loading || reports.length === 0) return null

  return (
    <Section variant="section" padding={4}>
      <VStack gap={3}>
        <HStack gap={2}>
          <Text type="label" color="secondary" weight="bold">Recent Analyses</Text>
          <Text type="supporting" color="secondary">{reports.length} on disk</Text>
        </HStack>
        <List hasDividers density="compact">
          {reports.slice(0, 20).map((r) => {
            const isRunning = r.status === 'running'
            const returnPct = r.return_pct
            const cost = fmtCost(r.cost_usd)

            const labelContent = (
              <HStack gap={2}>
                <Text type="code" weight="bold">{r.ticker}</Text>
                <Text type="supporting" color="secondary">{r.trade_date}</Text>
                {isRunning ? (
                  <Badge variant="info" label="RUNNING" />
                ) : r.decision ? (
                  <Badge
                    variant={decisionVariant(r.decision_bucket)}
                    label={r.decision.toUpperCase()}
                  />
                ) : null}
              </HStack>
            )

            const descContent = r.llm_provider ? (
              <Text type="supporting" color="secondary">
                {r.llm_provider}{r.deep_think_llm ? ` · ${r.deep_think_llm}` : ''}
              </Text>
            ) : undefined

            const endContent = (
              <VStack gap={1}>
                <Timestamp value={String(r.modified_at)} format="relative" />
                {returnPct != null && (
                  <Text
                    type="supporting"
                    color={returnPct >= 0 ? 'accent' : 'primary'}
                  >
                    {returnPct >= 0 ? '+' : ''}{returnPct.toFixed(1)}%
                  </Text>
                )}
                {cost && (
                  <Text type="supporting" color="accent">{cost}</Text>
                )}
              </VStack>
            )

            return (
              <ListItem
                key={r.run_id ?? `${r.ticker}-${r.trade_date}`}
                label={labelContent}
                description={descContent}
                endContent={endContent}
                onClick={() => navigate(`/tradingagents/report/${r.ticker}/${r.trade_date}`)}
              />
            )
          })}
        </List>
      </VStack>
    </Section>
  )
}
