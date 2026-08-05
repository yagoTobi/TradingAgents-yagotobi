// RecommendationHeader — ticker, rating badge, position action, horizon, and price target row.

import { HStack, StackItem } from '@astryxdesign/core/Stack'
import { ratingStyle } from '../../lib/ratings'
import { fmtPrice } from './recommendationTypes'
import type { RecommendationCardData } from './recommendationTypes'

type Props = Pick<RecommendationCardData, 'ticker' | 'rating' | 'position_action' | 'time_horizon' | 'price_target'>

export default function RecommendationHeader({ ticker, rating, position_action, time_horizon, price_target }: Props) {
  return (
    <HStack gap={3} vAlign="center">
      <span className="text-xl font-bold text-fg">{ticker}</span>
      <span className={`text-xs font-bold px-3 py-1 rounded ${ratingStyle(rating)}`}>
        {rating.toUpperCase()}
      </span>
      {position_action && (
        <span className="text-xs uppercase tracking-wider text-muted border border-border px-2 py-0.5 rounded">
          {position_action}
        </span>
      )}
      <StackItem size="fill" />
      <span className="text-xs text-muted">
        {time_horizon && <span>Horizon: <span className="text-info">{time_horizon}</span></span>}
        {time_horizon && price_target != null && <span className="text-muted/60 mx-2">·</span>}
        {price_target != null && <span>PT: <span className="text-positive">{fmtPrice(price_target)}</span></span>}
      </span>
    </HStack>
  )
}
