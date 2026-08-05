// WatchlistRow — dense table row for one watchlist entry (cockpit T29).
// Columns: instrument + held badge | price | 1M/3M/1Y returns | thesis | trigger | actions.

import { useNavigate } from 'react-router-dom'
import { ArrowRight, ArrowUp, ArrowDown, Pencil, Archive, Trash2, ExternalLink } from 'lucide-react'
import { SEMANTIC_COLOR_CSS_VARIABLES } from '../../theme/semanticColors'
import type { WatchlistEntry, WatchlistPriceData } from '../../hooks/useWatchlist'

function ReturnPct({ val }: { val: { pct: number } | null | undefined }) {
  if (!val) return <td className="py-2 pr-3 text-right text-xs text-muted whitespace-nowrap">—</td>
  const pos = val.pct >= 0
  return (
    <td className={`py-2 pr-3 text-right text-xs whitespace-nowrap ${pos ? 'text-positive' : 'text-negative'}`}>
      {pos ? '+' : ''}{val.pct.toFixed(1)}%
    </td>
  )
}

function isCrossed(price: number, dir: string, close: number | null): boolean {
  if (close == null) return false
  return dir === 'above' ? close >= price : close <= price
}

interface Props {
  entry: WatchlistEntry
  priceData: WatchlistPriceData | null | undefined
  isHeld: boolean
  onEdit: () => void
  onArchive: () => Promise<void>
  onDelete: () => Promise<void>
}

export function WatchlistRow({ entry, priceData, isHeld, onEdit, onArchive, onDelete }: Props) {
  const navigate = useNavigate()
  const close = priceData?.latest_close ?? null
  const priceDisplay = close != null
    ? close.toLocaleString(undefined, { maximumFractionDigits: 2 })
    : '—'
  const hasTrigger = entry.trigger_price != null && entry.trigger_direction != null
  const crossed = hasTrigger
    ? isCrossed(entry.trigger_price!, entry.trigger_direction!, close)
    : false

  async function handleDelete() {
    if (!confirm(`Remove ${entry.symbol} from watchlist?`)) return
    await onDelete()
  }

  return (
    <tr
      data-testid={`watchlist-row-${entry.watchlist_id}`}
      className="[&>td]:border-b [&>td]:border-border/60 hover:bg-fg/5"
    >
      <td className="py-2 pr-3">
        <div className="flex items-center gap-1.5">
          <span className="text-sm font-medium text-fg">{entry.symbol}</span>
          {isHeld && (
            <span
              data-testid={`held-badge-${entry.watchlist_id}`}
              className="text-xs px-1 rounded bg-accent/15 text-accent"
            >
              held
            </span>
          )}
        </div>
      </td>
      <td className="py-2 pr-3 text-right text-xs text-fg whitespace-nowrap">{priceDisplay}</td>
      <ReturnPct val={priceData?.windows?.['1m']} />
      <ReturnPct val={priceData?.windows?.['3m']} />
      <ReturnPct val={priceData?.windows?.['1y']} />
      <td className="py-2 pr-3 max-w-xs">
        <span className="text-xs text-muted truncate block" title={entry.thesis_note}>
          {entry.thesis_note}
        </span>
      </td>
      <td className="py-2 pr-3 text-xs whitespace-nowrap">
        {!hasTrigger ? (
          <span className="text-muted">—</span>
        ) : (
          <span
            data-testid={`trigger-${entry.watchlist_id}`}
            style={crossed ? { color: SEMANTIC_COLOR_CSS_VARIABLES.warning } : undefined}
          >
            {entry.trigger_direction === 'above'
              ? <ArrowUp size={10} className="inline" />
              : <ArrowDown size={10} className="inline" />
            }
            {' '}{entry.trigger_price!.toLocaleString(undefined, { maximumFractionDigits: 2 })}
            {crossed && (
              <span data-testid={`trigger-crossed-${entry.watchlist_id}`} className="ml-1 font-semibold">✕</span>
            )}
          </span>
        )}
      </td>
      <td className="py-2 pl-2">
        <div className="flex items-center gap-1">
          <button
            onClick={() => navigate(`/tradingagents?ticker=${encodeURIComponent(entry.symbol)}`)}
            aria-label={`Analyse ${entry.symbol}`}
            className="inline-flex items-center gap-1 px-2 py-1 text-xs rounded border border-border text-muted hover:border-accent hover:text-accent transition-colors"
          >
            Analyse <ArrowRight size={12} />
          </button>
          <button
            onClick={() => navigate(`/portfolio/instrument/${encodeURIComponent(entry.instrument_key)}`)}
            aria-label={`View ${entry.symbol} details`}
            className="p-1 text-muted hover:text-fg transition-colors"
          >
            <ExternalLink size={13} />
          </button>
          <button
            onClick={onEdit}
            aria-label={`Edit ${entry.symbol}`}
            className="p-1 text-muted hover:text-fg transition-colors"
          >
            <Pencil size={13} />
          </button>
          <button
            onClick={onArchive}
            aria-label={`Archive ${entry.symbol}`}
            className="p-1 text-muted hover:text-fg transition-colors"
          >
            <Archive size={13} />
          </button>
          <button
            onClick={handleDelete}
            aria-label={`Delete ${entry.symbol}`}
            className="p-1 text-muted hover:text-negative transition-colors"
          >
            <Trash2 size={13} />
          </button>
        </div>
      </td>
    </tr>
  )
}
