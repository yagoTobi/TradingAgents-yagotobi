import { useCallback, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import {
  Link,
  useLocation,
  useNavigate,
  useParams,
  useSearchParams,
} from 'react-router-dom'
import {
  Bar,
  BarChart,
  Cell,
  LabelList,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip as ChartTooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { Badge } from '@astryxdesign/core/Badge'
import { Banner } from '@astryxdesign/core/Banner'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Heading } from '@astryxdesign/core/Heading'
import { Selector } from '@astryxdesign/core/Selector'
import { Spinner } from '@astryxdesign/core/Spinner'
import { Table, proportional } from '@astryxdesign/core/Table'
import type { TableColumn, TablePlugin } from '@astryxdesign/core/Table'
import { Text } from '@astryxdesign/core/Text'
import { TextInput } from '@astryxdesign/core/TextInput'
import { Tooltip } from '@astryxdesign/core/Tooltip'
import { useChartColors } from '../../hooks/useChartColors'
import { QuadrantScatter } from './SvenCarlinQuadrant'
import { SvenCarlinStockDetail } from './SvenCarlinStocks'
import type {
  CoverageRow,
  PhilosophyData,
  QuadrantPoint,
  SleeveSignal,
  StockSummary,
} from './svenCarlinTypes'
import { useSvenResource } from './useSvenResource'

type ValueFilter = 'all' | 'above' | 'at-or-below' | 'missing'
type SleeveFilter = 'all' | SleeveSignal

interface ResearchRow extends Record<string, unknown> {
  rowKey: string
  researchKey: string
  ticker: string
  name?: string | null
  sector?: string | null
  lynchType?: string | null
  currentView?: string | null
  note?: string | null
  detailKey?: string
  coverage?: CoverageRow
  sleeveSignal: SleeveSignal
  sleeveReason: string
  rewardReason?: string | null
  riskReason?: string | null
}

interface ChartRow {
  ticker: string
  ratio: number
}

const SLEEVE_META: Record<
  SleeveSignal,
  {
    label: string
    reason: string
    variant: 'success' | 'warning' | 'orange' | 'neutral'
  }
> = {
  eligible: {
    label: 'Eligible now',
    reason: 'Positive documented source view; continue through valuation, thesis, and risk checks.',
    variant: 'success',
  },
  watch: {
    label: 'Watch / wait',
    reason: 'The documented source view says to wait, watch, or hold rather than add now.',
    variant: 'warning',
  },
  outside: {
    label: 'Outside core',
    reason: 'The documented source view excludes, sold, or treats this as speculative.',
    variant: 'orange',
  },
  review: {
    label: 'Needs review',
    reason: 'No sufficiently clear current sleeve instruction is captured.',
    variant: 'neutral',
  },
}

const STOCK_ONLY_SLEEVE_SIGNALS: Record<string, SleeveSignal> = {
  CALM: 'watch',
  KUAISHOU: 'outside',
  MAERSK: 'outside',
  MOS: 'watch',
  PDD: 'outside',
  PLUXEE: 'outside',
  RHIM: 'outside',
  VAR: 'review',
}

const STICKY_HEADER_PLUGIN: TablePlugin<ResearchRow> = {
  transformHeaderCell: (props) => ({
    ...props,
    htmlProps: {
      ...props.htmlProps,
      className: [
        props.htmlProps.className,
        'sticky top-0 z-30 bg-surface',
      ].filter(Boolean).join(' '),
      'data-sticky-header': 'true',
    },
  }),
}

const RESEARCH_TABLE_PLUGINS = {
  stickyHeader: STICKY_HEADER_PLUGIN,
}

function fmt(value: number | null | undefined): string {
  if (value == null) return '—'
  return value.toLocaleString(undefined, { maximumFractionDigits: 2 })
}

function buildFilteredQuadrantPoints(
  points: QuadrantPoint[],
  rows: ResearchRow[],
  includeUnmatched: boolean,
): QuadrantPoint[] {
  const rowsByKey = new Map(rows.map((row) => [row.researchKey, row]))

  return points.flatMap((point) => {
    const row = rowsByKey.get(point.stockKey ?? point.ticker)
    if (!row) {
      if (!includeUnmatched) return []
      if (point.ticker.startsWith('^')) {
        return [{
          ...point,
          rewardReason: 'Broad-market benchmark used to compare the opportunity set.',
          riskReason: 'Reference point only; it is not one of Sven’s covered companies.',
        }]
      }
      return [point]
    }
    return [{
      ...point,
      ticker: row.ticker,
      stockKey: row.detailKey,
      rewardReason: row.rewardReason,
      riskReason: row.riskReason,
      rating: row.currentView,
    }]
  })
}

function buildResearchRows(
  coverageItems: CoverageRow[],
  stockItems: StockSummary[],
): ResearchRow[] {
  const stocksByKey = new Map(
    stockItems.flatMap((stock) => (
      stock.detailKey ? [[stock.detailKey, stock] as const] : []
    )),
  )
  const matchedDetailKeys = new Set<string>()
  const coverageRows = coverageItems.map((coverage) => {
    const stock = coverage.stockKey
      ? stocksByKey.get(coverage.stockKey)
      : undefined
    if (stock?.detailKey) matchedDetailKeys.add(stock.detailKey)
    const currentView =
      coverage.ratingAug ??
      coverage.ratingJul ??
      stock?.ratingCurrent
    const lynchType = coverage.lynchType ?? stock?.lynchType
    const sleeveSignal = coverage.sleeveSignal ?? 'review'

    return {
      rowKey: `coverage-${coverage.ticker}`,
      researchKey: coverage.stockKey ?? coverage.ticker,
      ticker: stock?.ticker ?? coverage.ticker,
      name: stock?.name ?? coverage.stock,
      sector: stock?.sector,
      lynchType,
      currentView,
      note:
        coverage.comment ??
        coverage.mainRisk ??
        coverage.strategy,
      rewardReason:
        stock?.story?.why ??
        coverage.comment ??
        coverage.strategy ??
        currentView,
      riskReason:
        stock?.story?.catch ??
        stock?.risks?.[0]?.plain ??
        coverage.mainRisk ??
        coverage.comment,
      detailKey: stock?.detailKey,
      coverage,
      sleeveSignal,
      sleeveReason: SLEEVE_META[sleeveSignal].reason,
    }
  })

  const additionalStockRows = stockItems
    .filter((stock) => !stock.detailKey || !matchedDetailKeys.has(stock.detailKey))
    .map((stock) => {
      const researchKey = stock.detailKey ?? stock.ticker
      const sleeveSignal = STOCK_ONLY_SLEEVE_SIGNALS[researchKey] ?? 'review'
      return {
        rowKey: `stock-${researchKey}`,
        researchKey,
        ticker: stock.ticker,
        name: stock.name,
        sector: stock.sector,
        lynchType: stock.lynchType,
        currentView: stock.ratingCurrent,
        detailKey: stock.detailKey,
        rewardReason: stock.story?.why ?? stock.ratingCurrent,
        riskReason: stock.story?.catch ?? stock.risks?.[0]?.plain,
        sleeveSignal,
        sleeveReason: SLEEVE_META[sleeveSignal].reason,
      }
    })
    .sort((a, b) => a.ticker.localeCompare(b.ticker))

  return [...coverageRows, ...additionalStockRows]
}

function ratioBadgeVariant(ratio: number): 'success' | 'orange' {
  return ratio > 1 ? 'success' : 'orange'
}

function ResearchHeaderHelp({
  label,
  description,
  alignment = 'start',
}: {
  label: string
  description: string
  alignment?: 'start' | 'center' | 'end'
}) {
  return (
    <Tooltip
      content={(
        <span className="block w-64 max-w-[calc(100vw-2rem)] whitespace-normal break-words text-left leading-snug">
          {description}
        </span>
      )}
      placement="below"
      alignment={alignment}
      delay={100}
    >
      {label}
    </Tooltip>
  )
}

function CoverageRatioChart({ rows }: { rows: ResearchRow[] }) {
  const chartColors = useChartColors()
  const chartData: ChartRow[] = rows
    .filter(
      (row): row is ResearchRow & { coverage: CoverageRow & { ratio: number } } =>
        row.coverage?.ratio != null,
    )
    .map((row) => ({ ticker: row.ticker, ratio: row.coverage.ratio }))
    .sort((a, b) => a.ratio - b.ratio)

  if (chartData.length === 0) return null

  return (
    <div
      className="flex min-h-[22rem] flex-1 flex-col"
      data-testid="coverage-ratio-chart"
      data-chart-row-count={chartData.length}
      aria-labelledby="valuation-map-title"
    >
      <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
        <Heading level={5} id="valuation-map-title">Valuation map</Heading>
        <Text type="supporting" color="secondary">
          Intrinsic / source price · 1× reference
        </Text>
      </div>
      <div className="min-h-[18rem] flex-1" data-testid="coverage-ratio-plot">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            layout="vertical"
            data={chartData}
            barCategoryGap="18%"
            margin={{ top: 0, right: 68, bottom: 0, left: 0 }}
          >
            <XAxis
              type="number"
              tick={{ fill: chartColors.axisTick, fontSize: 9 }}
              tickLine={false}
              axisLine={false}
              domain={[0, 'auto']}
            />
            <YAxis
              type="category"
              dataKey="ticker"
              interval={0}
              minTickGap={0}
              tick={{ fill: chartColors.axisTick, fontSize: 10 }}
              tickLine={false}
              tickMargin={6}
              axisLine={false}
              width={72}
            />
            <ChartTooltip
              formatter={(value: number) => [`${value.toFixed(2)}×`, 'Intrinsic / price']}
              contentStyle={{
                backgroundColor: chartColors.tooltipBackground,
                border: `1px solid ${chartColors.tooltipBorder}`,
                borderRadius: '6px',
                color: chartColors.tooltipText,
                fontSize: '12px',
              }}
            />
            <ReferenceLine
              x={1}
              stroke={chartColors.referenceLine}
              strokeDasharray="4 2"
            />
            <Bar
              dataKey="ratio"
              radius={[0, 2, 2, 0]}
              maxBarSize={28}
              isAnimationActive={false}
            >
              <LabelList
                dataKey="ratio"
                position="right"
                formatter={(value: unknown) =>
                  typeof value === 'number' ? `${value.toFixed(2)}×` : ''
                }
                style={{ fill: chartColors.axisTick, fontSize: 10 }}
              />
              {chartData.map((entry) => (
                <Cell
                  key={entry.ticker}
                  fill={entry.ratio > 1 ? chartColors.positive : chartColors.warning}
                />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  )
}

function makeColumns(search: string): TableColumn<ResearchRow>[] {
  return [
    {
      key: 'ticker',
      header: 'Company',
      width: proportional(2, { minWidth: 150 }),
      renderCell: (row: ResearchRow): ReactNode => (
        <div className="min-w-0 space-y-0.5">
          {row.detailKey ? (
            <Link
              to={`/sven-carlin/research/${encodeURIComponent(row.detailKey)}${search}`}
              className="max-w-full whitespace-normal break-words text-left font-medium text-accent underline hover:opacity-75"
              data-testid="research-ticker-btn"
            >
              {row.ticker}
            </Link>
          ) : (
            <Text type="label" weight="semibold">{row.ticker}</Text>
          )}
          {row.name && row.name !== row.ticker && (
            <Text
              type="supporting"
              color="secondary"
              display="block"
              className="whitespace-normal break-words"
            >
              {row.name}
            </Text>
          )}
          {row.sector && (
            <Text
              type="supporting"
              color="secondary"
              display="block"
              className="whitespace-normal break-words"
            >
              {row.sector}
            </Text>
          )}
        </div>
      ),
    },
    {
      key: 'sleeveSignal',
      header: (
        <ResearchHeaderHelp
          label="Sleeve state"
          description="Working state derived from Sven’s latest documented view: eligible now, watch or wait, outside the core sleeve, or needs review."
        />
      ),
      width: proportional(2, { minWidth: 170 }),
      renderCell: (row: ResearchRow): ReactNode => {
        const meta = SLEEVE_META[row.sleeveSignal]
        return (
          <div className="space-y-1">
            <Badge variant={meta.variant} label={meta.label} />
            <Text type="supporting" color="secondary" display="block">
              {row.sleeveReason}
            </Text>
          </div>
        )
      },
    },
    {
      key: 'coverage',
      header: (
        <ResearchHeaderHelp
          label="Valuation"
          description="Source price, 10% return-hurdle estimate, and intrinsic value divided by price."
        />
      ),
      width: proportional(1.5, { minWidth: 140 }),
      renderCell: (row: ResearchRow): ReactNode => {
        const coverage = row.coverage
        if (!coverage) {
          return <Text type="supporting" color="secondary">No valuation snapshot</Text>
        }
        return (
          <div className="space-y-1">
            <Text type="supporting" display="block">
              Price {fmt(coverage.priceOrMktCap)} · Value {fmt(coverage.intrinsic10pct)}
            </Text>
            {coverage.ratio == null ? (
              <Text type="supporting" color="secondary">Ratio unavailable</Text>
            ) : (
              <Badge
                variant={ratioBadgeVariant(coverage.ratio)}
                label={`${coverage.ratio.toFixed(2)}×`}
              />
            )}
          </div>
        )
      },
    },
    {
      key: 'lynchType',
      header: (
        <ResearchHeaderHelp
          label="Type"
          description="Sven’s business and risk category. It controls how the sleeve treats the idea."
        />
      ),
      width: proportional(0.75, { minWidth: 70 }),
    },
    {
      key: 'currentView',
      header: (
        <ResearchHeaderHelp
          label="Research view"
          description="Latest documented source rating plus the coverage note. Open the ticker for the thesis and risks."
          alignment="end"
        />
      ),
      width: proportional(4.5, { minWidth: 280 }),
      renderCell: (row: ResearchRow): ReactNode => (
        <div
          className="min-w-0 max-w-[34rem] space-y-1 whitespace-normal break-words leading-snug"
          style={{ overflowWrap: 'anywhere' }}
          data-testid="research-view-cell"
        >
          <Text
            type="body"
            weight="medium"
            display="block"
            className="whitespace-normal break-words leading-snug"
            style={{ whiteSpace: 'normal', overflowWrap: 'anywhere' }}
          >
            {row.currentView ?? 'No current rating captured'}
          </Text>
          {row.note && (
            <Text
              type="supporting"
              color="secondary"
              display="block"
              className="whitespace-normal break-words leading-snug"
              style={{ whiteSpace: 'normal', overflowWrap: 'anywhere' }}
            >
              {row.note}
            </Text>
          )}
        </div>
      ),
    },
  ]
}

function valueFilterMatches(row: ResearchRow, filter: ValueFilter): boolean {
  const ratio = row.coverage?.ratio
  if (filter === 'above') return ratio != null && ratio > 1
  if (filter === 'at-or-below') return ratio != null && ratio <= 1
  if (filter === 'missing') return ratio == null
  return true
}

export function SvenCarlinResearch() {
  const navigate = useNavigate()
  const location = useLocation()
  const { stockKey } = useParams<{ stockKey: string }>()
  const [searchParams, setSearchParams] = useSearchParams()
  const [showCharts, setShowCharts] = useState(true)
  const query = searchParams.get('q') ?? ''
  const typeFilter = searchParams.get('type') ?? 'all'
  const valueParam = searchParams.get('valuation')
  const valueFilter: ValueFilter = (
    valueParam === 'above' ||
    valueParam === 'at-or-below' ||
    valueParam === 'missing'
  ) ? valueParam : 'all'
  const sleeveParam = searchParams.get('sleeve')
  const sleeveFilter: SleeveFilter = (
    sleeveParam === 'eligible' ||
    sleeveParam === 'watch' ||
    sleeveParam === 'outside' ||
    sleeveParam === 'review'
  ) ? sleeveParam : 'all'
  const updateFilter = useCallback((
    key: 'q' | 'type' | 'valuation' | 'sleeve',
    value: string,
    defaultValue: string,
  ) => {
    const next = new URLSearchParams(searchParams)
    if (!value || value === defaultValue) next.delete(key)
    else next.set(key, value)
    setSearchParams(next, { replace: true })
  }, [searchParams, setSearchParams])
  const coverageResource = useSvenResource<{ items: CoverageRow[] }>(
    '/api/sven-carlin/coverage',
  )
  const stockResource = useSvenResource<{ items: StockSummary[]; total: number }>(
    '/api/sven-carlin/stocks',
  )
  const philosophyResource = useSvenResource<PhilosophyData>(
    '/api/sven-carlin/philosophy',
  )
  const coverageItems = useMemo(
    () => Array.isArray(coverageResource.data?.items)
      ? coverageResource.data.items
      : [],
    [coverageResource.data],
  )
  const stockItems = useMemo(
    () => Array.isArray(stockResource.data?.items)
      ? stockResource.data.items
      : [],
    [stockResource.data],
  )
  const quadrantData = philosophyResource.data?.quadrant ?? null
  const loading =
    coverageResource.loading ||
    stockResource.loading ||
    philosophyResource.loading
  const error = coverageResource.error ?? stockResource.error

  const rows = useMemo(
    () => buildResearchRows(coverageItems, stockItems),
    [coverageItems, stockItems],
  )
  const typeOptions = useMemo(
    () => [
      { value: 'all', label: 'All types' },
      ...Array.from(
        new Set(rows.map((row) => row.lynchType).filter((value): value is string => Boolean(value))),
      )
        .sort((a, b) => a.localeCompare(b))
        .map((value) => ({ value, label: value })),
    ],
    [rows],
  )
  const filteredRows = useMemo(() => {
    const normalizedQuery = query.trim().toLowerCase()
    return rows.filter((row) => {
      const matchesQuery =
        normalizedQuery.length === 0 ||
        [row.ticker, row.name, row.sector, row.currentView, row.note]
          .some((value) => value?.toLowerCase().includes(normalizedQuery))
      return (
        matchesQuery &&
        (typeFilter === 'all' || row.lynchType === typeFilter) &&
        (sleeveFilter === 'all' || row.sleeveSignal === sleeveFilter) &&
        valueFilterMatches(row, valueFilter)
      )
    })
  }, [query, rows, sleeveFilter, typeFilter, valueFilter])

  const hasActiveFilters =
    query.length > 0 ||
    typeFilter !== 'all' ||
    valueFilter !== 'all' ||
    sleeveFilter !== 'all'
  const quadrantPoints = useMemo(
    () => buildFilteredQuadrantPoints(
      Array.isArray(quadrantData?.points) ? quadrantData.points : [],
      filteredRows,
      !hasActiveFilters,
    ),
    [filteredRows, hasActiveFilters, quadrantData?.points],
  )
  const openQuadrantResearch = useCallback((point: QuadrantPoint) => {
    if (!point.stockKey) return
    navigate(
      `/sven-carlin/research/${encodeURIComponent(point.stockKey)}${location.search}`,
    )
  }, [location.search, navigate])
  const columns = useMemo(() => makeColumns(location.search), [location.search])
  const chartRowCount = filteredRows.filter((row) => row.coverage?.ratio != null).length
  const quadrantPointCount = quadrantPoints.length
  const hasResearchCharts = chartRowCount > 0 || quadrantPointCount > 0
  const signalCounts = Object.fromEntries(
    (Object.keys(SLEEVE_META) as SleeveSignal[]).map((signal) => [
      signal,
      rows.filter((row) => row.sleeveSignal === signal).length,
    ]),
  ) as Record<SleeveSignal, number>
  if (stockKey) {
    const routedRow = rows.find((row) => row.detailKey === stockKey)
    return (
      <SvenCarlinStockDetail
        stockKey={stockKey}
        coverage={routedRow?.coverage}
        onBack={() => navigate(`/sven-carlin/research${location.search}`)}
      />
    )
  }
  if (loading) {
    return <div className="flex items-center gap-2 py-4" data-testid="research-loading"><Spinner /></div>
  }
  if (error) {
    return <Banner status="error" title={error} container="section" data-testid="research-error" />
  }
  if (rows.length === 0) {
    return <EmptyState title="No research data yet." data-testid="research-empty" />
  }

  return (
    <div className="space-y-6" data-testid="research-index">
      <section
        className="grid grid-cols-2 gap-3 xl:grid-cols-4"
        aria-label="Value sleeve queue"
        data-testid="sleeve-queue-summary"
      >
        {(Object.keys(SLEEVE_META) as SleeveSignal[]).map((signal) => (
          <div className="rounded-lg border border-border p-3" key={signal}>
            <Badge variant={SLEEVE_META[signal].variant} label={SLEEVE_META[signal].label} />
            <Text type="large" weight="bold" display="block">{signalCounts[signal]}</Text>
            <Text type="supporting" color="secondary">research names</Text>
          </div>
        ))}
      </section>

      <section
        className="rounded-lg border border-border"
        aria-label="Filtered research workspace"
        data-testid="research-workspace"
      >
        <div className="space-y-3 p-4">
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-4">
            <TextInput
              label="Search research"
              value={query}
              onChange={(value) => updateFilter('q', value, '')}
              placeholder="Ticker, company, sector, or view"
              width="100%"
              size="sm"
            />
            <Selector
              label="Sleeve state"
              value={sleeveFilter}
              onChange={(value) => updateFilter('sleeve', value, 'all')}
              options={[
                { value: 'all', label: 'All sleeve states' },
                ...Object.entries(SLEEVE_META).map(([value, meta]) => ({
                  value,
                  label: meta.label,
                })),
              ]}
              width="100%"
              size="sm"
            />
            <Selector
              label="Valuation slice"
              value={valueFilter}
              onChange={(value) => updateFilter('valuation', value, 'all')}
              options={[
                { value: 'all', label: 'All valuation states' },
                { value: 'above', label: 'Estimate above price' },
                { value: 'at-or-below', label: 'Estimate at or below price' },
                { value: 'missing', label: 'No estimate' },
              ]}
              width="100%"
              size="sm"
            />
            <Selector
              label="Business type"
              value={typeFilter}
              onChange={(value) => updateFilter('type', value, 'all')}
              options={typeOptions}
              width="100%"
              size="sm"
            />
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <Text type="supporting" color="secondary">
              Showing {filteredRows.length} of {rows.length} companies
              {chartRowCount > 0 ? ` · ${chartRowCount} with valuation` : ''}
              {quadrantPointCount > 0 ? ` · ${quadrantPointCount} in quadrant` : ''}
            </Text>
            <div className="flex items-center gap-4">
              {hasResearchCharts && (
                <button
                  type="button"
                  className="text-sm text-accent underline hover:opacity-75"
                  onClick={() => setShowCharts((current) => !current)}
                >
                  {showCharts ? 'Hide charts' : 'Show charts'}
                </button>
              )}
              {hasActiveFilters && (
                <button
                  type="button"
                  className="text-sm text-accent underline hover:opacity-75"
                  onClick={() => setSearchParams(new URLSearchParams(), { replace: true })}
                >
                  Reset filters
                </button>
              )}
            </div>
          </div>

          {showCharts && hasResearchCharts && (
            <div
              className="grid grid-cols-1 gap-4 border-t border-border pt-3 xl:grid-cols-2"
              data-testid="research-chart-grid"
            >
              {chartRowCount > 0 && (
                <div className="flex min-w-0 flex-col rounded-lg border border-border p-3">
                  <CoverageRatioChart rows={filteredRows} />
                </div>
              )}
              {quadrantPointCount > 0 && (
                <div
                  className="min-w-0 rounded-lg border border-border p-3"
                  data-testid="quadrant-chart-panel"
                >
                  <div className="mb-1 flex flex-wrap items-baseline justify-between gap-2">
                    <Heading level={5}>Risk / reward map</Heading>
                    <Text type="supporting" color="secondary">
                      {quadrantPointCount} mapped
                      {quadrantData?.asOf ? ` · ${quadrantData.asOf}` : ''}
                    </Text>
                  </div>
                  <QuadrantScatter
                    points={quadrantPoints}
                    onSelectPoint={openQuadrantResearch}
                  />
                </div>
              )}
            </div>
          )}
        </div>

        <div className="border-t border-border" data-testid="research-table-results">
          {filteredRows.length === 0 ? (
            <div className="p-6">
              <EmptyState title="No companies match these filters." data-testid="research-filter-empty" />
            </div>
          ) : (
            <Table
              data={filteredRows}
              columns={columns}
              idKey="rowKey"
              plugins={RESEARCH_TABLE_PLUGINS}
              density="compact"
              hasHover
              textOverflow="wrap"
              verticalAlign="top"
              className="w-full"
              style={{ tableLayout: 'fixed', width: '100%' }}
            />
          )}
        </div>
      </section>
    </div>
  )
}
