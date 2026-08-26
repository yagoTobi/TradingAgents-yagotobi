import { useMemo } from 'react'
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Badge } from '@astryxdesign/core/Badge'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Table, proportional } from '@astryxdesign/core/Table'
import type { TableColumn, TablePlugin } from '@astryxdesign/core/Table'
import { Text } from '@astryxdesign/core/Text'
import { Tooltip } from '@astryxdesign/core/Tooltip'
import { SLEEVE_META } from './svenCarlinMetadata'
import type { ResearchRow } from './svenCarlinResearchModel'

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
                variant={coverage.ratio > 1 ? 'success' : 'orange'}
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

export function SvenCarlinResearchTable({
  rows,
  search,
}: {
  rows: ResearchRow[]
  search: string
}) {
  const columns = useMemo(() => makeColumns(search), [search])

  return (
    <div className="border-t border-border" data-testid="research-table-results">
      {rows.length === 0 ? (
        <div className="p-6">
          <EmptyState title="No companies match these filters." data-testid="research-filter-empty" />
        </div>
      ) : (
        <Table
          data={rows}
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
  )
}
