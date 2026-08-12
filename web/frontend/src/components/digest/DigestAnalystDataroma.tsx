import { Badge } from '@astryxdesign/core/Badge'
import { Card } from '@astryxdesign/core/Card'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Link } from '@astryxdesign/core/Link'
import MarkdownRenderer from '../common/MarkdownRenderer'
import type { AnalystItem, DataromaItem } from './digestTypes'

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
  dataroma: DataromaItem[]
}

export function DigestAnalystDataroma({ analysts, dataroma }: Props) {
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

      {/* Dataroma aggregates */}
      <section aria-label="Dataroma aggregates">
        <p className="text-xs text-secondary uppercase tracking-wider mb-3" aria-hidden="true">
          Dataroma aggregates
        </p>
        {dataroma.length === 0 ? (
          <EmptyState title="No Dataroma data yet." />
        ) : (
          <div className="space-y-3">
            {dataroma.map((d, i) => (
              <Card key={i} padding={4} data-testid="dataroma-card">
                <div className="flex items-start justify-between gap-2 mb-2">
                  <span className="text-sm font-medium text-primary">{d.investor_code}</span>
                  <div className="flex items-center gap-2 shrink-0">
                    {d.lag_note && (
                      <Badge
                        variant="neutral"
                        label={d.lag_note}
                        data-testid="lag-note"
                      />
                    )}
                    {d.source_url && (
                      <Link
                        href={d.source_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        data-testid="dataroma-citation"
                      >
                        Source ↗
                      </Link>
                    )}
                  </div>
                </div>
                <p className="text-xs text-primary leading-relaxed">{d.derived_summary}</p>
              </Card>
            ))}
          </div>
        )}
      </section>
    </>
  )
}
