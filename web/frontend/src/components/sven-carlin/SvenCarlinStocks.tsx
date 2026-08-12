import { useState, useEffect, useCallback } from 'react'
import type { ReactNode } from 'react'
import { Badge } from '@astryxdesign/core/Badge'
import { Banner } from '@astryxdesign/core/Banner'
import { Button } from '@astryxdesign/core/Button'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Heading } from '@astryxdesign/core/Heading'
import { Spinner } from '@astryxdesign/core/Spinner'
import { Table, proportional } from '@astryxdesign/core/Table'
import type { TableColumn } from '@astryxdesign/core/Table'
import { Text } from '@astryxdesign/core/Text'
import { requestJson } from '../../api/client'
import MarkdownRenderer from '../common/MarkdownRenderer'
import type { StockDetail, StockSummary } from './svenCarlinTypes'

function makeListColumns(
  onSelect: (ticker: string) => void,
): TableColumn<StockSummary>[] {
  return [
    {
      key: 'ticker',
      header: 'Ticker',
      width: proportional(1),
      renderCell: (row: StockSummary): ReactNode => (
        <button
          className="text-accent underline hover:opacity-75 font-medium"
          onClick={() => onSelect(row.ticker as string)}
          data-testid="stock-ticker-btn"
        >
          {row.ticker as string}
        </button>
      ),
    },
    { key: 'name', header: 'Name', width: proportional(3) },
    { key: 'sector', header: 'Sector', width: proportional(2) },
    { key: 'lynchType', header: 'Lynch Type', width: proportional(1) },
    {
      key: 'ratingCurrent',
      header: 'Rating',
      width: proportional(2),
      renderCell: (row: StockSummary): ReactNode => {
        const r = row.ratingCurrent as string | null | undefined
        if (!r) return '—'
        const variant: 'success' | 'orange' | 'neutral' =
          /buy/i.test(r) ? 'success' : /not|wait/i.test(r) ? 'orange' : 'neutral'
        return <Badge variant={variant} label={r} />
      },
    },
  ]
}

function StockDetailView({
  ticker,
  onBack,
}: {
  ticker: string
  onBack: () => void
}) {
  const [detail, setDetail] = useState<StockDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    setLoading(true)
    setError(null)
    requestJson<StockDetail>(`/api/sven-carlin/stocks/${encodeURIComponent(ticker)}`, {
      signal: controller.signal,
    })
      .then(setDetail)
      .catch((e: unknown) => {
        if (e instanceof Error && e.name === 'AbortError') return
        setError(e instanceof Error ? e.message : 'Failed to load')
      })
      .finally(() => setLoading(false))
    return () => controller.abort()
  }, [ticker])

  return (
    <div className="space-y-4" data-testid="stock-detail">
      <Button label="← Back" variant="ghost" onClick={onBack} />
      {loading && (
        <div className="flex items-center gap-2 py-4">
          <Spinner />
        </div>
      )}
      {error && <Banner status="error" title={error} container="section" />}
      {detail && (
        <div className="space-y-6">
          <div>
            <Heading level={4}>{detail.name ?? detail.ticker}</Heading>
            <Text type="supporting" as="p">
              {[detail.exchange, detail.country, detail.sector].filter(Boolean).join(' · ')}
            </Text>
            {detail.ratingCurrent && (
              <Badge
                variant={/buy/i.test(detail.ratingCurrent) ? 'success' : 'neutral'}
                label={detail.ratingCurrent}
              />
            )}
          </div>

          {detail.story && (
            <div className="space-y-2">
              <Heading level={5}>The Story</Heading>
              {detail.story.what && (
                <Text as="p" type="body">
                  <Text type="label" weight="semibold">What: </Text>
                  {detail.story.what}
                </Text>
              )}
              {detail.story.why && (
                <Text as="p" type="body">
                  <Text type="label" weight="semibold">Why: </Text>
                  {detail.story.why}
                </Text>
              )}
              {detail.story.catch && (
                <Text as="p" type="body">
                  <Text type="label" weight="semibold">Catch: </Text>
                  {detail.story.catch}
                </Text>
              )}
            </div>
          )}

          {Array.isArray(detail.risks) && detail.risks.length > 0 && (
            <div className="space-y-1">
              <Heading level={5}>Risks</Heading>
              <ul className="list-disc list-inside space-y-1">
                {detail.risks.map((risk, i) => (
                  <li key={i}>
                    <Text type="label" weight="medium">{risk.title}</Text>
                    {risk.plain && (
                      <Text type="supporting" as="span"> — {risk.plain}</Text>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {Array.isArray(detail.ratingHistory) && detail.ratingHistory.length > 0 && (
            <div className="space-y-1">
              <Heading level={5}>Rating History</Heading>
              <ul className="space-y-1">
                {detail.ratingHistory.map((entry, i) => (
                  <li key={i} className="flex gap-2">
                    <Text type="supporting" color="secondary">{entry.date}</Text>
                    <Text type="body">{entry.rating}</Text>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {detail.verdictQuote && (
            <blockquote className="border-l-2 border-primary pl-4">
              <Text type="body" color="secondary">"{detail.verdictQuote}"</Text>
            </blockquote>
          )}

          {detail.writeup?.body && (
            <div className="space-y-2">
              <Heading level={5}>Analysis</Heading>
              <MarkdownRenderer content={detail.writeup.body} />
            </div>
          )}
        </div>
      )}
    </div>
  )
}

export function SvenCarlinStocks() {
  const [items, setItems] = useState<StockSummary[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [selectedTicker, setSelectedTicker] = useState<string | null>(null)

  const handleSelect = useCallback((ticker: string) => setSelectedTicker(ticker), [])
  const columns = makeListColumns(handleSelect)

  const fetchList = useCallback((signal?: AbortSignal) => {
    setLoading(true)
    setError(null)
    requestJson<{ items: StockSummary[]; total: number }>('/api/sven-carlin/stocks', {
      signal,
    })
      .then((data) => {
        setItems(Array.isArray(data.items) ? data.items : [])
      })
      .catch((e: unknown) => {
        if (e instanceof Error && e.name === 'AbortError') return
        setError(e instanceof Error ? e.message : 'Failed to load stocks')
      })
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    fetchList(controller.signal)
    return () => controller.abort()
  }, [fetchList])

  if (selectedTicker) {
    return (
      <StockDetailView
        ticker={selectedTicker}
        onBack={() => setSelectedTicker(null)}
      />
    )
  }

  if (loading) {
    return (
      <div className="flex items-center gap-2 py-4" data-testid="stocks-loading">
        <Spinner />
      </div>
    )
  }
  if (error) {
    return <Banner status="error" title={error} container="section" data-testid="stocks-error" />
  }
  if (items.length === 0) {
    return <EmptyState title="No stocks yet." data-testid="stocks-empty" />
  }

  return (
    <div data-testid="stocks-table">
      <Text type="supporting" as="p" color="secondary" display="block">
        Click a ticker to view full analysis.
      </Text>
      <Table
        data={items}
        columns={columns}
        idKey="ticker"
        density="compact"
        hasHover
        textOverflow="truncate"
      />
    </div>
  )
}
