import { Badge } from '@astryxdesign/core/Badge'
import { Heading } from '@astryxdesign/core/Heading'
import { Text } from '@astryxdesign/core/Text'
import type {
  CoverageRow,
  SleeveSignal,
  StockDetail,
} from './svenCarlinTypes'

interface Metric {
  label: string
  value: string
}

const SLEEVE_META: Record<
  SleeveSignal,
  {
    label: string
    variant: 'success' | 'warning' | 'orange' | 'neutral'
  }
> = {
  eligible: { label: 'Eligible now', variant: 'success' },
  watch: { label: 'Watch / wait', variant: 'warning' },
  outside: { label: 'Outside core', variant: 'orange' },
  review: { label: 'Needs review', variant: 'neutral' },
}

function fmt(value: number | null | undefined): string {
  if (value == null) return '—'
  return value.toLocaleString(undefined, { maximumFractionDigits: 2 })
}

function buildMetrics(detail: StockDetail, coverage?: CoverageRow): Metric[] {
  const metrics: Metric[] = []
  if (coverage?.priceOrMktCap != null) {
    metrics.push({ label: 'Source price / MktCap', value: fmt(coverage.priceOrMktCap) })
  }
  if (coverage?.intrinsic10pct != null) {
    metrics.push({ label: 'Intrinsic value (10%)', value: fmt(coverage.intrinsic10pct) })
  }
  if (coverage?.ratio != null) {
    metrics.push({ label: 'Intrinsic / price', value: `${coverage.ratio.toFixed(2)}×` })
  }
  if (detail.keyStats?.marketCap) {
    metrics.push({ label: 'Market cap', value: detail.keyStats.marketCap })
  }
  if (detail.keyStats?.pe != null) {
    metrics.push({ label: 'P/E', value: detail.keyStats.pe.toFixed(2) })
  }
  if (detail.keyStats?.divYieldPct != null) {
    metrics.push({ label: 'Dividend yield', value: `${detail.keyStats.divYieldPct.toFixed(2)}%` })
  }
  if (detail.keyStats?.fcfYieldPct != null) {
    metrics.push({ label: 'FCF yield', value: `${detail.keyStats.fcfYieldPct.toFixed(2)}%` })
  }
  return metrics.slice(0, 6)
}

function metricGridColumns(count: number): string {
  if (count >= 6) return 'xl:grid-cols-6'
  if (count === 5) return 'xl:grid-cols-5'
  if (count === 4) return 'lg:grid-cols-4'
  if (count === 3) return 'lg:grid-cols-3'
  return 'sm:grid-cols-2'
}

export function SvenCarlinStockHero({
  detail,
  coverage,
}: {
  detail: StockDetail
  coverage?: CoverageRow
}) {
  const currentView =
    coverage?.ratingAug ??
    coverage?.ratingJul ??
    detail.ratingCurrent
  const metrics = buildMetrics(detail, coverage)
  const sleeve = coverage?.sleeveSignal

  return (
    <header
      className="overflow-hidden rounded-xl border border-border bg-surface"
      data-testid="stock-hero"
    >
      <div className="grid gap-6 p-6 lg:grid-cols-[minmax(0,1fr)_minmax(20rem,0.7fr)] lg:p-8">
        <section className="min-w-0">
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <Text type="supporting" color="secondary">{detail.ticker}</Text>
            {sleeve && (
              <Badge
                variant={SLEEVE_META[sleeve].variant}
                label={SLEEVE_META[sleeve].label}
              />
            )}
            {detail.lynchType && <Badge variant="neutral" label={detail.lynchType} />}
          </div>
          <Heading level={3}>{detail.name ?? detail.ticker}</Heading>
          <Text type="supporting" as="p" color="secondary">
            {[detail.exchange, detail.country, detail.sector].filter(Boolean).join(' · ')}
          </Text>
        </section>

        {currentView && (
          <section className="border-l-2 border-primary pl-5">
            <Text type="supporting" color="secondary" display="block">
              Current research view
            </Text>
            <Text type="large" weight="semibold" as="p">{currentView}</Text>
          </section>
        )}
      </div>

      {metrics.length > 0 && (
        <section
          aria-label="Research metrics"
          className="border-t border-border"
          data-testid="stock-valuation-snapshot"
        >
          <dl
            className={`grid grid-cols-2 ${metricGridColumns(metrics.length)}`}
            data-testid="stock-metric-strip"
          >
            {metrics.map((metric) => (
              <div
                className="border-b border-r border-border p-4 last:border-r-0"
                key={metric.label}
              >
                <dt>
                  <Text type="supporting" color="secondary">{metric.label}</Text>
                </dt>
                <dd>
                  <Text type="large" weight="bold" display="block">{metric.value}</Text>
                </dd>
              </div>
            ))}
          </dl>
        </section>
      )}
    </header>
  )
}
