import { Banner } from '@astryxdesign/core/Banner'
import { Button } from '@astryxdesign/core/Button'
import { Spinner } from '@astryxdesign/core/Spinner'
import { SvenCarlinStockArticle } from './SvenCarlinStockArticle'
import { SvenCarlinStockDecision } from './SvenCarlinStockDecision'
import { SvenCarlinStockHero } from './SvenCarlinStockHero'
import type { CoverageRow, StockDetail } from './svenCarlinTypes'
import { useSvenResource } from './useSvenResource'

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

  return (
    <div className="mx-auto w-full max-w-[90rem] space-y-8" data-testid="stock-detail">
      <Button label="← Research index" variant="ghost" onClick={onBack} />

      {loading && (
        <div className="flex items-center gap-2 py-4">
          <Spinner />
        </div>
      )}
      {error && <Banner status="error" title={error} container="section" />}

      {detail && (
        <>
          <SvenCarlinStockHero detail={detail} coverage={coverage} />
          <SvenCarlinStockDecision detail={detail} />
          {detail.writeup?.body && (
            <SvenCarlinStockArticle content={detail.writeup.body} />
          )}
        </>
      )}
    </div>
  )
}
