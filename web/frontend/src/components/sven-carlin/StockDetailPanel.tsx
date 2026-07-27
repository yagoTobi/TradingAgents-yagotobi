import { useState, useEffect } from 'react'
import { Badge } from '@astryxdesign/core/Badge'
import { Banner } from '@astryxdesign/core/Banner'
import { Button } from '@astryxdesign/core/Button'
import { Card } from '@astryxdesign/core/Card'
import { Heading } from '@astryxdesign/core/Heading'
import { Spinner } from '@astryxdesign/core/Spinner'
import { Text } from '@astryxdesign/core/Text'
import MarkdownRenderer from '../common/MarkdownRenderer'
import type { StockDetail } from './svenCarlinTypes'

const API_BASE = import.meta.env.VITE_API_BASE ?? ''

interface Props {
  ticker: string
  onClose: () => void
}

export function StockDetailPanel({ ticker, onClose }: Props) {
  const [detail, setDetail] = useState<StockDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError(null)
    fetch(`${API_BASE}/api/sven-carlin/stocks/${ticker}`)
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`)
        return r.json() as Promise<StockDetail>
      })
      .then((data) => {
        if (!cancelled) setDetail(data)
      })
      .catch((e: unknown) => {
        if (!cancelled)
          setError(e instanceof Error ? e.message : 'Failed to load stock detail')
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [ticker])

  return (
    <Card padding={4} data-testid="stock-detail-panel">
      <div className="flex items-center justify-between mb-4">
        <Heading level={4}>{loading ? ticker : (detail?.name ?? ticker)}</Heading>
        <Button
          label="Close"
          variant="ghost"
          size="sm"
          onClick={onClose}
          data-testid="stock-detail-close"
        />
      </div>

      {loading && (
        <div className="flex items-center gap-2 py-4">
          <Spinner />
        </div>
      )}

      {error && <Banner status="error" title={error} container="section" />}

      {!loading && !error && detail && (
        <div className="space-y-4">
          <div className="flex flex-wrap gap-3 text-sm">
            {detail.exchange && (
              <Text type="supporting">
                <span className="font-medium">Exchange:</span> {detail.exchange}
              </Text>
            )}
            {detail.country && (
              <Text type="supporting">
                <span className="font-medium">Country:</span> {detail.country}
              </Text>
            )}
            {detail.sector && (
              <Text type="supporting">
                <span className="font-medium">Sector:</span> {detail.sector}
              </Text>
            )}
            {detail.lynchType && (
              <Badge variant="blue" label={detail.lynchType} />
            )}
            {detail.ratingCurrent && (
              <Badge variant="neutral" label={`Rating: ${detail.ratingCurrent}`} />
            )}
            {typeof detail.priceAtAnalysis === 'number' && (
              <Text type="supporting">
                <span className="font-medium">Price at analysis:</span>{' '}
                {detail.priceAtAnalysis.toLocaleString()}{' '}
                {detail.currency ?? ''}
              </Text>
            )}
          </div>

          {detail.story && (
            <div className="space-y-2">
              {detail.story.what && (
                <div>
                  <Text type="label" weight="semibold">What</Text>
                  <Text type="body" as="p">{detail.story.what}</Text>
                </div>
              )}
              {detail.story.why && (
                <div>
                  <Text type="label" weight="semibold">Why</Text>
                  <Text type="body" as="p">{detail.story.why}</Text>
                </div>
              )}
              {detail.story.catch && (
                <div>
                  <Text type="label" weight="semibold">Catch</Text>
                  <Text type="body" as="p">{detail.story.catch}</Text>
                </div>
              )}
            </div>
          )}

          {detail.verdictQuote && (
            <blockquote className="border-s-2 border-accent ps-3 italic text-secondary text-sm">
              {detail.verdictQuote}
            </blockquote>
          )}

          {Array.isArray(detail.risks) && detail.risks.length > 0 && (
            <div>
              <Text type="label" weight="semibold">Risks</Text>
              <ul className="list-disc list-inside space-y-1 mt-1">
                {detail.risks.map((risk, i) => (
                  <li key={i} className="text-sm text-secondary">{risk}</li>
                ))}
              </ul>
            </div>
          )}

          {Array.isArray(detail.ratingHistory) && detail.ratingHistory.length > 0 && (
            <div>
              <Text type="label" weight="semibold">Rating history</Text>
              <div className="flex flex-wrap gap-2 mt-1">
                {detail.ratingHistory.map((entry, i) => (
                  <Badge
                    key={i}
                    variant="neutral"
                    label={`${entry.date ?? '?'}: ${entry.rating ?? '?'}`}
                  />
                ))}
              </div>
            </div>
          )}

          {detail.writeup?.body && (
            <div>
              <Text type="label" weight="semibold">Analysis writeup</Text>
              <div className="mt-2 text-sm" data-testid="stock-writeup">
                <MarkdownRenderer content={detail.writeup.body} />
              </div>
            </div>
          )}
        </div>
      )}
    </Card>
  )
}
