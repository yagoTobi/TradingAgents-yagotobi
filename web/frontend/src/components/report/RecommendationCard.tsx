// RecommendationCard — portfolio manager recommendation summary card.
// Same props/API contract preserved for ReportViewerPage compatibility.
// PriceLevelBar extracted to ./PriceLevelBar.tsx; PriceLevels re-exported here.

import { useMemo } from 'react'
import { Card } from '@astryxdesign/core/Card'
import { VStack } from '@astryxdesign/core/VStack'
import { PriceLevelBar } from './PriceLevelBar'
import RecommendationHeader from './RecommendationHeader'
import RecommendationMetrics from './RecommendationMetrics'
import RecommendationTranches from './RecommendationTranches'
import RecommendationRisks from './RecommendationRisks'
import type { RecommendationCardData } from './recommendationTypes'

export type { PriceLevels } from './recommendationTypes'
export type {
  Tranche,
  StopLoss,
  HedgeLeg,
  Catalyst,
  Risk,
  PortfolioWeight,
  RecommendationCardData,
} from './recommendationTypes'

interface Props {
  card: RecommendationCardData
}

export default function RecommendationCard({ card }: Props) {
  const hasLevels = useMemo(
    () => !!(card.price_levels && Object.values(card.price_levels).some((v) => v != null)) || card.price_target != null,
    [card.price_levels, card.price_target],
  )
  const hasTranches = card.tranches && card.tranches.length > 0

  return (
    <Card padding={5} className="mb-4">
      <VStack gap={4}>
        <RecommendationHeader
          ticker={card.ticker}
          rating={card.rating}
          position_action={card.position_action}
          time_horizon={card.time_horizon}
          price_target={card.price_target}
        />
        <RecommendationMetrics
          price_levels={card.price_levels}
          portfolio_weight={card.portfolio_weight}
        />
        <div className="p-3 bg-info/5 border-l-2 border-info rounded text-xs text-fg/90 leading-relaxed">
          <span className="text-info font-bold">TL;DR </span>
          {card.executive_summary}
        </div>
        {hasLevels && (
          <VStack gap={2}>
            <div className="text-xs uppercase tracking-widest text-muted">Price levels</div>
            <PriceLevelBar levels={card.price_levels} target={card.price_target} ticker={card.ticker} tradeDate={card.trade_date} />
          </VStack>
        )}
        {hasTranches && <RecommendationTranches tranches={card.tranches!} />}
        <RecommendationRisks
          catalysts={card.catalysts ?? null}
          risks={card.risks ?? null}
          stop_loss={card.stop_loss ?? null}
          hedging={card.hedging ?? null}
        />
      </VStack>
    </Card>
  )
}
