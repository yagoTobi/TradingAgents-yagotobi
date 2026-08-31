import { useEffect, useMemo, useState } from 'react'
import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { Banner } from '@astryxdesign/core/Banner'
import { Button } from '@astryxdesign/core/Button'
import { Card } from '@astryxdesign/core/Card'
import { Collapsible } from '@astryxdesign/core/Collapsible'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Grid } from '@astryxdesign/core/Grid'
import { Heading } from '@astryxdesign/core/Heading'
import { IconButton } from '@astryxdesign/core/IconButton'
import { Section } from '@astryxdesign/core/Section'
import { Spinner } from '@astryxdesign/core/Spinner'
import { Tab, TabList } from '@astryxdesign/core/TabList'
import { Text } from '@astryxdesign/core/Text'
import { Tooltip } from '@astryxdesign/core/Tooltip'
import { Info } from 'lucide-react'
import { EChart } from '../components/common/EChart'
import { buildTimeSeriesLineOption } from '../components/common/echartOptions'
import { PortfolioRiskPositionTable } from '../components/portfolio-analytics/PortfolioRiskPositionTable'
import {
  buildTradingCurrencyRows,
  TradingCurrencyProxyChart,
} from '../components/portfolio-analytics/TradingCurrencyProxyChart'
import type {
  MandateRule,
  PortfolioAnalytics,
  PortfolioBackcast,
} from '../components/portfolio-analytics/types'
import { usePortfolioAnalytics } from '../components/portfolio-analytics/usePortfolioAnalytics'
import { PortfolioAllocation } from '../components/portfolio/PortfolioAllocation'
import { PortfolioConcentrationTreemap } from '../components/portfolio/PortfolioConcentrationTreemap'
import type { PieSlice } from '../components/portfolio/portfolioTypes'
import { useChartColors } from '../hooks/useChartColors'
import { usePortfolioData } from '../hooks/usePortfolioData'
import { requestJson } from '../api/client'

type TabId = 'overview' | 'mandate' | 'risk' | 'backcast' | 'data-quality'
const TABS: Array<{ id: TabId; label: string }> = [
  { id: 'overview', label: 'Overview' },
  { id: 'mandate', label: 'Mandate' },
  { id: 'risk', label: 'Risk' },
  { id: 'backcast', label: 'Backcast' },
  { id: 'data-quality', label: 'Data Quality' },
]

const eur = new Intl.NumberFormat('en-GB', { style: 'currency', currency: 'EUR', maximumFractionDigits: 0 })
const pct = (value?: number | null) => value == null ? '—' : `${(value * 100).toFixed(2)}%`

function Metric({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <Card padding={4}>
      <Text type="supporting" color="secondary" display="block">{label}</Text>
      <Text type="large" weight="bold" display="block">{value}</Text>
      {note && <Text type="supporting" color="secondary">{note}</Text>}
    </Card>
  )
}

function Overview({ data }: { data: PortfolioAnalytics }) {
  const colors = useChartColors()
  const attribution = data.attribution ?? []
  const chart = useMemo(() => buildTimeSeriesLineOption({
    points: data.performance.series.map((point) => ({ date: point.date, value: point.nav })),
    chartColors: colors,
    lineColor: colors.info,
    seriesName: 'NAV',
    valueFormatter: (value) => eur.format(value),
    showArea: true,
  }), [colors, data.performance.series])

  if (!data.performance.available) {
    return <EmptyState title="No portfolio performance history is stored yet." />
  }
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Metric label="Current NAV" value={eur.format(data.performance.ending_nav ?? 0)} note={data.performance.to_date} />
        <Metric label="Net contributed" value={eur.format(data.performance.net_external_contributions ?? 0)} />
        <Metric label="Investment result" value={eur.format(data.performance.net_investment_result ?? 0)} />
        <Metric label="Time-weighted return" value={pct(data.performance.twr)} note={`XIRR ${pct(data.performance.xirr)}`} />
      </div>
      <Card padding={4}>
        <Heading level={4}>Account value</Heading>
        <EChart option={chart} ariaLabel="IBKR account NAV history" testId="portfolio-nav-chart" />
      </Card>
      <Card padding={4}>
        <Heading level={4}>Return attribution</Heading>
        {attribution.some((item) => item.value !== 0)
          ? (
            <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2 xl:grid-cols-3">
              {attribution.filter((item) => item.value !== 0).map((item) => (
                <div key={item.label} className="flex justify-between gap-4 border-b border-border py-2">
                  <Text>{item.label}</Text><Text weight="bold">{eur.format(item.value)}</Text>
                </div>
              ))}
            </div>
          )
          : <Text type="supporting" color="secondary">No official attribution is available for this period.</Text>}
      </Card>
    </div>
  )
}

