import { useNavigate, useParams } from 'react-router-dom'
import { Banner } from '@astryxdesign/core/Banner'
import { Card } from '@astryxdesign/core/Card'
import { Divider } from '@astryxdesign/core/Divider'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Heading } from '@astryxdesign/core/Heading'
import { Spinner } from '@astryxdesign/core/Spinner'
import { Tab, TabList } from '@astryxdesign/core/TabList'
import { Text } from '@astryxdesign/core/Text'
import { PortfolioAllocation } from '../portfolio/PortfolioAllocation'
import type { PieSlice } from '../portfolio/portfolioTypes'
import { PortfolioLineChart } from './PortfolioLineChart'
import type { Portfolio, PortfolioSnapshot } from './svenCarlinTypes'
import { useSvenResource } from './useSvenResource'

const PORTFOLIO_LABELS: Record<string, string> = {
  model: 'Model',
  diversified: 'Diversified',
  personal: 'Personal',
  'old-educational': 'Educational (archived)',
}

const PORTFOLIO_ROLES: Record<string, string> = {
  model: 'Research benchmark',
  diversified: 'Real-money diversified implementation',
  personal: 'Concentrated personal capital',
  'old-educational': 'Archived learning portfolio',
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

function PortfolioDetail({ portfolio }: { portfolio: Portfolio }) {
  const snapshots = portfolio.snapshots ?? []
  const snap = snapshots[snapshots.length - 1] ?? null
  const recent = [...(portfolio.transactions ?? [])]
    .sort((a, b) => b.date.localeCompare(a.date))
    .slice(0, 5)

  return (
    <Card
      padding={4}
      data-testid={`portfolio-card-${portfolio.id}`}
    >
      <div className="space-y-6" data-testid="portfolio-detail">
        <div>
          <Text type="supporting" color="secondary" display="block">
            {PORTFOLIO_ROLES[portfolio.id] ?? 'Portfolio implementation'}
          </Text>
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

        <Divider label="Current snapshot" variant="strong" />

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div>
            <Text type="supporting" color="secondary" display="block">Latest value</Text>
            <Text type="large" weight="bold">
              {snap?.totalValueEUR == null
                ? '—'
                : `€${snap.totalValueEUR.toLocaleString(undefined, { maximumFractionDigits: 0 })}`}
            </Text>
            {snap?.date && (
              <Text type="supporting" color="secondary" display="block">{snap.date}</Text>
            )}
          </div>
          <div>
            <Text type="supporting" color="secondary" display="block">Cash</Text>
            <Text type="large" weight="bold">
              {snap?.cashWeightPct == null ? '—' : `${snap.cashWeightPct.toFixed(1)}%`}
            </Text>
          </div>
          <div>
            <Text type="supporting" color="secondary" display="block">Contribution model</Text>
            <Text type="body">
              {portfolio.contributionRule ?? portfolio.startingCapital ?? '—'}
            </Text>
          </div>
        </div>

        <Divider label="Status" />

        {portfolio.performanceNote && (
          <div>
            <Heading level={5}>Result and current status</Heading>
            <Text type="body" as="p">{portfolio.performanceNote}</Text>
          </div>
        )}

        <Divider label="Mandate and evidence" variant="strong" />

        <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
          <div className="space-y-4">
            {Array.isArray(portfolio.rules) && portfolio.rules.length > 0 && (
              <div>
                <Heading level={5}>Mandate and rules</Heading>
                <ul className="list-disc list-inside space-y-1 mt-1">
                  {portfolio.rules.map((rule, i) => (
                    <li key={i}><Text type="supporting">{rule}</Text></li>
                  ))}
                </ul>
              </div>
            )}

            {recent.length > 0 && (
              <div>
                <Heading level={5}>Recent decisions</Heading>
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

          <div className="space-y-6">
            {snap != null && <HoldingsAllocation snap={snap} />}
            <PortfolioLineChart snapshots={portfolio.snapshots} />
          </div>
        </div>
      </div>
    </Card>
  )
}

export function SvenCarlinPortfolios() {
  const navigate = useNavigate()
  const { portfolioId } = useParams<{ portfolioId: string }>()
  const { data, loading, error } = useSvenResource<{
    items: Portfolio[]
    total: number
  }>('/api/sven-carlin/portfolios')
  const items = Array.isArray(data?.items) ? data.items : []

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

  const selectedPortfolio =
    items.find((portfolio) => portfolio.id === portfolioId) ??
    items.find((portfolio) => portfolio.id === 'model') ??
    items[0]

  return (
    <div className="space-y-6" data-testid="portfolios-view">
      <div className="space-y-1">
        <Heading level={4}>Portfolio evidence</Heading>
        <Text type="body" as="p">
          These are not four competing watchlists. They show how the same research changes under different mandates, capital bases, and concentration limits.
        </Text>
        <Text type="supporting" as="p" color="secondary">
          Pick one portfolio to inspect its purpose, rules, current holdings, and recent decisions.
        </Text>
      </div>

      <TabList
        value={selectedPortfolio.id}
        onChange={(id) => navigate(`/sven-carlin/portfolios/${encodeURIComponent(id)}`)}
        size="sm"
        hasDivider
      >
        {items.map((portfolio) => (
          <Tab
            key={portfolio.id}
            value={portfolio.id}
            label={PORTFOLIO_LABELS[portfolio.id] ?? portfolio.name}
          />
        ))}
      </TabList>

      <PortfolioDetail portfolio={selectedPortfolio} />
    </div>
  )
}
