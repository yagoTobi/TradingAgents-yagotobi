// InstrumentReturnWindows — 9 price-return windows (5D, 2W, 1M, 3M, 6M, YTD, 1Y, 3Y, 5Y).
// Fetches from GET /api/portfolio/returns (T21 endpoint).
// These are INSTRUMENT PRICE returns — NOT the user's lot-adjusted P&L.
// null windows (insufficient history) render as "—", never as "0".

import { useState, useEffect } from 'react'
import { useChartColors } from '../../hooks/useChartColors'
import { requestJson } from '../../api/client'
import type { PriceReturns, PriceReturnWindowKey } from '../portfolio/portfolioTypes'

const WINDOW_LABELS: Record<PriceReturnWindowKey, string> = {
  '5d': '5D', '2w': '2W', '1m': '1M', '3m': '3M',
  '6m': '6M', ytd: 'YTD', '1y': '1Y', '3y': '3Y', '5y': '5Y',
}
const WINDOW_ORDER: PriceReturnWindowKey[] = [
  '5d', '2w', '1m', '3m', '6m', 'ytd', '1y', '3y', '5y',
]

interface Props {
  readonly instrumentKey: string
  readonly ticker: string
  readonly isin?: string | null
}

function fmtPct(pct: number): string {
  return `${pct >= 0 ? '+' : ''}${pct.toFixed(2)}%`
}

export function InstrumentReturnWindows({ ticker, isin }: Props) {
  const chartColors = useChartColors()
  const [data, setData] = useState<PriceReturns | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    setData(null)
    setFailed(false)
    const qs = new URLSearchParams({ ticker })
    if (isin) qs.set('isin', isin)
    requestJson<PriceReturns>(`/api/portfolio/returns?${qs}`, {
      signal: controller.signal,
    })
      .then(setData)
      .catch((error: unknown) => {
        if (error instanceof Error && error.name === 'AbortError') return
        setFailed(true)
      })
    return () => controller.abort()
  }, [ticker, isin])

  return (
    <section
      data-testid="instrument-return-windows"
      aria-label="Return windows"
      className="flex flex-col gap-2"
    >
      <div className="flex items-center justify-between flex-wrap gap-1">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-muted">
          Returns
        </h2>
        <span className="text-xs text-muted italic">Instrument price return — not personal P&amp;L</span>
      </div>

      {failed ? (
        <p className="text-xs text-muted" data-testid="return-windows-failed">Return data unavailable.</p>
      ) : (
        <div className="grid grid-cols-3 sm:grid-cols-9 gap-1">
          {WINDOW_ORDER.map((key) => {
            const win = data?.windows[key] ?? null
            const loading = data === null
            const pct = win?.pct ?? null
            const color = pct == null ? undefined : pct >= 0 ? chartColors.positive : chartColors.negative

            return (
              <div
                key={key}
                className="flex flex-col items-center gap-0.5 rounded-md border border-border bg-surface px-2 py-1.5 min-w-0"
                data-testid={`return-window-${key}`}
              >
                <span className="text-xs text-muted uppercase tracking-wide">
                  {WINDOW_LABELS[key]}
                </span>
                {loading ? (
                  <span className="text-xs text-muted">…</span>
                ) : (
                  <span className="text-sm font-semibold tabular-nums" style={{ color }}>
                    {pct == null ? '—' : fmtPct(pct)}
                  </span>
                )}
                {win?.start_date && (
                  <span className="text-xs text-muted leading-none">
                    {win.start_date.slice(2, 7)}
                  </span>
                )}
              </div>
            )
          })}
        </div>
      )}

      {data?.as_of && (
        <p className="text-[11px] text-muted">
          As of {data.as_of}
          {data.latest_close != null && ` · close ${data.latest_close.toLocaleString(undefined, { maximumFractionDigits: 2 })}`}
        </p>
      )}
    </section>
  )
}
