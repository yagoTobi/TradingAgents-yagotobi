import { useState, useEffect } from 'react'
import {
  LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer,
} from 'recharts'
import { Banner } from '@astryxdesign/core/Banner'
import { Card } from '@astryxdesign/core/Card'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Heading } from '@astryxdesign/core/Heading'
import { Spinner } from '@astryxdesign/core/Spinner'
import { Text } from '@astryxdesign/core/Text'
import { PortfolioAllocation } from '../portfolio/PortfolioAllocation'
import type { PieSlice } from '../portfolio/portfolioTypes'
import { useChartColors } from '../../hooks/useChartColors'
import type { Portfolio, PortfolioSnapshot, PortfolioTransaction } from './svenCarlinTypes'

const API_BASE = import.meta.env.VITE_API_BASE ?? ''

function latestSnapshot(snapshots: PortfolioSnapshot[] | undefined): PortfolioSnapshot | null {
  if (!Array.isArray(snapshots) || snapshots.length === 0) return null
  return snapshots[snapshots.length - 1]
}

function recentTransactions(
  transactions: PortfolioTransaction[] | undefined,
  n = 5,
): PortfolioTransaction[] {
  if (!Array.isArray(transactions)) return []
  return [...transactions].sort((a, b) => b.date.localeCompare(a.date)).slice(0, n)
}

function HoldingsAllocation({ snap }: { snap: PortfolioSnapshot }) {
  const withValue = (snap.positions ?? []).filter(
    (p): p is typeof p & { valueEUR: number } => p.valueEUR != null,
  )
  if (withValue.length === 0) return null

  const slices: PieSlice[] = withValue.map((p) => ({
    name: p.name ?? p.ticker,
    value: p.valueEUR,
  }))
  if (snap.cashEUR != null && snap.cashEUR > 0) {
    slices.push({ name: 'Cash', value: snap.cashEUR })
  }

  return (
    <div data-testid="holdings-chart">
      <PortfolioAllocation data={slices} heading="Current Holdings" />
    </div>
  )
}

