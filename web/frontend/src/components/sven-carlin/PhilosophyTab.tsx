import { useState, useEffect, useCallback } from 'react'
import { Banner } from '@astryxdesign/core/Banner'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Heading } from '@astryxdesign/core/Heading'
import { Spinner } from '@astryxdesign/core/Spinner'
import { Table, pixel, proportional } from '@astryxdesign/core/Table'
import type { TableColumn } from '@astryxdesign/core/Table'
import { Text } from '@astryxdesign/core/Text'
import type { PhilosophyResponse, QuadrantPoint } from './svenCarlinTypes'

const API_BASE = import.meta.env.VITE_API_BASE ?? ''

const QUADRANT_COLUMNS: TableColumn<QuadrantPoint>[] = [
  {
    key: 'ticker',
    header: 'Ticker',
    width: pixel(80),
    renderCell: (row) => (
      <span className="font-medium text-primary">{row.ticker ?? '—'}</span>
    ),
  },
  {
    key: 'name',
    header: 'Name',
    width: proportional(2),
    renderCell: (row) => row.name ?? '—',
  },
  {
    key: 'risk',
    header: 'Risk',
    width: pixel(90),
    renderCell: (row) =>
      row.risk !== undefined ? String(row.risk) : '—',
  },
  {
    key: 'reward',
    header: 'Reward',
    width: pixel(90),
    renderCell: (row) =>
      row.reward !== undefined ? String(row.reward) : '—',
  },
]

// Quadrant points require Record<string, unknown> for Table compatibility
type QuadrantRow = QuadrantPoint & Record<string, unknown>

export function PhilosophyTab() {
  const [data, setData] = useState<PhilosophyResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const r = await fetch(`${API_BASE}/api/sven-carlin/philosophy`)
      if (!r.ok) throw new Error(`HTTP ${r.status}`)
      const json = (await r.json()) as PhilosophyResponse
      setData(json)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load philosophy')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  if (loading) {
    return (
      <div className="flex items-center gap-2 py-8" data-testid="philosophy-loading">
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
    return <EmptyState title="No philosophy data yet." isCompact data-testid="philosophy-empty" />
  }

  const { philosophy, quadrant } = data
  const rules = philosophy?.rules
  const quotes = philosophy?.quotes
  const marketView = philosophy?.marketView2026
  const summary = (philosophy as Record<string, unknown> | undefined)?.summary as
    | string
    | undefined
  const quadrantPoints: QuadrantRow[] = Array.isArray(quadrant?.points)
    ? (quadrant.points as QuadrantRow[])
    : []

  const hasContent =
    rules?.length ||
    quotes?.length ||
    marketView ||
    summary ||
    quadrantPoints.length

  if (!hasContent) {
    return <EmptyState title="No philosophy data yet." isCompact data-testid="philosophy-empty" />
  }

  return (
    <div className="space-y-6" data-testid="philosophy-tab">
      {/* Summary (fallback field from test fixture) */}
      {summary && (
        <section aria-label="Summary">
          <Text type="body" as="p" data-testid="philosophy-summary">
            {summary}
          </Text>
        </section>
      )}

      {/* Market view */}
      {marketView && (
        <section aria-label="Market view 2026">
          <Heading level={5}>Market View 2026</Heading>
          <Text type="body" as="p" data-testid="philosophy-market-view">
            {marketView}
          </Text>
        </section>
      )}

      {/* Investment rules */}
      {Array.isArray(rules) && rules.length > 0 && (
        <section aria-label="Investment rules" data-testid="philosophy-rules">
          <Heading level={5}>Investment Rules</Heading>
          <ul className="list-disc list-inside space-y-1 mt-2">
            {rules.map((rule, i) => (
              <li key={i} className="text-sm text-primary">
                {rule}
              </li>
            ))}
          </ul>
        </section>
      )}

      {/* Quotes */}
      {Array.isArray(quotes) && quotes.length > 0 && (
        <section aria-label="Quotes" data-testid="philosophy-quotes">
          <Heading level={5}>Quotes</Heading>
          <div className="space-y-3 mt-2">
            {quotes.map((quote, i) => (
              <blockquote
                key={i}
                className="border-s-2 border-accent ps-3 italic text-secondary text-sm"
              >
                {quote}
              </blockquote>
            ))}
          </div>
        </section>
      )}

      {/* Risk/reward quadrant as table */}
      {quadrantPoints.length > 0 && (
        <section aria-label="Risk / reward quadrant" data-testid="philosophy-quadrant">
          <Heading level={5}>Risk / Reward Quadrant</Heading>
          {quadrant?.note && (
            <Text type="supporting" as="p" data-testid="quadrant-note">
              {quadrant.note}
            </Text>
          )}
          {quadrant?.asOf && (
            <Text type="supporting">As of {quadrant.asOf}</Text>
          )}
          <div className="mt-2">
            <Table
              data={quadrantPoints}
              columns={QUADRANT_COLUMNS}
              idKey={(row) => row.ticker ?? String(Math.random())}
              density="compact"
              dividers="rows"
              data-testid="quadrant-table"
            />
          </div>
        </section>
      )}
    </div>
  )
}
