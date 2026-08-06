import { Section } from '@astryxdesign/core/Section'
import { Heading } from '@astryxdesign/core/Heading'
import { Text } from '@astryxdesign/core/Text'
import { Timestamp } from '@astryxdesign/core/Timestamp'
import { Badge } from '@astryxdesign/core/Badge'
import { Button } from '@astryxdesign/core/Button'
import { StatusDot } from '@astryxdesign/core/StatusDot'
import { Token } from '@astryxdesign/core/Token'
import type { AnalysisState } from '../../types'

function decisionVariant(
  decision: string,
): 'neutral' | 'success' | 'warning' | 'error' {
  const d = decision.toLowerCase()
  if (d.includes('buy') || d.includes('overweight')) return 'success'
  if (d.includes('sell')) return 'error'
  if (d.includes('hold') || d.includes('underweight')) return 'warning'
  return 'neutral'
}

interface DashboardHeaderProps {
  ticker: string
  date: string
  status: AnalysisState['status']
  decision: string | null
  onNewAnalysis: () => void
  onCancel: () => void
}

export default function DashboardHeader({
  ticker,
  date,
  status,
  decision,
  onNewAnalysis,
  onCancel,
}: DashboardHeaderProps) {
  return (
    <Section
      variant="section"
      padding={0}
      dividers={['bottom']}
      className="flex items-center justify-between px-4"
    >
      <div className="flex items-center gap-3">
        <Button
          label="New"
          variant="ghost"
          size="sm"
          onClick={onNewAnalysis}
        />
        <Text size="sm" color="accent" weight="bold">TradingAgents</Text>
        <Text size="2xs" color="secondary">|</Text>
        <Heading level={5} maxLines={1}>{ticker}</Heading>
        {date && (
          <Timestamp value={date} format="date" size="2xs" color="secondary" />
        )}
      </div>

      <div className="flex items-center gap-3">
        {status === 'running' && (
          <>
            <div className="inline-flex items-center gap-1.5" data-testid="analyzing-indicator">
              <StatusDot variant="accent" isPulsing label="Analyzing" />
              <Token label="ANALYZING" color="blue" />
            </div>
            <Button
              label="Halt"
              variant="destructive"
              size="sm"
              onClick={onCancel}
            />
          </>
        )}

        {status === 'interrupted' && (
          <div className="inline-flex items-center gap-1.5" data-testid="interrupted-indicator">
            <StatusDot variant="error" label="Interrupted" />
            <Token label="INTERRUPTED" color="red" />
          </div>
        )}

        {status === 'error' && (
          <div className="inline-flex items-center gap-1.5" data-testid="error-indicator">
            <StatusDot variant="error" label="Error" />
            <Token label="ERROR" color="red" />
          </div>
        )}

        {decision && (
          <Badge
            variant={decisionVariant(decision)}
            label={decision.toUpperCase()}
          />
        )}
      </div>
    </Section>
  )
}
