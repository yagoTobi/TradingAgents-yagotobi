import { useState } from 'react'
import { Badge } from '@astryxdesign/core/Badge'
import { Heading } from '@astryxdesign/core/Heading'
import { Selector } from '@astryxdesign/core/Selector'
import { Text } from '@astryxdesign/core/Text'
import { TextInput } from '@astryxdesign/core/TextInput'
import { CoverageRatioChart } from './SvenCarlinCoverageChart'
import { QuadrantScatter } from './SvenCarlinQuadrant'
import { SvenCarlinResearchTable } from './SvenCarlinResearchTable'
import { SLEEVE_META } from './svenCarlinMetadata'
import type {
  ResearchRow,
  SleeveFilter,
  ValueFilter,
} from './svenCarlinResearchModel'
import type { QuadrantPoint, SleeveSignal } from './svenCarlinTypes'

interface ResearchWorkspaceProps {
  rows: ResearchRow[]
  filteredRows: ResearchRow[]
  query: string
  typeFilter: string
  valueFilter: ValueFilter
  sleeveFilter: SleeveFilter
  typeOptions: Array<{ value: string; label: string }>
  quadrantPoints: QuadrantPoint[]
  quadrantAsOf?: string | null
  search: string
  hasActiveFilters: boolean
  signalCounts: Record<SleeveSignal, number>
  onUpdateFilter: (
    key: 'q' | 'type' | 'valuation' | 'sleeve',
    value: string,
    defaultValue: string,
  ) => void
  onResetFilters: () => void
  onSelectQuadrant: (point: QuadrantPoint) => void
}

export function SvenCarlinResearchWorkspace({
  rows,
  filteredRows,
  query,
  typeFilter,
  valueFilter,
  sleeveFilter,
  typeOptions,
  quadrantPoints,
  quadrantAsOf,
  search,
  hasActiveFilters,
  signalCounts,
  onUpdateFilter,
  onResetFilters,
  onSelectQuadrant,
}: ResearchWorkspaceProps) {
  const [showCharts, setShowCharts] = useState(true)
  const chartRowCount = filteredRows.filter((row) => row.coverage?.ratio != null).length
  const quadrantPointCount = quadrantPoints.length
  const hasResearchCharts = chartRowCount > 0 || quadrantPointCount > 0

  return (
    <>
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
              onChange={(value) => onUpdateFilter('q', value, '')}
              placeholder="Ticker, company, sector, or view"
              width="100%"
              size="sm"
            />
            <Selector
              label="Sleeve state"
              value={sleeveFilter}
              onChange={(value) => onUpdateFilter('sleeve', value, 'all')}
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
              onChange={(value) => onUpdateFilter('valuation', value, 'all')}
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
              onChange={(value) => onUpdateFilter('type', value, 'all')}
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
                  onClick={onResetFilters}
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
                      {quadrantAsOf ? ` · ${quadrantAsOf}` : ''}
                    </Text>
                  </div>
                  <QuadrantScatter
                    points={quadrantPoints}
                    onSelectPoint={onSelectQuadrant}
                  />
                </div>
              )}
            </div>
          )}
        </div>

        <SvenCarlinResearchTable rows={filteredRows} search={search} />
      </section>
    </>
  )
}