function MandateView({
  data,
  reload,
}: {
  data: PortfolioAnalytics
  reload: () => Promise<void>
}) {
  const mandate = data.mandate
  const [editing, setEditing] = useState(false)
  const [objective, setObjective] = useState(mandate.objective)
  const [benchmark, setBenchmark] = useState(mandate.benchmark)
  const [timeHorizon, setTimeHorizon] = useState(mandate.time_horizon)
  const [liquidityNeeds, setLiquidityNeeds] = useState(mandate.liquidity_needs)
  const [drawdownTolerance, setDrawdownTolerance] = useState(mandate.drawdown_tolerance)
  const [exclusions, setExclusions] = useState(mandate.exclusions.join('\n'))
  const [ruleDrafts, setRuleDrafts] = useState<MandateRule[]>(mandate.rules)
  const [draftId, setDraftId] = useState<string | null>(null)
  const [saveError, setSaveError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  const saveDraft = async () => {
    setSaving(true)
    setSaveError(null)
    try {
      const draft = await requestJson<{ mandate_id: string }>(
        '/api/portfolio/analytics/mandates',
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            version_label: `M-2026-08-29-v${Date.now()}`,
            effective_from: '2026-08-29',
            objective,
            base_currency: mandate.base_currency,
            benchmark,
            time_horizon: timeHorizon,
            liquidity_needs: liquidityNeeds,
            drawdown_tolerance: drawdownTolerance,
            exclusions: exclusions.split('\n').map((item) => item.trim()).filter(Boolean),
            notes: mandate.notes,
            rules: ruleDrafts,
          }),
        },
      )
      setDraftId(draft.mandate_id)
      setEditing(false)
    } catch (caught) {
      setSaveError(caught instanceof Error ? caught.message : 'Draft could not be saved')
    } finally {
      setSaving(false)
    }
  }

  const activateDraft = async () => {
    if (!draftId) return
    setSaving(true)
    setSaveError(null)
    try {
      await requestJson(`/api/portfolio/analytics/mandates/${encodeURIComponent(draftId)}/activate`, {
        method: 'POST',
      })
      setDraftId(null)
      await reload()
    } catch (caught) {
      setSaveError(caught instanceof Error ? caught.message : 'Draft could not be activated')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="space-y-4">
      <Banner title={`${mandate.version_label} · ${mandate.status}`} status="info">
        Effective {mandate.effective_from}. It is not applied retroactively.
      </Banner>
      <Card padding={4}>
        <div className="mb-4 flex flex-wrap justify-between gap-3">
          <Heading level={4}>Mandate definition</Heading>
          <Button label={editing ? 'Cancel edit' : 'Edit mandate'} variant="secondary" onClick={() => setEditing(!editing)}>
            {editing ? 'Cancel' : 'Edit mandate'}
          </Button>
        </div>
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <div>
            <Heading level={4}>Objective</Heading>
            {editing
              ? <textarea aria-label="Mandate objective" className="mt-2 min-h-28 w-full rounded border border-border bg-surface p-3" value={objective} onChange={(event) => setObjective(event.target.value)} />
              : <Text as="p">{mandate.objective}</Text>}
          </div>
          <div>
            <Heading level={4}>Benchmark</Heading>
            {editing
              ? <textarea aria-label="Mandate benchmark" className="mt-2 min-h-28 w-full rounded border border-border bg-surface p-3" value={benchmark} onChange={(event) => setBenchmark(event.target.value)} />
              : <Text as="p">{mandate.benchmark}</Text>}
          </div>
          <div>
            <Heading level={4}>Time horizon</Heading>
            {editing
              ? <input aria-label="Mandate time horizon" className="mt-2 w-full rounded border border-border bg-surface p-3" value={timeHorizon} onChange={(event) => setTimeHorizon(event.target.value)} />
              : <Text as="p">{mandate.time_horizon}</Text>}
          </div>
          <div>
            <Heading level={4}>Liquidity</Heading>
            {editing
              ? <textarea aria-label="Mandate liquidity needs" className="mt-2 min-h-24 w-full rounded border border-border bg-surface p-3" value={liquidityNeeds} onChange={(event) => setLiquidityNeeds(event.target.value)} />
              : <Text as="p">{mandate.liquidity_needs}</Text>}
          </div>
          <div>
            <Heading level={4}>Drawdown tolerance</Heading>
            {editing
              ? <textarea aria-label="Mandate drawdown tolerance" className="mt-2 min-h-24 w-full rounded border border-border bg-surface p-3" value={drawdownTolerance} onChange={(event) => setDrawdownTolerance(event.target.value)} />
              : <Text as="p">{mandate.drawdown_tolerance}</Text>}
          </div>
          <div>
            <Heading level={4}>Explicit exclusions</Heading>
            {editing
              ? <textarea aria-label="Mandate exclusions" className="mt-2 min-h-24 w-full rounded border border-border bg-surface p-3" value={exclusions} onChange={(event) => setExclusions(event.target.value)} />
              : <Text as="p">{mandate.exclusions.join(' · ')}</Text>}
          </div>
        </div>
        {editing && (
          <div className="mt-4 flex justify-end">
            <Button label="Save mandate draft" isLoading={saving} onClick={saveDraft}>Save draft</Button>
          </div>
        )}
      </Card>
      <Card padding={4}>
        <Heading level={4}>Policy versus current portfolio</Heading>
        <Text type="supporting" color="secondary" as="p">
          As of {data.mandate_compliance.as_of_date ?? '—'} · mapped coverage {pct(data.mandate_compliance.mapping_coverage)}
        </Text>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead><tr><th>Rule</th><th>Actual</th><th>Min</th><th>Target</th><th>Max</th><th>Status</th></tr></thead>
            <tbody>{data.mandate_compliance.rules.map((rule) => {
              const draft = ruleDrafts.find((item) => item.rule_key === rule.rule_key)
              const fields = ['minimum_percent', 'target_percent', 'maximum_percent'] as const
              return (
                <tr key={rule.rule_key} className="border-t border-border">
                  <td className="py-2">{rule.label}</td>
                  <td>{rule.actual_percent == null ? '—' : `${rule.actual_percent.toFixed(1)}%`}{rule.detail ? ` (${rule.detail})` : ''}</td>
                  {fields.map((field) => (
                    <td key={field}>
                      {editing && draft
                        ? (
                          <input
                            aria-label={`${rule.label} ${field}`}
                            className="w-20 rounded border border-border bg-surface px-2 py-1"
                            type="number"
                            step="0.1"
                            value={draft[field] ?? ''}
                            onChange={(event) => {
                              const value = event.target.value === '' ? null : Number(event.target.value)
                              setRuleDrafts((current) => current.map((item) => (
                                item.rule_key === rule.rule_key ? { ...item, [field]: value } : item
                              )))
                            }}
                          />
                        )
                        : rule[field] == null ? '—' : `${rule[field]}%`}
                    </td>
                  ))}
                  <td className="capitalize">{rule.status}</td>
                </tr>
              )
            })}</tbody>
          </table>
        </div>
      </Card>
      {draftId && (
        <Banner title="Draft saved" status="success">
          Review complete? Activate it explicitly.
          <div className="mt-3"><Button label="Activate draft" isLoading={saving} onClick={activateDraft}>Activate draft</Button></div>
        </Banner>
      )}
      {saveError && <Banner title="Mandate update failed" status="error">{saveError}</Banner>}
    </div>
  )
}

