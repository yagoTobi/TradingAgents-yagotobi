import { Card } from '@astryxdesign/core/Card'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import MarkdownRenderer from '../common/MarkdownRenderer'
import type { AnalystItem } from './digestTypes'

function relativeTime(iso: string): string {
  const ms = Date.now() - new Date(iso).getTime()
  const mins = Math.floor(ms / 60_000)
  if (mins < 1) return 'just now'
  if (mins < 60) return `${mins} min ago`
  const hrs = Math.floor(mins / 60)
  if (hrs < 24) return `${hrs} hr ago`
  return `${Math.floor(hrs / 24)} d ago`
}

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
                    {a.updated_at ? ` · ${relativeTime(a.updated_at)}` : ''}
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
