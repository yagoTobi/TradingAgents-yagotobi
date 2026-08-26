import { useCallback, useMemo } from 'react'
import {
  useLocation,
  useNavigate,
  useParams,
  useSearchParams,
} from 'react-router-dom'
import { Banner } from '@astryxdesign/core/Banner'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Spinner } from '@astryxdesign/core/Spinner'
import { SvenCarlinResearchWorkspace } from './SvenCarlinResearchWorkspace'
import { SvenCarlinStockDetail } from './SvenCarlinStocks'
import {
  buildFilteredQuadrantPoints,
  buildResearchRows,
  buildTypeOptions,
  countSleeveSignals,
  filterResearchRows,
  parseSleeveFilter,
  parseValueFilter,
} from './svenCarlinResearchModel'
import type {
  CoverageRow,
  PhilosophyData,
  QuadrantPoint,
  StockSummary,
} from './svenCarlinTypes'
import { useSvenResource } from './useSvenResource'

export function SvenCarlinResearch() {
  const navigate = useNavigate()
  const location = useLocation()
  const { stockKey } = useParams<{ stockKey: string }>()
  const [searchParams, setSearchParams] = useSearchParams()
  const query = searchParams.get('q') ?? ''
  const typeFilter = searchParams.get('type') ?? 'all'
  const valueFilter = parseValueFilter(searchParams.get('valuation'))
  const sleeveFilter = parseSleeveFilter(searchParams.get('sleeve'))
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
  const resetFilters = useCallback(
    () => setSearchParams(new URLSearchParams(), { replace: true }),
    [setSearchParams],
  )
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
  const typeOptions = useMemo(() => buildTypeOptions(rows), [rows])
  const filteredRows = useMemo(
    () => filterResearchRows(
      rows,
      query,
      typeFilter,
      sleeveFilter,
      valueFilter,
    ),
    [query, rows, sleeveFilter, typeFilter, valueFilter],
  )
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
  const signalCounts = useMemo(() => countSleeveSignals(rows), [rows])
  const openQuadrantResearch = useCallback((point: QuadrantPoint) => {
    if (!point.stockKey) return
    navigate(
      `/sven-carlin/research/${encodeURIComponent(point.stockKey)}${location.search}`,
    )
  }, [location.search, navigate])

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
      <SvenCarlinResearchWorkspace
        rows={rows}
        filteredRows={filteredRows}
        query={query}
        typeFilter={typeFilter}
        valueFilter={valueFilter}
        sleeveFilter={sleeveFilter}
        typeOptions={typeOptions}
        quadrantPoints={quadrantPoints}
        quadrantAsOf={quadrantData?.asOf}
        search={location.search}
        hasActiveFilters={hasActiveFilters}
        signalCounts={signalCounts}
        onUpdateFilter={updateFilter}
        onResetFilters={resetFilters}
        onSelectQuadrant={openQuadrantResearch}
      />
    </div>
  )
}
