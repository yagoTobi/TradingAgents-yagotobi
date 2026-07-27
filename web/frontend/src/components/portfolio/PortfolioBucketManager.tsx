// PortfolioBucketManager — create/edit/delete subcategory buckets.
// Manages its own editing state; calls onRefresh() after successful mutations.

import { useState } from 'react'
import { useChartColors } from '../../hooks/useChartColors'
import type { SubcatBucket } from './portfolioTypes'

const API_BASE = import.meta.env.VITE_API_BASE ?? ''

interface Props {
  taxonomy: SubcatBucket[]
  onRefresh: () => Promise<void>
}

export function PortfolioBucketManager({ taxonomy, onRefresh }: Props) {
  const chartColors = useChartColors()
  const defaultBucketColor = chartColors.categoricalPalette[0] ?? ''
  const [editingBucket, setEditingBucket] = useState<{ id: number; label: string; color_hex: string } | null>(null)
  const [newBucketLabel, setNewBucketLabel] = useState('')
  const [newBucketColor, setNewBucketColor] = useState(defaultBucketColor)
  const [manageError, setManageError] = useState<string | null>(null)

  async function handleCreate() {
    if (!newBucketLabel.trim()) return
    setManageError(null)
    try {
      const r = await fetch(`${API_BASE}/api/portfolio/subcategories`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ label: newBucketLabel.trim(), color_hex: newBucketColor }),
      })
      if (r.status === 409) { setManageError('A bucket with that name already exists'); return }
      if (!r.ok) throw new Error(`${r.status}`)
      setNewBucketLabel('')
      setNewBucketColor(defaultBucketColor)
      await onRefresh()
    } catch (e) {
      if (!(e instanceof Error && e.message === '409')) setManageError('Could not create bucket')
    }
  }

  async function handleUpdate(id: number) {
    if (!editingBucket) return
    setManageError(null)
    try {
      const r = await fetch(`${API_BASE}/api/portfolio/subcategories/${id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ label: editingBucket.label, color_hex: editingBucket.color_hex }),
      })
      if (r.status === 409) { setManageError('A bucket with that name already exists'); return }
      if (!r.ok) throw new Error(`${r.status}`)
      setEditingBucket(null)
      await onRefresh()
    } catch (e) {
      if (!(e instanceof Error && e.message === '409')) setManageError('Could not update bucket')
    }
  }

  async function handleDelete(id: number, label: string) {
    if (!confirm(`Delete "${label}"? Holdings will be moved to Unassigned.`)) return
    setManageError(null)
    try {
      const r = await fetch(`${API_BASE}/api/portfolio/subcategories/${id}`, { method: 'DELETE' })
      if (!r.ok) {
        const errData = await r.json().catch(() => ({ detail: 'unknown' }))
        setManageError(`Could not delete: ${errData.detail}`)
        return
      }
      await onRefresh()
    } catch {
      setManageError('Could not delete bucket')
    }
  }

  return (
    <div className="mx-6 mt-2 mb-3 p-4 rounded-lg border border-border-neutral bg-surface text-sm">
      <div className="font-medium text-fg mb-3">Subcategory buckets</div>
      <div className="space-y-2 mb-4">
        {taxonomy.map((b) => (
          <div key={b.id} className="flex items-center gap-2">
            <span className="w-3 h-3 rounded-full shrink-0" style={{ backgroundColor: b.color_hex }} />
            {editingBucket?.id === b.id ? (
              <>
                <input
                  className="flex-1 text-xs bg-bg border border-border-neutral rounded px-2 py-0.5 text-fg"
                  value={editingBucket.label}
                  onChange={(e) => setEditingBucket((prev) => prev ? { ...prev, label: e.target.value } : prev)}
                />
                <input
                  type="color"
                  className="w-6 h-6 rounded cursor-pointer border-0"
                  value={editingBucket.color_hex}
                  onChange={(e) => setEditingBucket((prev) => prev ? { ...prev, color_hex: e.target.value } : prev)}
                />
                <button
                  onClick={() => handleUpdate(b.id)}
                  className="text-xs text-accent hover:underline"
                >
                  Save
                </button>
                <button onClick={() => setEditingBucket(null)} className="text-xs text-muted hover:underline">
                  Cancel
                </button>
              </>
            ) : (
              <>
                <span className="flex-1 text-fg">{b.label}</span>
                <button
                  onClick={() => setEditingBucket({ id: b.id, label: b.label, color_hex: b.color_hex })}
                  className="text-xs text-muted hover:text-accent"
                >
                  Edit
                </button>
                {b.deletable ? (
                  <button
                    onClick={() => handleDelete(b.id, b.label)}
                    className="text-xs text-negative hover:underline"
                  >
                    Delete
                  </button>
                ) : (
                  <span className="text-xs text-muted">protected</span>
                )}
              </>
            )}
          </div>
        ))}
      </div>

      {/* Add new bucket */}
      <div className="flex items-center gap-2 pt-3 border-t border-border-neutral">
        <input
          placeholder="New bucket name"
          className="flex-1 text-xs bg-bg border border-border-neutral rounded px-2 py-1 text-fg"
          value={newBucketLabel}
          onChange={(e) => setNewBucketLabel(e.target.value)}
        />
        <input
          type="color"
          value={newBucketColor}
          onChange={(e) => setNewBucketColor(e.target.value)}
          className="w-6 h-6 rounded cursor-pointer border-0"
        />
        <button
          onClick={handleCreate}
          disabled={!newBucketLabel.trim()}
          aria-label="Add"
          className="text-xs px-2 py-1 rounded bg-accent text-white disabled:opacity-40"
        >
          Add
        </button>
      </div>
      {manageError && <p className="mt-2 text-xs text-negative">{manageError}</p>}
    </div>
  )
}
