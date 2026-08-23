import { Banner } from '@astryxdesign/core/Banner'
import { Button } from '@astryxdesign/core/Button'
import { Card } from '@astryxdesign/core/Card'
import { Heading } from '@astryxdesign/core/Heading'
import { Spinner } from '@astryxdesign/core/Spinner'
import { Text } from '@astryxdesign/core/Text'
import MarkdownRenderer from '../common/MarkdownRenderer'
import type { CoverageRow, StockDetail } from './svenCarlinTypes'
import { useSvenResource } from './useSvenResource'

function fmt(value: number | null | undefined): string {
  if (value == null) return '—'
  return value.toLocaleString(undefined, { maximumFractionDigits: 2 })
}

export function SvenCarlinStockDetail({
  stockKey,
  coverage,
  onBack,
}: {
  stockKey: string
  coverage?: CoverageRow
  onBack: () => void
}) {
  const { data: detail, loading, error } = useSvenResource<StockDetail>(
    `/api/sven-carlin/stocks/${encodeURIComponent(stockKey)}`,
  )

  const currentView =
    coverage?.ratingAug ??
    coverage?.ratingJul ??
    detail?.ratingCurrent

  return (
    <div className="space-y-6" data-testid="stock-detail">
      <Button label="← Research index" variant="ghost" onClick={onBack} />

      {loading && (
        <div className="flex items-center gap-2 py-4">
          <Spinner />
        </div>
      )}
      {error && <Banner status="error" title={error} container="section" />}

      {detail && (
        <>
          <div className="space-y-2">
            <Text type="supporting" color="secondary" as="p">
              {detail.ticker}
            </Text>
            <Heading level={4}>{detail.name ?? detail.ticker}</Heading>
            <Text type="supporting" as="p" color="secondary">
              {[detail.exchange, detail.country, detail.sector].filter(Boolean).join(' · ')}
            </Text>
            {currentView && (
              <div className="border-l-2 border-primary pl-4">
                <Text type="label" weight="semibold" display="block">
                  Current research view
                </Text>
                <Text type="body" as="p">{currentView}</Text>
              </div>
            )}
          </div>

          {coverage && (
            <Card padding={4} variant="muted" data-testid="stock-valuation-snapshot">
              <div className="space-y-3">
                <div>
                  <Heading level={5}>Valuation snapshot</Heading>
                  <Text type="supporting" as="p" color="secondary">
                    A compact record of the source estimate; see the analysis below for its assumptions.
                  </Text>
                </div>
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                  <div>
                    <Text type="supporting" color="secondary" display="block">Price / MktCap</Text>
                    <Text type="large" weight="bold">{fmt(coverage.priceOrMktCap)}</Text>
                  </div>
                  <div>
                    <Text type="supporting" color="secondary" display="block">Intrinsic (10%)</Text>
                    <Text type="large" weight="bold">{fmt(coverage.intrinsic10pct)}</Text>
                  </div>
                  <div>
                    <Text type="supporting" color="secondary" display="block">Intrinsic / Price</Text>
                    <Text type="large" weight="bold">
                      {coverage.ratio == null ? '—' : `${coverage.ratio.toFixed(2)}×`}
                    </Text>
                  </div>
                </div>
              </div>
            </Card>
          )}

          {detail.story && (
            <div className="space-y-2">
              <Heading level={5}>The story</Heading>
              {detail.story.what && (
                <Text as="p" type="body">
                  <Text type="label" weight="semibold">What: </Text>
                  {detail.story.what}
                </Text>
              )}
              {detail.story.why && (
                <Text as="p" type="body">
                  <Text type="label" weight="semibold">Why it may work: </Text>
                  {detail.story.why}
                </Text>
              )}
              {detail.story.catch && (
                <Text as="p" type="body">
                  <Text type="label" weight="semibold">The catch: </Text>
                  {detail.story.catch}
                </Text>
              )}
            </div>
          )}

          {Array.isArray(detail.risks) && detail.risks.length > 0 && (
            <div className="space-y-2">
              <Heading level={5}>Risks</Heading>
              <ul className="list-disc list-inside space-y-1">
                {detail.risks.map((risk, i) => (
                  <li key={i}>
                    <Text type="label" weight="medium">{risk.title}</Text>
                    {risk.plain && (
                      <Text type="supporting" as="span"> — {risk.plain}</Text>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {detail.verdictQuote && (
            <blockquote className="border-l-2 border-primary pl-4">
              <Text type="body" color="secondary">“{detail.verdictQuote}”</Text>
            </blockquote>
          )}

          {Array.isArray(detail.ratingHistory) && detail.ratingHistory.length > 0 && (
            <div className="space-y-2">
              <Heading level={5}>How the view changed</Heading>
              <ul className="space-y-1">
                {detail.ratingHistory.map((entry, i) => (
                  <li key={i} className="flex flex-wrap gap-x-2">
                    <Text type="supporting" color="secondary">{entry.date}</Text>
                    <Text type="body">{entry.rating}</Text>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {detail.writeup?.body && (
            <div className="space-y-2">
              <Heading level={5}>Full analysis</Heading>
              <MarkdownRenderer content={detail.writeup.body} />
            </div>
          )}
        </>
      )}
    </div>
  )
}
