// WatchlistEntryModal — add / edit a watchlist entry (cockpit T29).
// Used for both create (no entry prop) and edit (entry prop provided).

import { useState, useEffect, type FormEvent } from 'react'
import type { WatchlistEntry, WatchlistCreateParams, WatchlistUpdateParams } from '../../hooks/useWatchlist'
import type { SubcatBucket } from './portfolioTypes'

interface Props {
  entry?: WatchlistEntry | null
  taxonomy: SubcatBucket[]
  onSave: (p: WatchlistCreateParams | WatchlistUpdateParams) => Promise<void>
  onClose: () => void
}

export function WatchlistEntryModal({ entry, taxonomy, onSave, onClose }: Props) {
  const isEdit = entry != null
  const [symbol, setSymbol] = useState(entry?.symbol ?? '')
  const [isin, setIsin] = useState(entry?.isin ?? '')
  const [note, setNote] = useState(entry?.thesis_note ?? '')
  const [tp, setTp] = useState(entry?.trigger_price != null ? String(entry.trigger_price) : '')
  const [tdir, setTdir] = useState(entry?.trigger_direction ?? '')
  const [subcatId, setSubcatId] = useState<number>(entry?.subcategory_id ?? (taxonomy[0]?.id ?? 0))
  const [saving, setSaving] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  useEffect(() => {
    if (!entry) return
    setSymbol(entry.symbol)
    setIsin(entry.isin ?? '')
    setNote(entry.thesis_note)
    setTp(entry.trigger_price != null ? String(entry.trigger_price) : '')
    setTdir(entry.trigger_direction ?? '')
    setSubcatId(entry.subcategory_id)
  }, [entry])

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    if (!note.trim()) { setErr('Thesis note is required'); return }
    if (!isEdit && !symbol.trim()) { setErr('Symbol is required'); return }
    const parsed = tp.trim() ? parseFloat(tp) : null
    if (tp.trim() && (isNaN(parsed!) || parsed! <= 0)) { setErr('Trigger price must be a positive number'); return }
    setSaving(true)
    setErr(null)
    try {
      if (isEdit) {
        await onSave({
          thesis_note: note.trim(), subcategory_id: subcatId,
          trigger_price: parsed, trigger_direction: tdir.trim() || null,
        } as WatchlistUpdateParams)
      } else {
        await onSave({
          symbol: symbol.trim().toUpperCase(), thesis_note: note.trim(),
          isin: isin.trim().toUpperCase() || null, subcategory_id: subcatId,
          trigger_price: parsed, trigger_direction: tdir.trim() || null,
        } as WatchlistCreateParams)
      }
      onClose()
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : 'Save failed')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={isEdit ? 'Edit watchlist entry' : 'Add to watchlist'}
      className="fixed inset-0 z-50 flex items-center justify-center bg-fg/20"
      onClick={(e) => { if (e.target === e.currentTarget) onClose() }}
    >
      <div className="bg-bg border border-border rounded-lg p-6 w-full max-w-md shadow-lg">
        <h2 className="text-sm font-semibold text-fg mb-4">
          {isEdit ? 'Edit watchlist entry' : 'Add to watchlist'}
        </h2>
        <form onSubmit={handleSubmit} className="flex flex-col gap-3 text-xs">
          {!isEdit && (
            <label className="flex flex-col gap-1">
              <span className="text-muted">Symbol *</span>
              <input
                className="bg-surface border border-border rounded px-2 py-1 text-fg uppercase"
                value={symbol} onChange={(e) => setSymbol(e.target.value)}
                placeholder="e.g. AAPL" required autoFocus
              />
            </label>
          )}
          {!isEdit && (
            <label className="flex flex-col gap-1">
              <span className="text-muted">ISIN (optional)</span>
              <input
                className="bg-surface border border-border rounded px-2 py-1 text-fg uppercase"
                value={isin} onChange={(e) => setIsin(e.target.value)}
                placeholder="e.g. US0378331005"
              />
            </label>
          )}
          <label className="flex flex-col gap-1">
            <span className="text-muted">Thesis note *</span>
            <textarea
              className="bg-surface border border-border rounded px-2 py-1 text-fg resize-none"
              rows={3} value={note} onChange={(e) => setNote(e.target.value)}
              placeholder="Your thesis…" required
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-muted">Bucket</span>
            <select
              className="bg-surface border border-border rounded px-2 py-1 text-fg"
              value={subcatId} onChange={(e) => setSubcatId(Number(e.target.value))}
            >
              {taxonomy.map((b) => <option key={b.id} value={b.id}>{b.label}</option>)}
            </select>
          </label>
          <div className="flex gap-3">
            <label className="flex flex-col gap-1 flex-1">
              <span className="text-muted">Trigger price</span>
              <input
                type="number" min="0" step="any"
                className="bg-surface border border-border rounded px-2 py-1 text-fg"
                value={tp} onChange={(e) => setTp(e.target.value)} placeholder="optional"
              />
            </label>
            <label className="flex flex-col gap-1 flex-1">
              <span className="text-muted">Direction</span>
              <select
                className="bg-surface border border-border rounded px-2 py-1 text-fg"
                value={tdir} onChange={(e) => setTdir(e.target.value)}
              >
                <option value="">— none —</option>
                <option value="above">Above ↑</option>
                <option value="below">Below ↓</option>
              </select>
            </label>
          </div>
          {err && <p className="text-negative text-xs">{err}</p>}
          <div className="flex gap-2 justify-end pt-2">
            <button
              type="button" onClick={onClose}
              className="px-3 py-1.5 text-xs rounded border border-border text-muted hover:text-fg"
            >
              Cancel
            </button>
            <button
              type="submit" disabled={saving}
              className="px-3 py-1.5 text-xs rounded bg-accent text-white disabled:opacity-40"
            >
              {saving ? 'Saving…' : 'Save'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
