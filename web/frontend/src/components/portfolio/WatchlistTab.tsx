// WatchlistTab — portfolio watchlist grouped by subcategory (cockpit T29).
// Dense-row table, grouped by bucket, inline CRUD via WatchlistEntryModal.

import { useState, useMemo } from 'react'
import { Eye } from 'lucide-react'
import { useWatchlist } from '../../hooks/useWatchlist'
import { WatchlistRow } from './WatchlistRow'
import { WatchlistEntryModal } from './WatchlistEntryModal'
import type { WatchlistEntry, WatchlistCreateParams, WatchlistUpdateParams } from '../../hooks/useWatchlist'
import type { SubcatBucket, Position } from './portfolioTypes'
import { DenseTable } from '../common/DenseTable'
import type { ColSpec } from '../common/DenseTable'

const WATCHLIST_COLS: readonly ColSpec[] = [
  { width: '22%',  align: 'left' },
  { width: '11%',  align: 'right' },
  { width: '9%',   align: 'right' },
  { width: '9%',   align: 'right' },
  { width: '9%',   align: 'right' },
  { width: '25%',  align: 'left' },
  { width: '15%',  align: 'left' },
  { width: '11.5rem', align: 'right' },
]

interface Props {
  taxonomy: SubcatBucket[]
  positions: Position[]
}

export function WatchlistTab({ taxonomy, positions }: Props) {
  const { entries, loading, error, prices, createEntry, updateEntry, deleteEntry } = useWatchlist()
  const [modalOpen, setModalOpen] = useState(false)
  const [editEntry, setEditEntry] = useState<WatchlistEntry | null>(null)

  const heldSymbols = useMemo(
    () => new Set(positions.map((p) => p.symbol.toUpperCase())),
    [positions]
  )

  const bucketMap = useMemo(
    () => new Map(taxonomy.map((b) => [b.id, b])),
    [taxonomy]
  )

  const grouped = useMemo(() => {
    const map = new Map<number, WatchlistEntry[]>()
    for (const e of entries) {
      const arr = map.get(e.subcategory_id) ?? []
      arr.push(e)
      map.set(e.subcategory_id, arr)
    }
    return [...map.entries()].sort(([a], [b]) => {
      const ai = taxonomy.findIndex((t) => t.id === a)
      const bi = taxonomy.findIndex((t) => t.id === b)
      return (ai < 0 ? 999 : ai) - (bi < 0 ? 999 : bi)
    })
  }, [entries, taxonomy])

  function openEdit(entry: WatchlistEntry) { setEditEntry(entry); setModalOpen(true) }
  function openAdd() { setEditEntry(null); setModalOpen(true) }
  function closeModal() { setModalOpen(false); setEditEntry(null) }

  async function handleSave(p: WatchlistCreateParams | WatchlistUpdateParams) {
    if (editEntry) await updateEntry(editEntry.watchlist_id, p as WatchlistUpdateParams)
    else await createEntry(p as WatchlistCreateParams)
  }

  if (loading && entries.length === 0) {
    return <p role="status" className="text-muted text-sm px-6 py-8">Loading watchlist…</p>
  }
  if (error && entries.length === 0) {
    return <p role="alert" className="text-negative text-sm px-6 py-4">Failed to load watchlist: {error}</p>
  }

  return (
    <div className="px-6 pb-4 pt-3">
      <div className="flex items-center justify-between mb-3">
        <span className="text-xs text-muted">
          {entries.length} watched instrument{entries.length !== 1 ? 's' : ''}
        </span>
        <button
          onClick={openAdd}
          className="text-xs px-2.5 py-1 rounded bg-accent text-white"
          aria-label="Add to watchlist"
        >
          + Add
        </button>
      </div>

      {entries.length === 0 ? (
        <div className="flex flex-col items-center justify-center py-16 text-center">
          <Eye className="w-8 h-8 text-muted mb-4" />
          <p className="text-muted text-sm">Your watchlist is empty. Add instruments to track here.</p>
        </div>
      ) : (
        <DenseTable cols={WATCHLIST_COLS} aria-label="Watchlist">
            <thead>
              <tr className="text-left text-xs text-muted [&>th]:border-b [&>th]:border-border [&>th]:py-2">
                <th className="pr-3">Instrument</th>
                <th className="pr-3 text-right">Price</th>
                <th className="pr-3 text-right">1M</th>
                <th className="pr-3 text-right">3M</th>
                <th className="pr-3 text-right">1Y</th>
                <th className="pr-3">Thesis</th>
                <th className="pr-3">Trigger</th>
                <th aria-label="Actions" />
              </tr>
            </thead>
            <tbody>
              {grouped.flatMap(([subcatId, rows]) => {
                const b = bucketMap.get(subcatId)
                const label = b?.label ?? 'Unassigned'
                const colorHex = b?.color_hex ?? 'var(--color-text-secondary)'
                return [
                  <tr key={`hdr-${subcatId}`} className="select-none">
                    <td colSpan={8} className="py-0 bg-surface border-y border-border">
                      <div className="flex items-center gap-2 py-1.5 px-3 text-xs">
                        <span
                          aria-hidden="true"
                          className="inline-block w-2.5 h-2.5 rounded-full shrink-0"
                          style={{ backgroundColor: colorHex }}
                        />
                        <span className="font-medium text-fg">{label}</span>
                        <span className="text-muted">({rows.length})</span>
                      </div>
                    </td>
                  </tr>,
                  ...rows.map((entry) => (
                    <WatchlistRow
                      key={entry.watchlist_id}
                      entry={entry}
                      priceData={prices.get(entry.symbol)}
                      isHeld={heldSymbols.has(entry.symbol.toUpperCase())}
                      onEdit={() => openEdit(entry)}
                      onArchive={async () => { await updateEntry(entry.watchlist_id, { archived: true }) }}
                      onDelete={() => deleteEntry(entry.watchlist_id)}
                    />
                  )),
                ]
              })}
            </tbody>
          </DenseTable>
      )}

      {modalOpen && (
        <WatchlistEntryModal
          entry={editEntry}
          taxonomy={taxonomy}
          onSave={handleSave}
          onClose={closeModal}
        />
      )}
    </div>
  )
}