function RiskView({ data }: { data: PortfolioAnalytics }) {
  const colors = useChartColors()
  const {
    portfolio,
    portfolioLoading,
    portfolioError,
  } = usePortfolioData()
  const dailyReturns = data.performance.daily_returns ?? []
  const drawdowns = data.performance.drawdowns ?? []
  const positions = useMemo(() => portfolio?.positions ?? [], [portfolio])
  const currentConcentration = useMemo(() => {
    if (!portfolio) return null
    const values = positions
      .filter((position) => position.value > 0)
      .map((position) => position.value)
      .sort((left, right) => right - left)
    const total = values.reduce((sum, value) => sum + value, 0)
    const weights = total > 0 ? values.map((value) => value / total) : []
    const hhi = weights.reduce((sum, weight) => sum + weight ** 2, 0)
    return {
      positionCount: weights.length,
      largestPositionWeight: weights[0] ?? 0,
      top5Weight: weights.slice(0, 5).reduce((sum, weight) => sum + weight, 0),
      top10Weight: weights.slice(0, 10).reduce((sum, weight) => sum + weight, 0),
      hhi,
      effectivePositionCount: hhi > 0 ? 1 / hhi : 0,
    }
  }, [portfolio, positions])
  const positionCount = currentConcentration?.positionCount
    ?? data.risk.position_count
    ?? data.risk.top_positions.length
  const effectivePositionCount = currentConcentration?.effectivePositionCount
    ?? data.risk.effective_position_count
    ?? (data.risk.hhi > 0 ? 1 / data.risk.hhi : 0)
  const largestPositionWeight = currentConcentration?.largestPositionWeight
    ?? data.risk.largest_position_weight
    ?? data.risk.top_positions[0]?.weight
    ?? 0
  const top5Weight = currentConcentration?.top5Weight ?? data.risk.top_5_weight
  const top10Weight = currentConcentration?.top10Weight
    ?? data.risk.top_10_weight
    ?? data.risk.top_positions.reduce((total, row) => total + row.weight, 0)
  const hhi = currentConcentration?.hhi ?? data.risk.hhi
  const allocation = useMemo((): { data: PieSlice[]; heading: string } => {
    if ((portfolio?.allocation_by_subcategory.length ?? 0) > 0) {
      return {
        heading: 'Allocation by mandate sleeve',
        data: portfolio!.allocation_by_subcategory.map((slice) => ({
          name: slice.label,
          value: slice.value,
          color_hex: slice.color_hex,
        })),
      }
    }
    return {
      heading: 'Allocation by asset class',
      data: (portfolio?.allocation_by_asset_class ?? []).map((slice) => ({
        name: slice.asset_class,
        value: slice.value,
      })),
    }
  }, [portfolio])
  const tradingCurrencyRows = useMemo(
    () => portfolio
      ? buildTradingCurrencyRows(positions)
      : data.risk.currency_proxy,
    [data.risk.currency_proxy, portfolio, positions],
  )
  const worstDay = dailyReturns.length
    ? dailyReturns.reduce((worst, row) => row.return < worst.return ? row : worst)
    : null
  const positiveDayRatio = dailyReturns.length
    ? dailyReturns.filter((row) => row.return > 0).length / dailyReturns.length
    : null
  const drawdownChart = useMemo(() => buildTimeSeriesLineOption({
    points: drawdowns.map((point) => ({ date: point.date, value: point.drawdown * 100 })),
    chartColors: colors,
    lineColor: colors.negative,
    seriesName: 'Drawdown',
    valueFormatter: (value) => `${value.toFixed(1)}%`,
    referenceLines: [{ value: 0, label: 'High-water mark' }],
    showArea: true,
  }), [colors, drawdowns])

  return (
    <div className="space-y-4">
      <Banner title="Observed account risk" status="info">
        {dailyReturns.length} flow-adjusted daily returns from {data.performance.from_date} to {data.performance.to_date}.
        Volatility is annualized using √252; drawdown is measured from the broker NAV high-water mark.
      </Banner>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
        <Metric label="Annualized volatility" value={pct(data.performance.annualized_volatility)} note="Standard deviation of daily account returns × √252" />
        <Metric label="Downside volatility" value={pct(data.performance.downside_volatility)} note="Annualized variation of negative daily returns" />
        <Metric label="Maximum drawdown" value={pct(data.performance.max_drawdown)} note="Largest peak-to-trough decline in broker NAV" />
        <Metric label="Worst observed day" value={pct(worstDay?.return)} note={worstDay?.date ?? 'No observation'} />
        <Metric label="Positive days" value={pct(positiveDayRatio)} note={`${dailyReturns.length} daily observations`} />
        <Metric label="Effective positions" value={effectivePositionCount.toFixed(1)} note={`HHI ${hhi.toFixed(3)} across ${positionCount} positions`} />
      </div>
      <Card padding={4}>
        <Heading level={4}>Drawdown from account high-water mark</Heading>
        <Text type="supporting" color="secondary" as="p">
          This uses the account-level IBKR NAV after removing external deposits and withdrawals from daily return calculations.
        </Text>
        <EChart option={drawdownChart} ariaLabel="Account drawdown history" testId="portfolio-drawdown-chart" />
      </Card>
      <Card padding={4} data-testid="risk-concentration-card">
        <Heading level={4}>Concentration</Heading>
        <Text type="supporting" color="secondary" as="p">
          Largest position {pct(largestPositionWeight)} · top five {pct(top5Weight)} · top ten {pct(top10Weight)}.
          HHI and every chart below use all current positions from the shared Portfolio snapshot.
        </Text>
        {portfolioLoading && !portfolio && (
          <p className="mt-4 flex items-center gap-2 text-sm text-muted" role="status">
            <Spinner /> Loading current holdings…
          </p>
        )}
        {portfolioError && !portfolio && (
          <Banner title="Current holdings could not be loaded" status="warning">
            {portfolioError}. Historical risk metrics remain available above.
          </Banner>
        )}
        {portfolio && positions.length === 0 && (
          <EmptyState title="No current positions are available for concentration analysis." />
        )}
        {positions.length > 0 && (
          <>
            <Grid columns={{ minWidth: 420, max: 2, repeat: 'fit' }} gap={6}>
              {allocation.data.length > 0 && (
                <PortfolioAllocation
                  data={allocation.data}
                  heading={allocation.heading}
                  description="Current invested positions"
                />
              )}
              <PortfolioConcentrationTreemap positions={positions} />
            </Grid>
            <section className="mt-5 border-t border-border pt-4">
              <Collapsible
                defaultIsOpen={false}
                data-testid="risk-position-detail"
                trigger={(
                  <span>
                    Exact position table
                    <Text type="supporting" color="secondary">
                      {' '}· {positions.length} current positions
                    </Text>
                  </span>
                )}
              >
                <PortfolioRiskPositionTable positions={positions} />
              </Collapsible>
            </section>
          </>
        )}
      </Card>
      <Card
        padding={4}
        className="relative pb-12"
        data-testid="trading-currency-card"
      >
        <Heading level={4}>Trading-currency proxy</Heading>
        <TradingCurrencyProxyChart rows={tradingCurrencyRows} />
        <Tooltip
          content="Listing currency is only a proxy; IBKR Flex cannot show underlying revenue, cost, asset or liability currency exposure."
          placement="above"
          alignment="end"
        >
          <IconButton
            label="About trading-currency exposure"
            icon={<Info size={15} />}
            variant="ghost"
            size="sm"
            className="absolute bottom-3 right-3"
          />
        </Tooltip>
      </Card>
    </div>
  )
}

