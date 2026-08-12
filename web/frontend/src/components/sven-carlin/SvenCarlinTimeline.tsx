import { useState, useEffect } from 'react'
import { Banner } from '@astryxdesign/core/Banner'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Spinner } from '@astryxdesign/core/Spinner'
import { Text } from '@astryxdesign/core/Text'
import { requestJson } from '../../api/client'
import type { TimelineEvent } from './svenCarlinTypes'

export function SvenCarlinTimeline() {
  const [items, setItems] = useState<TimelineEvent[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    setLoading(true)
    setError(null)
    requestJson<{ items: TimelineEvent[]; total: number }>(
      '/api/sven-carlin/timeline?limit=200',
      { signal: controller.signal },
    )
      .then((data) => {
        const raw = Array.isArray(data.items) ? data.items : []
        // Sort descending by date client-side — do not assume backend order.
        const sorted = [...raw].sort((a, b) => b.date.localeCompare(a.date))
        setItems(sorted)
      })
      .catch((e: unknown) => {
        if (e instanceof Error && e.name === 'AbortError') return
        setError(e instanceof Error ? e.message : 'Failed to load timeline')
      })
      .finally(() => setLoading(false))
    return () => controller.abort()
  }, [])

  if (loading) {
    return (
      <div className="flex items-center gap-2 py-4" data-testid="timeline-loading">
        <Spinner />
      </div>
    )
  }
  if (error) {
    return (
      <Banner
        status="error"
        title={error}
        container="section"
        data-testid="timeline-error"
      />
    )
  }
  if (items.length === 0) {
    return <EmptyState title="No timeline events yet." data-testid="timeline-empty" />
  }

  return (
    <ul className="space-y-3" data-testid="timeline-list">
      {items.map((event, i) => (
        <li key={`${event.date}-${i}`} className="flex gap-3 items-start">
          <Text
            type="supporting"
            color="secondary"
            display="block"
          >
            {event.date}
          </Text>
          <div className="flex-1 space-y-0.5">
            <Text type="label" weight="medium" display="block">
              {event.title}
            </Text>
            {event.ticker && (
              <Text type="supporting" color="secondary" display="block">
                {event.ticker}
              </Text>
            )}
            {event.summary && (
              <Text type="supporting" color="secondary" as="p">
                {event.summary}
              </Text>
            )}
          </div>
        </li>
      ))}
    </ul>
  )
}
