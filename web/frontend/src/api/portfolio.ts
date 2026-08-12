import { requestJson } from './client'
import type {
  PortfolioReturnInstrumentRequest,
  PortfolioReturnsBatchResponse,
} from '../generated/portfolio'

export type {
  PortfolioReturnInstrumentRequest,
  PortfolioReturnItem,
  PortfolioReturnsBatchRequest,
  PortfolioReturnsBatchResponse,
} from '../generated/portfolio'

export function getPortfolioReturnsBatch(
  instruments: PortfolioReturnInstrumentRequest[],
  signal?: AbortSignal,
): Promise<PortfolioReturnsBatchResponse> {
  return requestJson('/api/portfolio/returns/batch', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ instruments }),
    signal,
  })
}
