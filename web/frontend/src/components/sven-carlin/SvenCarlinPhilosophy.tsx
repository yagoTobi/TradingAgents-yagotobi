// SvenCarlinPhilosophy — market view, investment rules, quotes, and stock quadrant.

import { useState, useEffect } from 'react'
import { Banner } from '@astryxdesign/core/Banner'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Heading } from '@astryxdesign/core/Heading'
import { Spinner } from '@astryxdesign/core/Spinner'
import { Table } from '@astryxdesign/core/Table'
import { Text } from '@astryxdesign/core/Text'
import { requestJson } from '../../api/client'
import { QuadrantScatter, quadrantColumns } from './SvenCarlinPhilosophyQuadrant'
import type { QuadrantRow } from './SvenCarlinPhilosophyQuadrant'
import type {
  PhilosophyData,
  PhilosophyQuote,
  PhilosophyRule,
} from './svenCarlinTypes'

export function SvenCarlinPhilosophy() {
  const [data, setData] = useState<PhilosophyData | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    setLoading(true)
    setError(null)
    requestJson<PhilosophyData>('/api/sven-carlin/philosophy', {
      signal: controller.signal,
    })
      .then(setData)
      .catch((e: unknown) => {
        if (e instanceof Error && e.name === 'AbortError') return
        setError(e instanceof Error ? e.message : 'Failed to load philosophy')
      })
      .finally(() => setLoading(false))
    return () => controller.abort()
  }, [])

  if (loading) {
    return (
      <div className="flex items-center gap-2 py-4" data-testid="philosophy-loading">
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
        data-testid="philosophy-error"
      />
    )
  }
  if (!data) {
    return <EmptyState title="No philosophy data yet." data-testid="philosophy-empty" />
  }

  const rules = Array.isArray(data.philosophy?.rules)
    ? (data.philosophy.rules as PhilosophyRule[])
    : []
  const quotes = Array.isArray(data.philosophy?.quotes)
    ? (data.philosophy.quotes as PhilosophyQuote[])
    : []
  const points: QuadrantRow[] = Array.isArray(data.quadrant?.points)
    ? (data.quadrant.points as QuadrantRow[])
    : []

  const portfolioGroups = Array.from(new Set(rules.map((r) => r.portfolio ?? '')))

  return (
    <div className="space-y-8" data-testid="philosophy-content">
      {data.philosophy?.marketView2026 && (
        <div className="space-y-1">
          <Heading level={4}>Market View (2026)</Heading>
          <Text type="body" as="p">
            {String(data.philosophy.marketView2026)}
          </Text>
        </div>
      )}

      {rules.length > 0 && (
        <div className="space-y-4">
          <Heading level={4}>Investment Rules</Heading>
          {portfolioGroups.map((portfolio) => (
            <div key={portfolio} className="space-y-1">
              {portfolio && (
                <Text type="label" weight="semibold" display="block">
                  {portfolio}
                </Text>
              )}
              <ul className="list-disc list-inside space-y-0.5">
                {rules
                  .filter((r) => (r.portfolio ?? '') === portfolio)
                  .map((r, i) => (
                    <li key={i}>
                      <Text type="body">{r.rule}</Text>
                    </li>
                  ))}
              </ul>
            </div>
          ))}
        </div>
      )}

      {quotes.length > 0 && (
        <div className="space-y-3">
          <Heading level={4}>Quotes</Heading>
          {quotes.map((q, i) => (
            <blockquote key={i} className="border-l-2 border-primary pl-4 space-y-0.5">
              <Text type="body" color="secondary" as="p">
                &ldquo;{q.text}&rdquo;
              </Text>
              {(q.source ?? q.topic) && (
                <Text type="supporting" color="secondary" display="block">
                  {[q.source, q.topic].filter(Boolean).join(' — ')}
                </Text>
              )}
            </blockquote>
          ))}
        </div>
      )}

      {points.length > 0 && (
        <div className="space-y-4">
          <Heading level={4}>Stock Quadrant</Heading>
          <QuadrantScatter points={points} />
          <Table
            data={points}
            columns={quadrantColumns}
            idKey="ticker"
            density="compact"
          />
        </div>
      )}
    </div>
  )
}