function ValueHistoryChart({ snapshots }: { snapshots: PortfolioSnapshot[] | undefined }) {
  const chartColors = useChartColors()

  const points = (snapshots ?? [])
    .filter((s) => s.totalValueEUR != null)
    .map((s) => ({ date: s.date, value: s.totalValueEUR as number }))

  if (points.length < 2) return null

  const fmt = (v: number) =>
    v >= 1e6
      ? `€${(v / 1e6).toFixed(2)}M`
      : v >= 1e3
      ? `€${(v / 1e3).toFixed(1)}k`
      : `€${v.toFixed(0)}`

  const shortDate = (d: unknown) => {
    if (typeof d !== 'string') return String(d)
    const dt = new Date(`${d}T00:00:00`)
    return dt.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
  }

  return (
    <div data-testid="value-history-chart">
      <Text type="label" weight="semibold" display="block" className="mb-2">
        Portfolio Value Over Time
      </Text>
      <ResponsiveContainer width="100%" height={200}>
        <LineChart data={points} margin={{ top: 4, right: 4, bottom: 4, left: 0 }}>
          <XAxis
            dataKey="date"
            tickFormatter={shortDate}
            tick={{ fill: chartColors.axisTick, fontSize: 10 }}
            tickLine={false}
            axisLine={false}
            interval="preserveStartEnd"
          />
          <YAxis
            tickFormatter={fmt}
            tick={{ fill: chartColors.axisTick, fontSize: 10 }}
            tickLine={false}
            axisLine={false}
            width={60}
          />
          <Tooltip
            formatter={(value: number) => [fmt(value), 'Value']}
            labelFormatter={shortDate}
            contentStyle={{
              backgroundColor: chartColors.tooltipBackground,
              border: `1px solid ${chartColors.tooltipBorder}`,
              borderRadius: '6px',
              color: chartColors.tooltipText,
              fontSize: '12px',
            }}
          />
          <Line
            type="monotone"
            dataKey="value"
            stroke={chartColors.info}
            strokeWidth={2}
            dot={false}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

function PortfolioCard({ portfolio }: { portfolio: Portfolio }) {
  const snap = latestSnapshot(portfolio.snapshots)
  const recent = recentTransactions(portfolio.transactions)

  return (
    <Card padding={4} data-testid={`portfolio-card-${portfolio.id}`}>
      <div className="space-y-4">
        <div>
          <Heading level={4}>{portfolio.name}</Heading>
          {portfolio.startDate && (
            <Text type="supporting" color="secondary" as="p">
              Started {portfolio.startDate}
              {portfolio.startingCapital ? ` · ${portfolio.startingCapital}` : ''}
            </Text>
          )}
        </div>

        {portfolio.strategy && (
          <Text type="body" as="p">{portfolio.strategy}</Text>
        )}

        {portfolio.performanceNote && (
          <Text type="supporting" color="secondary" as="p" display="block">
            {portfolio.performanceNote}
          </Text>
        )}

        {Array.isArray(portfolio.rules) && portfolio.rules.length > 0 && (
          <div>
            <Text type="label" weight="semibold" display="block">Rules</Text>
            <ul className="list-disc list-inside space-y-0.5 mt-1">
              {portfolio.rules.map((rule, i) => (
                <li key={i}><Text type="supporting">{rule}</Text></li>
              ))}
            </ul>
          </div>
        )}

        {snap != null && snap.totalValueEUR != null && (
          <div>
            <Text type="label" weight="semibold" display="block">
              Latest Value ({snap.date})
            </Text>
            <Text type="large" weight="bold">
              {'\u20AC'}{snap.totalValueEUR.toLocaleString(undefined, { maximumFractionDigits: 0 })}
            </Text>
          </div>
        )}

        {/* Holdings composition — donut chart of current positions */}
        {snap != null && <HoldingsAllocation snap={snap} />}

        {/* Value over time — line chart across all snapshots */}
        <ValueHistoryChart snapshots={portfolio.snapshots} />

        {recent.length > 0 && (
          <div>
            <Text type="label" weight="semibold" display="block">Recent Transactions</Text>
            <ul className="space-y-1 mt-1">
              {recent.map((tx, i) => (
                <li key={i} className="flex flex-wrap gap-1 items-baseline">
                  <Text type="supporting" color="secondary">{tx.date}</Text>
                  <Text type="label" weight="semibold">
                    {tx.action.toUpperCase()}
                  </Text>
                  {tx.ticker && <Text type="supporting">{tx.ticker}</Text>}
                  {tx.name && <Text type="supporting" color="secondary">{tx.name}</Text>}
                  {tx.qty != null && (
                    <Text type="supporting" color="secondary">x{tx.qty}</Text>
                  )}
                  {tx.price && (
                    <Text type="supporting" color="secondary">@ {tx.price}</Text>
                  )}
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </Card>
  )
}

export function SvenCarlinPortfolios() {
  const [items, setItems] = useState<Portfolio[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    setLoading(true)
    setError(null)
    fetch(`${API_BASE}/api/sven-carlin/portfolios`)
      .then((r) => r.json() as Promise<{ items: Portfolio[]; total: number }>)
      .then((data) => {
        setItems(Array.isArray(data.items) ? data.items : [])
      })
      .catch((e: unknown) => {
        setError(e instanceof Error ? e.message : 'Failed to load portfolios')
      })
      .finally(() => setLoading(false))
  }, [])

  if (loading) {
    return (
      <div className="flex items-center gap-2 py-4" data-testid="portfolios-loading">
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
  if (items.length === 0) {
    return <EmptyState title="No portfolios yet." data-testid="portfolios-empty" />
  }

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2" data-testid="portfolios-grid">
      {items.map((p) => (
        <PortfolioCard key={p.id} portfolio={p} />
      ))}
    </div>
  )
}
