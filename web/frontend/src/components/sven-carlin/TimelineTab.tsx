import { useState, useEffect, useCallback } from 'react'
import { Banner } from '@astryxdesign/core/Banner'
import { Badge } from '@astryxdesign/core/Badge'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Spinner } from '@astryxdesign/core/Spinner'
import { Table, pixel, proportional } from '@astryxdesign/core/Table'
import type { TableColumn } from '@astryxdesign/core/Table'
import type { TimelineEvent, TimelineResponse } from './svenCarlinTypes'

const API_BASE = import.meta.env.VITE_API_BASE ?? ''

const COLUMNS: TableColumn<TimelineEvent>[] = [
  {
    key: 'date',
    header: 'Date',
    width: pixel(100),
    renderCell: (row) => (
      <span className="text-secondary tabular-nums">{row.date}</span>
    ),
  },
  {
    key: 'ticker',
    header: 'Ticker',
    width: pixel(80),
    renderCell: (row) =>
      row.ticker ? <Badge variant="neutral" label={row.ticker} /> : <></>,
  },
  {
    key: 'kind',
    header: 'Kind',
    width: pixel(110),
    renderCell: (row) =>
      row.kind ?? row.type ?? '—',
  },
  {
    key: 'title',
    header: 'Title',
    width: proportional(2),
    renderCell: (row) => row.title ?? '—',
  },
  {
    key: 'summary',
    header: 'Summary',
    width: proportional(3),
    renderCell: (row) => row.summary ?? '—',
  },
]

export function TimelineTab() {
  const [events, setEvents] = useState<TimelineEvent[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [tickerFilter, setTickerFilter] = useState('')

  const load = useCallback(async (ticker: string) => {
    setLoading(true)
    setError(null)
    try {
      const qs = new URLSearchParams({ limit: '200' })
      if (ticker) qs.set('ticker', ticker)
      const r = await fetch(`${API_BASE}/api/sven-carlin/timeline?${qs.toString()}`)
      if (!r.ok) throw new Error(`HTTP ${r.status}`)
      const data = (await r.json()) as TimelineResponse
      const items = Array.isArray(data.items) ? [...data.items] : []
      // Sort descending by date (defensive: backend may not guarantee order)
      items.sort((a, b) => b.date.localeCompare(a.date))
      setEvents(items)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load timeline')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load('')
  }, [load])

  function handleFilterSubmit(e: React.FormEvent) {
    e.preventDefault()
    load(tickerFilter.trim().toUpperCase())
  }

  function handleFilterClear() {
    setTickerFilter('')
    load('')
  }

  return (
    <div className="space-y-4" data-testid="timeline-tab">
      {/* Ticker filter */}
      <form
        onSubmit={handleFilterSubmit}
        className="flex items-center gap-2"
        data-testid="timeline-filter-form"
      >
        <input
          type="text"
          value={tickerFilter}
          onChange={(e) => setTickerFilter(e.target.value)}
          placeholder="Filter by ticker…"
          className="rounded border border-neutral px-3 py-1 text-sm bg-surface text-primary"
          data-testid="timeline-ticker-input"
        />
        <button
          type="submit"
          className="rounded px-3 py-1 text-sm bg-surface border border-neutral text-primary"
          data-testid="timeline-filter-btn"
        >
          Filter
        </button>
        {tickerFilter && (
          <button
            type="button"
            onClick={handleFilterClear}
            className="text-sm text-secondary underline"
            data-testid="timeline-filter-clear"
          >
            Clear
          </button>
        )}
      </form>

      {loading && (
        <div className="flex items-center gap-2 py-8" data-testid="timeline-loading">
          <Spinner />
        </div>
      )}

      {error && (
        <Banner
          status="error"
          title={error}
          container="section"
          data-testid="timeline-error"
        />
      )}

      {!loading && !error && events.length === 0 && (
        <EmptyState title="No timeline events." isCompact data-testid="timeline-empty" />
      )}

      {!loading && !error && events.length > 0 && (
        <Table
          data={events}
          columns={COLUMNS}
          idKey={(row) => `${row.date}-${row.title ?? ''}`}
          density="compact"
          dividers="rows"
          hasHover
          data-testid="timeline-table"
        />
      )}
    </div>
  )
}
