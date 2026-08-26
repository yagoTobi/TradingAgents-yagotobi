import { Card } from '@astryxdesign/core/Card'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import MarkdownRenderer from '../common/MarkdownRenderer'
import type { AnalystItem } from './digestTypes'
import { formatRelativeTime } from '../../utils/relativeTime'

interface Props {
  analysts: AnalystItem[]
}

export function DigestAnalystDataroma({ analysts }: Props) {
  return (
    <>
      {/* Analyst rolling views */}
      <section aria-label="Analyst rolling views">
        <p className="text-xs text-secondary uppercase tracking-wider mb-3" aria-hidden="true">
          Analyst rolling views
        </p>
        {analysts.length === 0 ? (
          <EmptyState title="No analyst summaries yet." />
        ) : (
          <div className="space-y-3">
            {analysts.map((a, i) => (
              <Card key={i} padding={4} data-testid="analyst-card">
                <div className="flex items-center justify-between mb-2">
                  <span className="text-sm font-medium text-primary" data-testid="analyst-name">
                    {a.channel_name ?? a.channel_id}
                    {a.channel_name && (
                      <span className="text-xs text-secondary"> · {a.channel_id}</span>
                    )}
                  </span>
                  <span className="text-xs text-secondary">
                    {a.window_n ?? 0} videos
                    {a.updated_at ? ` · ${formatRelativeTime(a.updated_at)}` : ''}
                  </span>
                </div>
                <div className="text-xs text-primary" data-testid="rolling-summary">
                  <MarkdownRenderer content={a.rolling_summary ?? ''} />
                </div>
              </Card>
            ))}
          </div>
        )}
      </section>
    </>
  )
}
