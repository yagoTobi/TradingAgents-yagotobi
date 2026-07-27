import { useState, useEffect, useCallback } from 'react'
import { Banner } from '@astryxdesign/core/Banner'
import { Card } from '@astryxdesign/core/Card'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Heading } from '@astryxdesign/core/Heading'
import { Spinner } from '@astryxdesign/core/Spinner'
import { Text } from '@astryxdesign/core/Text'
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
} from 'recharts'
import type { Portfolio, PortfoliosResponse } from './svenCarlinTypes'

const API_BASE = import.meta.env.VITE_API_BASE ?? ''

// ── Snapshot normalisation ────────────────────────────────────────────────────

interface SnapshotPoint {
  date: string
  value: number
}

function extractSnapshots(snapshots: unknown): SnapshotPoint[] | null {
  if (!Array.isArray(snapshots) || snapshots.length === 0) return null
  const first = snapshots[0]
  if (typeof first !== 'object' || first === null) return null
  // Detect common field names
  const dateKey = 'date' in first ? 'date' : 'month' in first ? 'month' : null
  const valKey =
    'value' in first
      ? 'value'
      : 'portfolio_value' in first
        ? 'portfolio_value'
        : 'portfolioValue' in first
          ? 'portfolioValue'
          : null
  if (!dateKey || !valKey) return null
  const points: SnapshotPoint[] = []
  for (const item of snapshots) {
    const d = (item as Record<string, unknown>)[dateKey]
    const v = (item as Record<string, unknown>)[valKey]
    if (typeof d === 'string' && typeof v === 'number') {
      points.push({ date: d, value: v })
    }
  }
  return points.length >= 2 ? points : null
}

// ── Portfolio card ────────────────────────────────────────────────────────────

interface PortfolioCardProps {
  portfolio: Portfolio
}

function PortfolioCard({ portfolio }: PortfolioCardProps) {
  const snapPoints = extractSnapshots(portfolio.snapshots)

  return (
    <Card padding={4} data-testid="portfolio-card">
      <div className="space-y-3">
        {/* Header */}
        <div className="flex items-start justify-between gap-4">
          <Heading level={5}>{portfolio.name ?? portfolio.id}</Heading>
          {portfolio.startDate && (
            <Text type="supporting">Started {portfolio.startDate}</Text>
          )}
        </div>

        {/* Strategy */}
        {portfolio.strategy && (
          <Text type="body" as="p">{portfolio.strategy}</Text>
        )}

        {/* Performance note */}
        {portfolio.performanceNote && (
          <Text type="supporting" as="p">{portfolio.performanceNote}</Text>
        )}

        {/* Rules */}
        {Array.isArray(portfolio.rules) && portfolio.rules.length > 0 && (
          <div>
            <Text type="label" weight="semibold">Rules</Text>
            <ul className="list-disc list-inside space-y-1 mt-1">
              {portfolio.rules.map((rule, i) => (
                <li key={i} className="text-sm text-secondary">{rule}</li>
              ))}
            </ul>
          </div>
        )}

        {/* Contribution rule */}
        {portfolio.contributionRule && (
          <Text type="supporting">
            <span className="font-medium">Contributions:</span>{' '}
            {portfolio.contributionRule}
          </Text>
        )}

        {/* Sparkline chart */}
        {snapPoints && (
          <div data-testid="portfolio-chart">
            <Text type="label" weight="semibold">Performance</Text>
            <div className="mt-2 h-32">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={snapPoints}>
                  <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                  <YAxis tick={{ fontSize: 10 }} />
                  <Tooltip />
                  <Line
                    type="monotone"
                    dataKey="value"
                    dot={false}
                    strokeWidth={2}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}
      </div>
    </Card>
  )
}

// ── Portfolios tab ────────────────────────────────────────────────────────────

export function PortfoliosTab() {
  const [portfolios, setPortfolios] = useState<Portfolio[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const r = await fetch(`${API_BASE}/api/sven-carlin/portfolios`)
      if (!r.ok) throw new Error(`HTTP ${r.status}`)
      const data = (await r.json()) as PortfoliosResponse
      setPortfolios(Array.isArray(data.items) ? data.items : [])
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load portfolios')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  if (loading) {
    return (
      <div className="flex items-center gap-2 py-8" data-testid="portfolios-loading">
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
        data-testid="portfolios-error"
      />
    )
  }

  if (portfolios.length === 0) {
    return (
      <EmptyState title="No portfolios yet." isCompact data-testid="portfolios-empty" />
    )
  }

  return (
    <div className="space-y-4" data-testid="portfolios-tab">
      {portfolios.map((p) => (
        <PortfolioCard key={p.id} portfolio={p} />
      ))}
    </div>
  )
}
