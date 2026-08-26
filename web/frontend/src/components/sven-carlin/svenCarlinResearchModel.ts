import { SLEEVE_META } from './svenCarlinMetadata'
import type {
  CoverageRow,
  QuadrantPoint,
  SleeveSignal,
  StockSummary,
} from './svenCarlinTypes'

export type ValueFilter = 'all' | 'above' | 'at-or-below' | 'missing'
export type SleeveFilter = 'all' | SleeveSignal

export interface ResearchRow extends Record<string, unknown> {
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

export function parseValueFilter(value: string | null): ValueFilter {
  if (
    value === 'above' ||
    value === 'at-or-below' ||
    value === 'missing'
  ) {
    return value
  }
  return 'all'
}

export function parseSleeveFilter(value: string | null): SleeveFilter {
  if (
    value === 'eligible' ||
    value === 'watch' ||
    value === 'outside' ||
    value === 'review'
  ) {
    return value
  }
  return 'all'
}

export function buildResearchRows(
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

export function filterResearchRows(
  rows: ResearchRow[],
  query: string,
  typeFilter: string,
  sleeveFilter: SleeveFilter,
  valueFilter: ValueFilter,
): ResearchRow[] {
  const normalizedQuery = query.trim().toLowerCase()
  return rows.filter((row) => {
    const matchesQuery =
      normalizedQuery.length === 0 ||
      [row.ticker, row.name, row.sector, row.currentView, row.note]
        .some((value) => value?.toLowerCase().includes(normalizedQuery))
    const ratio = row.coverage?.ratio
    const matchesValue =
      valueFilter === 'all' ||
      (valueFilter === 'above' && ratio != null && ratio > 1) ||
      (valueFilter === 'at-or-below' && ratio != null && ratio <= 1) ||
      (valueFilter === 'missing' && ratio == null)

    return (
      matchesQuery &&
      (typeFilter === 'all' || row.lynchType === typeFilter) &&
      (sleeveFilter === 'all' || row.sleeveSignal === sleeveFilter) &&
      matchesValue
    )
  })
}

export function buildTypeOptions(rows: ResearchRow[]) {
  return [
    { value: 'all', label: 'All types' },
    ...Array.from(
      new Set(
        rows
          .map((row) => row.lynchType)
          .filter((value): value is string => Boolean(value)),
      ),
    )
      .sort((a, b) => a.localeCompare(b))
      .map((value) => ({ value, label: value })),
  ]
}

export function buildFilteredQuadrantPoints(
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

export function countSleeveSignals(
  rows: ResearchRow[],
): Record<SleeveSignal, number> {
  return Object.fromEntries(
    (Object.keys(SLEEVE_META) as SleeveSignal[]).map((signal) => [
      signal,
      rows.filter((row) => row.sleeveSignal === signal).length,
    ]),
  ) as Record<SleeveSignal, number>
}