function BackcastView({ data }: { data: PortfolioAnalytics }) {
  const colors = useChartColors()
  const [backcast, setBackcast] = useState<PortfolioBackcast | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [visibleBenchmarkKeys, setVisibleBenchmarkKeys] = useState<string[]>([
    'BENCH:MSCI_WORLD_NET_TR',
  ])

  useEffect(() => {
    const controller = new AbortController()
    requestJson<PortfolioBackcast>('/api/portfolio/analytics/backcast?years=3', {
      signal: controller.signal,
    }).then(setBackcast).catch((caught) => {
      if (caught instanceof Error && caught.name === 'AbortError') return
      setError(caught instanceof Error ? caught.message : 'Backcast could not be loaded')
    }).finally(() => setLoading(false))
    return () => controller.abort()
  }, [])

  const chart = useMemo(() => {
    const points = backcast?.series ?? []
    const benchmarkColors: Record<string, string> = {
      'BENCH:MSCI_WORLD_NET_TR': '#2563eb',
      'BENCH:STOXX_EUROPE_600_TR': '#16a34a',
      'BENCH:SP500_TR': '#dc2626',
      'BENCH:SP500_EQUAL_WEIGHT_TR': '#9333ea',
    }
    const visibleBenchmarks = (backcast?.benchmarks ?? []).filter((benchmark) =>
      visibleBenchmarkKeys.includes(benchmark.mapping_key))
    const option = buildTimeSeriesLineOption({
      points,
      chartColors: colors,
      lineColor: '#f97316',
      seriesName: 'Current holdings',
      valueFormatter: (value) => value.toFixed(0),
      referenceLines: [{ value: 100, label: 'Start' }],
    }) as Record<string, unknown>
    option.legend = { show: false }
    option.grid = { left: 8, right: 12, top: 12, bottom: 4, containLabel: true }
    option.series = [
      {
        id: 'portfolio', name: 'Current holdings', type: 'line',
        data: points.map((point) => point.value), showSymbol: false,
        lineStyle: { color: '#f97316', width: 3.5 },
        itemStyle: { color: '#f97316' },
        z: 10,
      },
      ...visibleBenchmarks.map((benchmark) => {
        const valuesByDate = new Map(
          benchmark.series.map((point) => [point.date, point.value]),
        )
        const color = benchmarkColors[benchmark.mapping_key] ?? colors.axisTick
        return {
          id: benchmark.mapping_key,
          name: `${benchmark.role === 'primary' ? 'Primary · ' : ''}${benchmark.name}`,
          type: 'line',
          data: points.map((point) => valuesByDate.get(point.date) ?? null),
          showSymbol: false,
          connectNulls: false,
          lineStyle: {
            color,
            width: benchmark.role === 'primary' ? 2.5 : 1.75,
            type: benchmark.role === 'primary' ? 'solid' : 'dashed',
            opacity: benchmark.role === 'primary' ? 1 : 0.9,
          },
          itemStyle: { color },
        }
      }),
    ]
    return option
  }, [backcast, colors, visibleBenchmarkKeys])

  const toggleBenchmark = (mappingKey: string) => {
    setVisibleBenchmarkKeys((current) => (
      current.includes(mappingKey)
        ? current.filter((key) => key !== mappingKey)
        : [...current, mappingKey]
    ))
  }

  return (
    <div className="space-y-4">
      {loading && <div className="flex min-h-48 items-center justify-center" role="status"><Spinner /></div>}
      {error && <Banner title="Backcast could not be loaded" status="error">{error}</Banner>}
      {backcast && backcast.coverage_grade !== 'target' && (
        <Banner title={`${backcast.coverage_grade === 'non-decision-grade' ? 'Non-decision-grade' : 'Partial'} backcast`} status="warning">
          The result remains visible. It covers {pct(backcast.coverage_weight)} of invested assets;
          excluded weight is not redistributed. {backcast.reason ?? ''}
        </Banner>
      )}
      {backcast && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <Metric label="Invested coverage" value={pct(backcast.coverage_weight)} note="Decision grade ≥90%; target ≥95%" />
          <Metric label="Covered portfolio weight" value={pct(backcast.covered_weight)} />
          <Metric label="Excluded portfolio weight" value={pct(backcast.excluded_weight)} />
          <Metric label="Cash modelled at 0%" value={pct(backcast.cash_weight)} />
        </div>
      )}
      {backcast?.available && (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-6">
            <Metric label="Total return" value={pct(backcast.total_return)} />
            <Metric label="Annualized return" value={pct(backcast.annualized_return)} />
            <Metric label="Annualized volatility" value={pct(backcast.annualized_volatility)} />
            <Metric label="Downside volatility" value={pct(backcast.downside_volatility)} />
            <Metric label="Maximum drawdown" value={pct(backcast.max_drawdown)} />
            <Metric label="Recovery" value={backcast.recovery_days == null ? 'Not recovered' : `${backcast.recovery_days} days`} note={`${backcast.peak_date ?? '—'} → ${backcast.trough_date ?? '—'}`} />
          </div>
          <Card padding={4}>
            <Heading level={4}>Growth of 100 · EUR</Heading>
            <Text type="supporting" color="secondary" as="p">
              Current holdings as of {backcast.holdings_as_of}; fixed initial weights, no rebalancing. This is not actual IBKR performance.
            </Text>
            <div className="mt-4 grid items-stretch gap-4 lg:grid-cols-[9rem_minmax(0,1fr)]">
              <div
                className="flex flex-col gap-2"
                role="group"
                aria-label="Visible backcast series"
              >
                <span
                  className="inline-flex min-h-10 items-center gap-2 rounded border border-border px-3 py-2 text-sm font-semibold"
                  title="Current holdings"
                >
                  <span className="h-0.5 w-5 shrink-0 bg-[#f97316]" aria-hidden="true" />
                  PORT
                </span>
                {backcast.benchmarks?.map((benchmark) => {
                  const checked = visibleBenchmarkKeys.includes(benchmark.mapping_key)
                  const swatch = {
                    'BENCH:MSCI_WORLD_NET_TR': '#2563eb',
                    'BENCH:STOXX_EUROPE_600_TR': '#16a34a',
                    'BENCH:SP500_TR': '#dc2626',
                    'BENCH:SP500_EQUAL_WEIGHT_TR': '#9333ea',
                  }[benchmark.mapping_key] ?? colors.axisTick
                  const acronym = {
                    'BENCH:MSCI_WORLD_NET_TR': 'MSCI W',
                    'BENCH:STOXX_EUROPE_600_TR': 'STOXX 600',
                    'BENCH:SP500_TR': 'S&P 500',
                    'BENCH:SP500_EQUAL_WEIGHT_TR': 'S&P 500 EW',
                  }[benchmark.mapping_key] ?? benchmark.ticker
                  const accessibleName = `${
                    benchmark.role === 'primary' ? 'Primary benchmark: ' : 'Diagnostic benchmark: '
                  }${benchmark.name}`
                  return (
                    <label
                      key={benchmark.mapping_key}
                      className="inline-flex min-h-10 cursor-pointer items-center gap-2 rounded border border-border px-3 py-2 text-sm font-semibold"
                      title={benchmark.name}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        aria-label={accessibleName}
                        onChange={() => toggleBenchmark(benchmark.mapping_key)}
                      />
                      <span className="h-0.5 w-5 shrink-0" style={{ backgroundColor: swatch }} aria-hidden="true" />
                      <span aria-hidden="true">{acronym}</span>
                    </label>
                  )
                })}
              </div>
              <EChart option={chart} ariaLabel="Hypothetical current-holdings and benchmark growth" testId="portfolio-backcast-chart" />
            </div>
          </Card>
          <Card padding={4}>
            <Heading level={4}>Benchmark diagnostics</Heading>
            <Text type="supporting" color="secondary" as="p">
              Return and volatility columns are directly comparable. Correlation, beta, excess return and tracking error compare the modelled portfolio with each benchmark.
            </Text>
            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead><tr><th>Series</th><th>Role</th><th>Total return</th><th>Ann. return</th><th>Ann. volatility</th><th>Correlation</th><th>Beta</th><th>Excess</th><th>Tracking error</th></tr></thead>
                <tbody>
                  <tr className="border-t border-border bg-surface-subtle">
                    <td className="py-2 font-medium">Current holdings</td><td>Modelled portfolio</td>
                    <td>{pct(backcast.total_return)}</td><td>{pct(backcast.annualized_return)}</td>
                    <td>{pct(backcast.annualized_volatility)}</td><td>—</td><td>—</td><td>—</td><td>—</td>
                  </tr>
                  {backcast.benchmarks?.map((row) => (
                    <tr key={row.mapping_key} className="border-t border-border">
                      <td className="py-2 font-medium">{row.name}</td><td className="capitalize">{row.role}</td>
                      <td>{pct(row.total_return)}</td><td>{pct(row.annualized_return)}</td>
                      <td>{pct(row.annualized_volatility)}</td><td>{row.correlation?.toFixed(2) ?? '—'}</td>
                      <td>{row.beta?.toFixed(2) ?? '—'}</td><td>{pct(row.excess_return)}</td><td>{pct(row.tracking_error)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </>
      )}
      {backcast && (backcast.excluded?.length ?? 0) > 0 && (
        <Card padding={4}>
          <Heading level={4}>Missing market-history coverage</Heading>
          <Text type="supporting" color="secondary" as="p">
            No new IBKR statement is required. These holdings need a verified market-data ticker or complete adjusted-price/FX history.
          </Text>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead><tr><th>Instrument</th><th>ISIN</th><th>Attempted ticker</th><th>Currency</th><th>Weight</th><th>Reason</th></tr></thead>
              <tbody>{backcast.excluded?.map((row) => (
                <tr key={row.symbol} className="border-t border-border">
                  <td className="py-2 font-medium">{row.symbol}</td>
                  <td>{row.isin ?? '—'}</td><td>{row.attempted_ticker ?? '—'}</td><td>{row.currency}</td>
                  <td>{pct(row.weight)}</td><td>{row.failure_reason}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        </Card>
      )}
      <Card padding={4}>
        <Heading level={4}>Methodology and limits</Heading>
        <Text as="p">{backcast?.methodology ?? data.backcast.methodology}</Text>
        <ul className="mt-3 list-disc space-y-1 pl-5">
          {(backcast?.limitations ?? []).map((limitation) => <li key={limitation}><Text>{limitation}</Text></li>)}
        </ul>
      </Card>
      {backcast?.data_sources && (
        <Card padding={4}>
          <Heading level={4}>Versioned market-data inputs</Heading>
          <Banner title="One provider, several series types" status="info">
            All downloaded security, index, proxy and FX observations currently come through Yahoo Finance.
            The labels below distinguish the type of series and how its identifier was resolved, not different data vendors.
            A single provider reduces cross-vendor joins, but ETF-proxy basis risk, calendar alignment and vendor adjustment methodology can still add noise.
          </Banner>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead><tr><th>Ticker</th><th>Provider</th><th>Series type</th><th>Identifier method</th><th>Window</th><th>Rows</th><th>Snapshot</th></tr></thead>
              <tbody>{backcast.data_sources.map((row) => (
                <tr key={`${row.mapping_key}-${row.snapshot_version}`} className="border-t border-border">
                  <td className="py-2">{row.ticker}</td><td>{row.provider ?? 'Yahoo Finance'}</td>
                  <td>{row.series_type ?? 'Adjusted market history'}</td>
                  <td>{row.identifier_method ?? row.source}</td>
                  <td>{row.from_date ?? '—'} – {row.to_date ?? '—'}</td><td>{row.row_count}</td>
                  <td className="max-w-48 truncate" title={row.snapshot_version ?? ''}>{row.snapshot_version ?? row.status}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  )
}

function QualityView({ data }: { data: PortfolioAnalytics }) {
  const latestPull = data.data_quality.recent_pulls[0]
  const formatPullTime = (value: string | number | null | undefined) => {
    if (typeof value !== 'number') return '—'
    return new Date(value * 1000).toLocaleString('en-GB', {
      dateStyle: 'medium',
      timeStyle: 'short',
    })
  }

  return (
    <div className="space-y-4">
      <Banner title="Broker-data lineage" status="success">
        Daily NAV, external cash flows and official IBKR performance periods are stored separately and reconciled deterministically.
      </Banner>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Metric label="Latest NAV" value={data.data_quality.latest_nav_date ?? '—'} />
        <Metric label="Daily NAV rows" value={String(data.data_quality.nav_observations)} />
        <Metric label="Cash-flow rows" value={String(data.data_quality.cash_flow_rows)} />
        <Metric label="Official periods" value={String(data.data_quality.official_period_rows)} />
      </div>
      {data.data_quality.issues.map((issue) => (
        <Banner key={issue.code} title={issue.code} status={issue.severity === 'error' ? 'error' : issue.severity === 'warning' ? 'warning' : 'info'}>
          {issue.message}
        </Banner>
      ))}
      <Card padding={4}>
        <Heading level={4}>Source coverage</Heading>
        <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Text as="p"><strong>Performance window:</strong> {data.performance.from_date} to {data.performance.to_date}</Text>
          <Text as="p"><strong>Latest successful pull:</strong> {formatPullTime(latestPull?.pulled_at)}</Text>
          <Text as="p"><strong>Headline return:</strong> official non-overlapping IBKR periods where complete</Text>
          <Text as="p"><strong>Independent check:</strong> daily NAV with start-of-day external-flow adjustment</Text>
        </div>
      </Card>
      <Card padding={4}>
        <Heading level={4}>Recent Flex pulls and imports</Heading>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead><tr><th>Query</th><th>Period</th><th>NAV periods</th><th>Status</th><th>Received</th></tr></thead>
            <tbody>{data.data_quality.recent_pulls.slice(0, 8).map((pull) => (
              <tr key={String(pull.run_id)} className="border-t border-border">
                <td className="py-2">{String(pull.query_id)}</td>
                <td>{String(pull.period_from ?? '—')} – {String(pull.period_to ?? '—')}</td>
                <td>{String(pull.nav_change_count ?? 0)}</td>
                <td>{String(pull.status ?? '—')}</td>
                <td>{formatPullTime(pull.pulled_at)}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      </Card>
    </div>
  )
}

export default function PortfolioAnalyticsPage() {
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const { data, loading, error, reload } = usePortfolioAnalytics()
  const section = pathname.split('/')[3]
  const active = TABS.some((tab) => tab.id === section) ? section as TabId : 'overview'

  return (
    <div className="flex min-h-full flex-col" data-testid="portfolio-analytics-page">
      <Section dividers={['bottom']} padding={4}>
        <Heading level={3}>Portfolio Analytics</Heading>
        <Text type="supporting" color="secondary" as="p">IBKR U12126276 · EUR base · broker facts and versioned policy kept separate</Text>
        <TabList value={active} onChange={(value) => navigate(`/portfolio/analytics/${value}`)} hasDivider={false}>
          {TABS.map((tab) => <Tab key={tab.id} value={tab.id} label={tab.label} />)}
        </TabList>
      </Section>
      <main className="w-full flex-1 overflow-auto px-4 py-4 sm:px-6">
        {loading && <div className="flex min-h-48 items-center justify-center" role="status"><Spinner /></div>}
        {error && <Banner title="Analytics could not be loaded" status="error">{error}</Banner>}
        {data && (
          <Routes>
            <Route index element={<Navigate to="/portfolio/analytics/overview" replace />} />
            <Route path="overview" element={<Overview data={data} />} />
            <Route path="mandate" element={<MandateView data={data} reload={() => reload()} />} />
            <Route path="risk" element={<RiskView data={data} />} />
            <Route path="backcast" element={<BackcastView data={data} />} />
            <Route path="data-quality" element={<QualityView data={data} />} />
            <Route path="*" element={<Navigate to="/portfolio/analytics/overview" replace />} />
          </Routes>
        )}
      </main>
    </div>
  )
}
