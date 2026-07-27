import { useState, useEffect, useLayoutEffect, useCallback, useMemo, useRef, Fragment } from 'react'
import { useNavigate } from 'react-router-dom'
import { useThemePreference } from '../context/ThemeContext'
import {
  BarChart2, RefreshCw, AlertTriangle, ArrowRight, ArrowUp, ArrowDown, LoaderCircle,
  ChevronRight, ChevronDown, ArrowUpRight, Settings,
} from 'lucide-react'
import {
  PieChart, Pie, Cell, Tooltip, ResponsiveContainer,
  LineChart, Line, XAxis, YAxis, ReferenceLine,
} from 'recharts'

const API_BASE = import.meta.env.VITE_API_BASE ?? ''

interface Lot {
  trade_dt: string
  quantity: number
  price_native: number
  currency: string
}

interface Position {
  symbol: string
  asset_class: string
  quantity: number
  avg_cost_base: number
  value: number
  value_basis: string
  weight_pct: number
  realized_pnl_ytd_base: number
  analyst_ticker: string
  ticker_unverified: boolean
  name?: string
  sector?: string
  listing_exchange?: string | null
  unrealized_pnl_base?: number | null
  first_bought?: string | null
  lots?: Lot[]
  isin?: string | null
  instrument_key?: string
  subcategory?: { id: number; label: string; color_hex: string }
}

interface AllocSlice {
  asset_class: string
  value: number
  weight_pct: number
}

interface SectorSlice {
  sector: string
  value: number
  weight_pct: number
}

interface PieSlice {
  name: string
  value: number
  color_hex?: string
}

interface SubcatSlice {
  id: number
  label: string
  color_hex: string
  value: number
  weight_pct: number
}

interface SubcatBucket {
  id: number
  label: string
  color_hex: string
  sort_order: number
  is_seed: number
  deletable: number
}

interface PortfolioData {
  reconciled?: boolean
  account_id?: string | null
  as_of_date?: string
  nav_eur?: number
  nav_basis?: string
  positions?: Position[]
  allocation_by_asset_class?: AllocSlice[]
  allocation_by_sector?: SectorSlice[]
  allocation_by_subcategory?: SubcatSlice[]
}

interface RefreshStatus {
  status: 'queued' | 'running' | 'done' | 'error'
  error?: string | null
}

// Explicit hex colours for SVG fills — CSS variables do not work inside SVG paint.
const PIE_COLORS = [
  '#3b82f6', '#10b981', '#f59e0b', '#8b5cf6', '#ef4444', '#06b6d4',
  '#ec4899', '#84cc16', '#f97316', '#14b8a6', '#a855f7', '#eab308',
  '#64748b', '#0ea5e9',
]

const PIE_STROKE_COLORS = { light: '#ffffff', dark: '#030712' } as const

// T5: AllocationPie now reads color_hex from each slice; falls back to PIE_COLORS cycle
function AllocationPie({ data, heading }: { data: PieSlice[]; heading: string }) {
  const { effectiveTheme } = useThemePreference()
  if (!data || data.length === 0) return null
  const total = data.reduce((sum, d) => sum + d.value, 0)
  const pct = (v: number) => (total > 0 ? (v / total) * 100 : 0)
  const sorted = [...data].sort((a, b) => b.value - a.value)
  const pieStrokeColor = PIE_STROKE_COLORS[effectiveTheme]
  const totalLabel =
    total >= 1e6 ? `€${(total / 1e6).toFixed(1)}M`
    : total >= 1e3 ? `€${(total / 1e3).toFixed(0)}k`
    : `€${total.toFixed(0)}`

  return (
    <div className="mb-6">
      <h2 className="text-xs text-muted uppercase tracking-wider mb-3">{heading}</h2>
      <div className="flex flex-col md:flex-row md:items-center gap-4">
        {/* Category breakdown (left) */}
        <div className="md:w-2/5 min-w-0">
          <table className="w-full text-xs border-collapse">
            <tbody>
              {sorted.map((d, i) => (
                <tr key={d.name} className="border-b border-border-neutral/40">
                  <td className="py-1 pr-2">
                    <span className="inline-flex items-center gap-2 min-w-0">
                      <span
                        className="w-2.5 h-2.5 rounded-full shrink-0"
                        style={{ background: d.color_hex ?? PIE_COLORS[i % PIE_COLORS.length] }}
                      />
                      <span className="text-fg truncate">{d.name}</span>
                    </span>
                  </td>
                  <td className="py-1 text-right font-mono text-muted tabular-nums">{pct(d.value).toFixed(1)}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {/* Smooth donut with centered total (center) */}
        <div className="md:w-3/5 min-w-0 relative">
          <ResponsiveContainer width="100%" height={240}>
            <PieChart>
              <Pie
                data={sorted}
                cx="50%"
                cy="50%"
                innerRadius={70}
                outerRadius={100}
                dataKey="value"
                paddingAngle={0}
                stroke={pieStrokeColor}
                strokeWidth={1.5}
                isAnimationActive={false}
              >
                {sorted.map((d, i) => (
                  <Cell key={d.name} fill={d.color_hex ?? PIE_COLORS[i % PIE_COLORS.length]} />
                ))}
              </Pie>
              <Tooltip
                formatter={(value: number) =>
                  `€${value.toLocaleString(undefined, { maximumFractionDigits: 0 })} · ${pct(value).toFixed(1)}%`
                }
                contentStyle={{
                  backgroundColor: 'var(--legacy-color-surface)',
                  border: '1px solid var(--legacy-color-border)',
                  borderRadius: '6px',
                  color: 'var(--legacy-color-fg)',
                  fontSize: '12px',
                }}
              />
            </PieChart>
          </ResponsiveContainer>
          <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
            <span className="text-base font-semibold text-fg font-mono">{totalLabel}</span>
            <span className="text-[10px] uppercase tracking-wider text-muted">Total</span>
          </div>
        </div>
      </div>
    </div>
  )
}

function relativeTime(isoDate: string): string {
  const ms = Date.now() - new Date(isoDate).getTime()
  const mins = Math.floor(ms / 60_000)
  if (mins < 1)  return 'just now'
  if (mins < 60) return `${mins} min ago`
  const hrs = Math.floor(mins / 60)
  if (hrs < 24)  return `${hrs} hr ago`
  return `${Math.floor(hrs / 24)} d ago`
}

const POLL_INTERVAL_MS = 2000

function sixMonthsAgoIso(): string {
  const d = new Date()
  d.setMonth(d.getMonth() - 6)
  return d.toISOString().slice(0, 10)
}

// ── Column sorting ────────────────────────────────────────────────────────────

type SortKey = 'instrument' | 'asset_class' | 'quantity' | 'avg_cost_base' | 'value' | 'weight_pct' | 'realized_pnl_ytd_base'
type SortDir = 'asc' | 'desc'
interface SortState { key: SortKey; dir: SortDir }

function compareBy(a: Position, b: Position, { key, dir }: SortState): number {
  const mul = dir === 'asc' ? 1 : -1
  if (key === 'instrument') {
    return mul * (a.name ?? a.symbol).localeCompare(b.name ?? b.symbol, undefined, { sensitivity: 'base' })
  }
  if (key === 'asset_class') {
    return mul * a.asset_class.localeCompare(b.asset_class, undefined, { sensitivity: 'base' })
  }
  const av = a[key]
  const bv = b[key]
  if (av == null && bv == null) return 0
  if (av == null) return 1
  if (bv == null) return -1
  return mul * (av - bv)
}

function SortableTh({ label, sortKey, sort, onSort, align = 'left', extraCls = '' }: {
  label: string
  sortKey: SortKey
  sort: SortState | null
  onSort: (key: SortKey) => void
  align?: 'left' | 'right' | 'center'
  extraCls?: string
}) {
  const active = sort?.key === sortKey
  const alignCls = align === 'right' ? 'text-right' : align === 'center' ? 'text-center' : 'text-left'
  const justifyCls = align === 'right' ? 'justify-end' : align === 'center' ? 'justify-center' : 'justify-start'
  return (
    <th className={`sticky top-0 z-30 py-2 bg-bg ${alignCls} ${extraCls}`}>
      <button
        onClick={() => onSort(sortKey)}
        aria-label={`Sort by ${label}`}
        className={`inline-flex items-center gap-1 uppercase tracking-wider w-full ${justifyCls} transition-colors ${
          active ? 'text-accent' : 'text-muted hover:text-fg'
        }`}
      >
        {label}
        {active && (sort!.dir === 'desc' ? <ArrowDown size={11} className="shrink-0" /> : <ArrowUp size={11} className="shrink-0" />)}
      </button>
    </th>
  )
}

// ── Lot grouping ──────────────────────────────────────────────────────────────

interface LotGroup {
  date: string
  quantity: number
  avgPrice: number
  currency: string
}

// Collapse same-day fills into one row (weighted-average price) so the buy
// history reads as "what did I accumulate, and when" rather than raw executions.
function groupLotsByDate(lots: Lot[]): LotGroup[] {
  const byDate = new Map<string, { qty: number; cost: number; currency: string }>()
  for (const lot of lots) {
    const key = lot.trade_dt || '—'
    const acc = byDate.get(key) ?? { qty: 0, cost: 0, currency: lot.currency }
    acc.qty += lot.quantity
    acc.cost += lot.quantity * lot.price_native
    acc.currency = lot.currency
    byDate.set(key, acc)
  }
  return [...byDate.entries()]
    .map(([date, a]) => ({ date, quantity: a.qty, avgPrice: a.qty ? a.cost / a.qty : 0, currency: a.currency }))
    .sort((a, b) => a.date.localeCompare(b.date))
}

// ── Sparkline component ───────────────────────────────────────────────────────

interface HistPoint { date: string; close: number }

const SNAPSHOT_COLORS = {
  light: { up: '#059669', down: '#dc2626' },
  dark:  { up: '#34d399', down: '#f87171' },
}

const HISTORY_CACHE = new Map<string, HistPoint[]>()

function Sparkline({ analystTicker, from, isin, buyPrices }: {
  analystTicker: string
  from: string | null
  isin?: string | null
  buyPrices: number[]
}) {
  const { effectiveTheme } = useThemePreference()
  const [points, setPoints] = useState<HistPoint[] | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    const cacheKey = `${analystTicker}:${from ?? ''}`
    if (HISTORY_CACHE.has(cacheKey)) {
      setPoints(HISTORY_CACHE.get(cacheKey)!)
      return
    }
    let alive = true
    const qs = new URLSearchParams({ ticker: analystTicker })
    if (from) qs.set('from', from)
    if (isin) qs.set('isin', isin)
    fetch(`${API_BASE}/api/portfolio/history?${qs.toString()}`)
      .then((r) => r.json())
      .then((d) => {
        if (!alive) return
        const pts = Array.isArray(d.points) ? (d.points as HistPoint[]) : []
        if (pts.length > 0) HISTORY_CACHE.set(cacheKey, pts)
        setPoints(pts)
      })
      .catch(() => { if (alive) { setFailed(true); setPoints([]) } })
    return () => { alive = false }
  }, [analystTicker, from, isin])

  const fullChartLink = (
    <a
      href={`https://finance.yahoo.com/quote/${encodeURIComponent(analystTicker)}/chart`}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex items-center gap-0.5 text-muted hover:text-accent transition-colors"
      title={`Open full ${analystTicker} chart on Yahoo Finance`}
    >
      Full chart
      <ArrowUpRight size={12} className="shrink-0" />
    </a>
  )

  if (points === null) return (
    <div className="flex h-[150px] items-center justify-center gap-2 rounded-md border border-border-neutral bg-surface text-xs text-muted" data-testid="sparkline-loading">
      <LoaderCircle size={13} className="animate-spin motion-reduce:animate-none" />
      Loading chart…
    </div>
  )
  if (failed || points.length === 0) return (
    <div className="flex items-center justify-between rounded-md border border-border-neutral bg-surface px-3 py-2 text-xs text-muted" data-testid="sparkline-empty">
      <span>No chart data available.</span>
      {fullChartLink}
    </div>
  )

  const first = points[0].close
  const last = points[points.length - 1].close
  const changePct = first > 0 ? ((last - first) / first) * 100 : 0
  const up = last >= first
  const lineColor = SNAPSHOT_COLORS[effectiveTheme][up ? 'up' : 'down']
  const axisTick = { fill: '#9ca3af', fontSize: 10 }
  const levels = Array.from(new Set(buyPrices.filter((n) => Number.isFinite(n) && n > 0))).slice(0, 4)
  const fmtDate = (d: string) => d?.slice(2, 7)

  return (
    <div data-testid="sparkline" className="rounded-md border border-border-neutral bg-surface px-3 pt-2 pb-1 animate-fade-in motion-reduce:animate-none">
      <div className="flex items-center justify-between text-xs mb-1">
        <div className="flex items-center gap-2">
          <span className="text-muted uppercase tracking-wider text-[10px]">6M snapshot</span>
          <span className={`font-mono font-medium ${up ? 'text-positive' : 'text-negative'}`}>
            {up ? '+' : ''}{changePct.toFixed(1)}%
          </span>
          <span className="font-mono text-fg">{last.toLocaleString(undefined, { maximumFractionDigits: 2 })}</span>
        </div>
        {fullChartLink}
      </div>
      <ResponsiveContainer width="100%" height={170}>
        <LineChart data={points} margin={{ top: 6, right: 10, bottom: 0, left: 0 }}>
          <XAxis dataKey="date" tick={axisTick} tickFormatter={fmtDate} minTickGap={40} axisLine={false} tickLine={false} />
          <YAxis tick={axisTick} domain={['auto', 'auto']} width={44} axisLine={false} tickLine={false}
                 tickFormatter={(v: number) => v.toLocaleString(undefined, { maximumFractionDigits: 0 })} />
          <Tooltip
            formatter={(v: number) => v.toLocaleString(undefined, { maximumFractionDigits: 2 })}
            labelFormatter={(l) => String(l)}
            contentStyle={{ backgroundColor: 'var(--legacy-color-surface)', border: '1px solid var(--legacy-color-border)', borderRadius: 6, color: 'var(--legacy-color-fg)', fontSize: 12 }}
          />
          {levels.map((lvl, i) => (
            <ReferenceLine key={i} y={lvl} stroke="#d97706" strokeDasharray="4 3" strokeWidth={1}
              label={{ value: `buy ${lvl.toLocaleString(undefined, { maximumFractionDigits: 2 })}`, position: 'insideTopRight', fill: '#d97706', fontSize: 9 }} />
          ))}
          <Line type="monotone" dataKey="close" stroke={lineColor} strokeWidth={1.5} dot={false} isAnimationActive={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

// ── Page-level cache ──────────────────────────────────────────────────────────
// The route unmounts on every tab switch; module scope keeps the last payload
// and view state alive so returning to Portfolio paints instantly from cache
// (stale-while-revalidate: a silent background fetch then updates in place).

let portfolioCache: PortfolioData | null = null
let sortCache: SortState | null = null
let expandedCache: ReadonlySet<string> = new Set()

export function __resetPortfolioPageCache() {
  portfolioCache = null
  sortCache = null
  expandedCache = new Set()
  HISTORY_CACHE.clear()
}

// ─────────────────────────────────────────────────────────────────────────────

export default function PortfolioPage() {
  const navigate = useNavigate()
  const [portfolio, setPortfolio] = useState<PortfolioData | null>(portfolioCache)
  const [portfolioLoading, setPortfolioLoading] = useState(portfolioCache === null)
  const [portfolioError, setPortfolioError] = useState<string | null>(null)

  const [refreshAvailable, setRefreshAvailable] = useState(false)
  const [refreshReason, setRefreshReason] = useState('')
  const [refreshing, setRefreshing] = useState(false)
  const [refreshError, setRefreshError] = useState<string | null>(null)

  const [expanded, setExpanded] = useState<Set<string>>(() => new Set(expandedCache))
  const [sort, setSort] = useState<SortState | null>(sortCache)

  // T6: subcategory grouping
  const [collapsedSections, setCollapsedSections] = useState<Set<number>>(new Set())
  // Section headers stick just below the (variable-height, wrapping) column
  // header — measure it so the offset is exact rather than a fragile constant.
  const theadRef = useRef<HTMLTableSectionElement>(null)
  const [headerH, setHeaderH] = useState(0)
  useLayoutEffect(() => {
    const el = theadRef.current
    if (!el) return
    const measure = () => { const cell = el.querySelector('th'); setHeaderH(cell ? cell.getBoundingClientRect().height : el.getBoundingClientRect().height) }
    measure()
    if (typeof ResizeObserver === 'undefined') return
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  const [subcatOrder, setSubcatOrder] = useState<Map<number, number>>(new Map())
  const [taxonomy, setTaxonomy] = useState<SubcatBucket[]>([])

  // T7: per-row assign
  const [assigningKey, setAssigningKey] = useState<string | null>(null)
  const [assignError, setAssignError] = useState<string | null>(null)
  const [assignErrorKey, setAssignErrorKey] = useState<string | null>(null)

  // T8: manage panel
  const [showManage, setShowManage] = useState(false)
  const [editingBucket, setEditingBucket] = useState<{ id: number; label: string; color_hex: string } | null>(null)
  const [newBucketLabel, setNewBucketLabel] = useState('')
  const [newBucketColor, setNewBucketColor] = useState('#3b82f6')
  const [manageError, setManageError] = useState<string | null>(null)

  useEffect(() => { sortCache = sort }, [sort])
  useEffect(() => { expandedCache = expanded }, [expanded])

  const fetchPortfolio = useCallback(async () => {
    if (portfolioCache === null) setPortfolioLoading(true)
    setPortfolioError(null)
    try {
      const r = await fetch(`${API_BASE}/api/portfolio`)
      if (!r.ok) throw new Error(`HTTP ${r.status}`)
      const data = (await r.json()) as PortfolioData
      portfolioCache = data
      setPortfolio(data)
    } catch (e) {
      setPortfolioError(e instanceof Error ? e.message : 'Fetch failed')
    } finally {
      setPortfolioLoading(false)
    }
  }, [])

  // T6/T7: fetch taxonomy (sort order for grouping + options for assign dropdown)
  const refreshTaxonomy = useCallback(async () => {
    try {
      const d = await fetch(`${API_BASE}/api/portfolio/subcategories`).then(r => r.json())
      const buckets: SubcatBucket[] = d.subcategories ?? []
      setTaxonomy(buckets)
      setSubcatOrder(new Map(buckets.map(b => [b.id, b.sort_order])))
    } catch {}
  }, [])

  useEffect(() => {
    fetch(`${API_BASE}/api/portfolio/refresh`)
      .then((r) => r.json())
      .then((d) => {
        setRefreshAvailable(Boolean(d.available))
        setRefreshReason(d.reason ?? '')
      })
      .catch(() => setRefreshAvailable(false))
    fetchPortfolio()
    refreshTaxonomy()
  }, [fetchPortfolio, refreshTaxonomy])

  async function handleRefresh() {
    if (!refreshAvailable || refreshing) return
    setRefreshing(true)
    setRefreshError(null)
    try {
      const postRes = await fetch(`${API_BASE}/api/portfolio/refresh`, { method: 'POST' })
      const postJson = await postRes.json()
      if (postJson.available === false) {
        setRefreshError(postJson.reason ?? 'Not available')
        return
      }
      const jobId: string = postJson.job_id
      const poll = async (): Promise<void> => {
        const r = await fetch(`${API_BASE}/api/portfolio/refresh/${jobId}`)
        const j = (await r.json()) as RefreshStatus
        if (j.status === 'done') { await fetchPortfolio(); return }
        if (j.status === 'error') throw new Error(j.error ?? 'Refresh failed')
        await new Promise((res) => setTimeout(res, POLL_INTERVAL_MS))
        return poll()
      }
      await poll()
    } catch (e) {
      setRefreshError(e instanceof Error ? e.message : 'Refresh error')
    } finally {
      setRefreshing(false)
    }
  }

  function toggleExpand(symbol: string) {
    setExpanded((prev) => {
      const next = new Set(prev)
      if (next.has(symbol)) {
        next.delete(symbol)
      } else {
        next.add(symbol)
      }
      return next
    })
  }

  // T6: toggle collapsed state for a subcategory section
  function toggleSection(id: number) {
    setCollapsedSections(prev => {
      const next = new Set(prev)
      next.has(id) ? next.delete(id) : next.add(id)
      return next
    })
  }

  // T7: assign holding to subcategory
  async function handleAssign(instrumentKey: string, subcategoryId: number) {
    setAssigningKey(instrumentKey)
    setAssignError(null)
    setAssignErrorKey(null)
    try {
      const r = await fetch(
        `${API_BASE}/api/portfolio/holdings/${encodeURIComponent(instrumentKey)}/subcategory`,
        { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ subcategory_id: subcategoryId }) }
      )
      if (!r.ok) throw new Error(`${r.status}`)
      await fetchPortfolio()
      await refreshTaxonomy()
    } catch {
      setAssignError('Could not assign subcategory')
      setAssignErrorKey(instrumentKey)
    } finally {
      setAssigningKey(null)
    }
  }

  // T8: bucket management handlers
  async function handleCreateBucket() {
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
      setNewBucketColor('#3b82f6')
      await refreshTaxonomy()
    } catch (e) {
      if (!(e instanceof Error && e.message === '409')) setManageError('Could not create bucket')
    }
  }

  async function handleUpdateBucket(id: number) {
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
      await refreshTaxonomy()
      await fetchPortfolio()
    } catch (e) {
      if (!(e instanceof Error && e.message === '409')) setManageError('Could not update bucket')
    }
  }

  async function handleDeleteBucket(id: number, label: string) {
    if (!confirm(`Delete "${label}"? Holdings will be moved to Unassigned.`)) return
    setManageError(null)
    try {
      const r = await fetch(`${API_BASE}/api/portfolio/subcategories/${id}`, { method: 'DELETE' })
      if (!r.ok) {
        const errData = await r.json().catch(() => ({ detail: 'unknown' }))
        setManageError(`Could not delete: ${errData.detail}`)
        return
      }
      await refreshTaxonomy()
      await fetchPortfolio()
    } catch {
      setManageError('Could not delete bucket')
    }
  }

  const asOf      = portfolio?.as_of_date
  const positions = portfolio?.positions ?? []

  const sortedPositions = useMemo(() => {
    if (!sort) return positions
    return [...positions].sort((a, b) => compareBy(a, b, sort))
  }, [positions, sort])

  // T6: group sorted positions by subcategory, ordered by taxonomy sort_order
  const grouped = useMemo(() => {
    const map = new Map<number, { subcat: { id: number; label: string; color_hex: string }; rows: Position[] }>()
    for (const p of sortedPositions) {
      const sc = p.subcategory ?? { id: 0, label: 'Unassigned', color_hex: '#6b7280' }
      if (!map.has(sc.id)) map.set(sc.id, { subcat: sc, rows: [] })
      map.get(sc.id)!.rows.push(p)
    }
    return [...map.values()].sort((a, b) => {
      const oa = subcatOrder.get(a.subcat.id) ?? 999
      const ob = subcatOrder.get(b.subcat.id) ?? 999
      return oa - ob
    })
  }, [sortedPositions, subcatOrder])

  function handleSort(key: SortKey) {
    setSort((prev) => {
      if (!prev || prev.key !== key) return { key, dir: 'desc' }
      if (prev.dir === 'desc') return { key, dir: 'asc' }
      return null
    })
  }

  // T5: prefer subcategory pie data when available; fall back to sector/asset-class
  const subcatPieData: PieSlice[] | null = (portfolio?.allocation_by_subcategory?.length ?? 0) > 0
    ? portfolio!.allocation_by_subcategory!.map(s => ({ name: s.label, value: s.value, color_hex: s.color_hex }))
    : null

  const sectorFallbackData: PieSlice[] = (portfolio?.allocation_by_sector?.length ?? 0) > 0
    ? (portfolio?.allocation_by_sector ?? []).map(s => ({ name: s.sector, value: s.value }))
    : (portfolio?.allocation_by_asset_class ?? []).map(s => ({ name: s.asset_class, value: s.value }))

  const pieData = subcatPieData ?? sectorFallbackData
  const pieHeading = subcatPieData
    ? 'Allocation by subcategory'
    : ((portfolio?.allocation_by_sector?.length ?? 0) > 0 ? 'Allocation by sector' : 'Allocation')

  return (
    <div data-testid="portfolio-page" className="flex flex-col h-full">
      <div className="flex items-center justify-between px-6 py-4 border-b border-border-neutral">
        <div className="flex items-center gap-3">
          <BarChart2 className="w-5 h-5 text-accent" />
          <h1 className="text-lg font-semibold text-fg">Portfolio</h1>
          {asOf && <span className="text-xs text-muted">Last pulled: {relativeTime(asOf)}</span>}
        </div>
        <div className="flex items-center gap-2">
          {/* T8: manage buckets toggle */}
          <button
            onClick={() => setShowManage(v => !v)}
            className="inline-flex items-center gap-2 px-3 py-1.5 text-sm rounded border border-neutral-300 dark:border-neutral-600 text-fg hover:border-accent hover:text-accent transition-colors"
          >
            <Settings size={14} />
            {showManage ? 'Done' : 'Manage buckets'}
          </button>
          <button
            onClick={handleRefresh}
            disabled={!refreshAvailable || refreshing}
            title={!refreshAvailable ? refreshReason || 'IBKR Flex not configured' : undefined}
            className="inline-flex items-center gap-2 px-3 py-1.5 text-sm rounded border border-border-neutral text-fg hover:border-accent hover:text-accent disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? 'animate-spin' : ''}`} />
            {refreshing ? 'Refreshing…' : 'Refresh from IBKR'}
          </button>
        </div>
      </div>

      {/* T8: manage buckets panel */}
      {showManage && (
        <div className="mx-6 mt-2 mb-3 p-4 rounded-lg border border-neutral-200 dark:border-neutral-700 bg-neutral-50 dark:bg-neutral-900/60 text-sm">
          <div className="font-medium text-fg mb-3">Subcategory buckets</div>
          <div className="space-y-2 mb-4">
            {taxonomy.map(b => (
              <div key={b.id} className="flex items-center gap-2">
                <span className="w-3 h-3 rounded-full shrink-0" style={{ backgroundColor: b.color_hex }} />
                {editingBucket?.id === b.id ? (
                  <>
                    <input
                      className="flex-1 text-xs bg-white dark:bg-neutral-800 border border-neutral-300 dark:border-neutral-600 rounded px-2 py-0.5"
                      value={editingBucket.label}
                      onChange={e => setEditingBucket(prev => prev ? { ...prev, label: e.target.value } : prev)}
                    />
                    <input
                      type="color"
                      className="w-6 h-6 rounded cursor-pointer border-0"
                      value={editingBucket.color_hex}
                      onChange={e => setEditingBucket(prev => prev ? { ...prev, color_hex: e.target.value } : prev)}
                    />
                    <button onClick={() => handleUpdateBucket(b.id)} className="text-xs text-accent hover:underline">Save</button>
                    <button onClick={() => setEditingBucket(null)} className="text-xs text-muted hover:underline">Cancel</button>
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
                        onClick={() => handleDeleteBucket(b.id, b.label)}
                        className="text-xs text-red-500 dark:text-red-400 hover:underline"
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
          <div className="flex items-center gap-2 pt-3 border-t border-neutral-200 dark:border-neutral-700">
            <input
              placeholder="New bucket name"
              className="flex-1 text-xs bg-white dark:bg-neutral-800 border border-neutral-300 dark:border-neutral-600 rounded px-2 py-1"
              value={newBucketLabel}
              onChange={e => setNewBucketLabel(e.target.value)}
            />
            <input
              type="color"
              value={newBucketColor}
              onChange={e => setNewBucketColor(e.target.value)}
              className="w-6 h-6 rounded cursor-pointer border-0"
            />
            <button
              onClick={handleCreateBucket}
              disabled={!newBucketLabel.trim()}
              className="text-xs px-2 py-1 rounded bg-accent text-white disabled:opacity-40"
            >
              Add
            </button>
          </div>
          {manageError && <p className="mt-2 text-xs text-red-500 dark:text-red-400">{manageError}</p>}
        </div>
      )}

      {portfolio && positions.length > 0 && (
        <div className="flex items-center gap-4 px-6 py-3 border-b border-border-neutral text-sm">
          <span className="text-fg font-semibold">
            €{portfolio.nav_eur?.toLocaleString(undefined, { maximumFractionDigits: 0 })}
          </span>
          <span className="text-muted capitalize">{portfolio.nav_basis}</span>
          {portfolio.as_of_date && <span className="text-muted">as of {portfolio.as_of_date}</span>}
          <span className="text-muted">{positions.length} position{positions.length !== 1 ? 's' : ''}</span>
          {portfolio.reconciled && (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-medium bg-positive/10 text-positive border border-positive/30">
              Reconciled ✓
            </span>
          )}
        </div>
      )}

      {refreshError && (
        <div className="mx-6 mt-3 px-3 py-2 bg-negative/10 border border-negative/40 text-negative text-sm rounded">
          Refresh failed: {refreshError}
        </div>
      )}

      <div className="flex-1 overflow-auto px-6 pb-4">
        {portfolioLoading && !portfolio && (
          <p className="text-muted text-sm flex items-center gap-2">
            <LoaderCircle size={14} className="animate-spin text-muted" />
            Loading portfolio…
          </p>
        )}

        {portfolioError && !portfolioLoading && !portfolio && (
          <p className="text-negative text-sm">Failed to load portfolio: {portfolioError}</p>
        )}

        {portfolio && (
          positions.length === 0 ? (
            <div className="flex flex-col items-center justify-center h-full text-center py-16">
              <BarChart2 className="w-8 h-8 text-muted mb-4" />
              <p className="text-muted text-sm">
                No positions found. Run a Flex pull to populate your portfolio.
              </p>
            </div>
          ) : (
            <div className="pt-4 animate-fade-in motion-reduce:animate-none">
              {pieData.length > 0 && (
                <AllocationPie data={pieData} heading={pieHeading} />
              )}

              {!portfolio.reconciled && (
                <div className="mb-4 flex items-center gap-2 px-3 py-2 bg-warning/10 border border-warning/40 text-warning text-sm rounded">
                  <AlertTriangle className="w-4 h-4 shrink-0" />
                  <span>Positions shown may be unreconciled as of {portfolio.as_of_date}</span>
                </div>
              )}

              <table className="w-full text-sm border-separate border-spacing-0">
                <thead ref={theadRef}>
                  <tr className="sticky top-0 z-30 bg-bg [&>th]:border-b [&>th]:border-border-neutral text-left text-xs text-muted">
                    <th className="sticky top-0 z-30 py-2 w-6 bg-bg"></th>
                    <SortableTh label="Instrument" sortKey="instrument" sort={sort} onSort={handleSort} extraCls="pr-4" />
                    <SortableTh label="Class" sortKey="asset_class" sort={sort} onSort={handleSort} extraCls="pr-4" />
                    <SortableTh label="Qty" sortKey="quantity" sort={sort} onSort={handleSort} align="right" extraCls="pr-4" />
                    <SortableTh label="Avg Cost" sortKey="avg_cost_base" sort={sort} onSort={handleSort} align="right" extraCls="pr-4" />
                    <SortableTh label="Value (€)" sortKey="value" sort={sort} onSort={handleSort} align="right" extraCls="pr-4" />
                    <th className="sticky top-0 z-30 py-2 pr-2 text-center bg-bg uppercase tracking-wider">Basis</th>
                    <SortableTh label="Weight" sortKey="weight_pct" sort={sort} onSort={handleSort} align="right" extraCls="pr-4" />
                    <SortableTh label="YTD P&L" sortKey="realized_pnl_ytd_base" sort={sort} onSort={handleSort} align="right" />
                    <th className="sticky top-0 z-30 py-2 pl-4 bg-bg"></th>
                  </tr>
                </thead>
                <tbody>
                  {/* T6: render positions grouped by subcategory */}
                  {grouped.map(({ subcat, rows }) => {
                    const isCollapsed = collapsedSections.has(subcat.id)
                    const groupValue = rows.reduce((s, p) => s + p.value, 0)
                    const groupWeight = rows.reduce((s, p) => s + p.weight_pct, 0)
                    return (
                      <Fragment key={subcat.id}>
                        {/* Section header row */}
                        <tr
                          className="cursor-pointer select-none"
                          onClick={() => toggleSection(subcat.id)}
                          data-testid={`section-header-${subcat.id}`}
                        >
                          <td
                            colSpan={10}
                            className="sticky z-20 py-1.5 px-3 bg-neutral-100 dark:bg-neutral-800 border-y border-border-neutral"
                            style={{ top: headerH || 48 }}
                          >
                            <div className="flex items-center gap-2 text-xs">
                              <span
                                className="inline-block w-2.5 h-2.5 rounded-full shrink-0"
                                style={{ backgroundColor: subcat.color_hex }}
                              />
                              <span className="font-medium text-fg">{subcat.label}</span>
                              <span className="text-muted">({rows.length})</span>
                              <span className="ml-auto text-muted">
                                €{groupValue.toLocaleString(undefined, { maximumFractionDigits: 0 })}
                                <span className="ml-2">{groupWeight.toFixed(1)}%</span>
                              </span>
                              {isCollapsed
                                ? <ChevronRight size={12} className="text-muted shrink-0" />
                                : <ChevronDown size={12} className="text-muted shrink-0" />
                              }
                            </div>
                          </td>
                        </tr>

                        {/* Position rows (hidden when section is collapsed) */}
                        {!isCollapsed && rows.map((p, idx) => {
                          const rowKey = `${p.symbol}:${p.listing_exchange ?? idx}`
                          const isExpanded = expanded.has(rowKey)
                          const lots = p.lots ?? []
                          return (
                            <Fragment key={rowKey}>
                              <tr className="[&>td]:border-b [&>td]:border-border-neutral/60 hover:bg-fg/5">
                                <td className="py-2 w-6">
                                  <button
                                    onClick={() => toggleExpand(rowKey)}
                                    aria-label={`Toggle ${p.symbol} details`}
                                    className="text-muted hover:text-fg transition-colors"
                                  >
                                    {isExpanded
                                      ? <ChevronDown size={14} />
                                      : <ChevronRight size={14} />
                                    }
                                  </button>
                                </td>
                                <td className="py-2 pr-4">
                                  <div className="font-medium text-fg">{p.name ?? p.symbol}</div>
                                  {p.name && (
                                    <div className="text-xs text-muted">{p.symbol}</div>
                                  )}
                                </td>
                                <td className="py-2 pr-4 text-muted">{p.asset_class}</td>
                                <td className="py-2 pr-4 text-right text-fg">{p.quantity}</td>
                                <td className="py-2 pr-4 text-right text-fg">
                                  {p.avg_cost_base?.toLocaleString(undefined, { maximumFractionDigits: 2 })}
                                </td>
                                <td className="py-2 pr-4 text-right text-fg">
                                  {p.value?.toLocaleString(undefined, { maximumFractionDigits: 0 })}
                                </td>
                                <td className="py-2 pr-2 text-center">
                                  <span
                                    className={`text-xs px-1 rounded ${
                                      p.value_basis === 'market'
                                        ? 'bg-accent/15 text-accent'
                                        : 'bg-neutral-100 dark:bg-neutral-800 text-muted'
                                    }`}
                                  >
                                    {p.value_basis === 'market' ? 'M' : 'C'}
                                  </span>
                                </td>
                                <td className="py-2 pr-4 text-right text-fg">{p.weight_pct?.toFixed(1)}%</td>
                                <td className={`py-2 text-right text-sm ${
                                  p.realized_pnl_ytd_base >= 0 ? 'text-positive' : 'text-negative'
                                }`}>
                                  {p.realized_pnl_ytd_base >= 0 ? '+' : ''}
                                  {p.realized_pnl_ytd_base?.toLocaleString(undefined, { maximumFractionDigits: 0 })}
                                </td>
                                <td className="py-2 pl-4">
                                  <button
                                    onClick={() => navigate(`/tradingagents?ticker=${encodeURIComponent(p.analyst_ticker)}`)}
                                    title={p.ticker_unverified ? `Unverified ticker: ${p.analyst_ticker} — please verify before running` : undefined}
                                    className="inline-flex items-center gap-1 px-2 py-1 text-xs rounded border border-border-neutral text-muted hover:border-accent hover:text-accent transition-colors whitespace-nowrap"
                                  >
                                    Analyse
                                    <ArrowRight size={12} />
                                  </button>
                                </td>
                              </tr>

                              {isExpanded && (
                                <tr className="[&>td]:border-b [&>td]:border-border-neutral/60">
                                  <td colSpan={10} className="py-3 px-4 bg-surface/60">
                                    <div
                                      data-testid={`detail-${p.symbol}`}
                                      className="flex flex-col md:flex-row gap-4 text-xs"
                                    >
                                      <div className="md:w-3/5 min-w-0">
                                        <Sparkline
                                          analystTicker={p.analyst_ticker}
                                          from={sixMonthsAgoIso()}
                                          isin={p.isin}
                                          buyPrices={(p.lots ?? []).map((l) => l.price_native)}
                                        />
                                      </div>
                                      <div className="md:w-2/5 flex flex-col gap-2">
                                        <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
                                          <span className="text-muted">
                                            First bought:{' '}
                                            <span className="text-fg">{p.first_bought ?? '—'}</span>
                                          </span>
                                          <span className="text-muted">
                                            Unrealized P&L:{' '}
                                            {p.unrealized_pnl_base == null
                                              ? <span className="text-fg">— (cost basis)</span>
                                              : <span className={p.unrealized_pnl_base >= 0 ? 'text-positive' : 'text-negative'}>
                                                  {p.unrealized_pnl_base >= 0 ? '+' : ''}
                                                  {p.unrealized_pnl_base.toLocaleString(undefined, { maximumFractionDigits: 2 })}
                                                </span>
                                            }
                                          </span>
                                        </div>

                                        {/* T7: assign subcategory dropdown */}
                                        {taxonomy.length > 0 && p.instrument_key && (
                                          <div className="mt-2 flex items-center gap-2 flex-wrap">
                                            <label className="text-muted text-xs">Subcategory:</label>
                                            <select
                                              className="text-xs bg-neutral-100 dark:bg-neutral-800 border border-neutral-300 dark:border-neutral-600 rounded px-1.5 py-0.5 text-fg"
                                              value={p.subcategory?.id ?? 0}
                                              disabled={assigningKey === p.instrument_key}
                                              onChange={(e) => handleAssign(p.instrument_key!, Number(e.target.value))}
                                            >
                                              {taxonomy.map(b => (
                                                <option key={b.id} value={b.id}>{b.label}</option>
                                              ))}
                                            </select>
                                            {assigningKey === p.instrument_key && (
                                              <span className="text-xs text-muted">Saving…</span>
                                            )}
                                            {assignError && assignErrorKey === p.instrument_key && (
                                              <span className="text-xs text-red-500 dark:text-red-400">{assignError}</span>
                                            )}
                                          </div>
                                        )}

                                        {lots.length === 0 ? (
                                          <span className="text-muted">No lot detail available.</span>
                                        ) : (() => {
                                          const groups = groupLotsByDate(lots)
                                          const totalQty = groups.reduce((sum, g) => sum + g.quantity, 0)
                                          const totalCost = groups.reduce((sum, g) => sum + g.quantity * g.avgPrice, 0)
                                          const ccy = groups[0]?.currency ?? ''
                                          const qtyFmt = (n: number) => n.toLocaleString(undefined, { maximumFractionDigits: 4 })
                                          const priceFmt = (n: number) => n.toLocaleString(undefined, { maximumFractionDigits: 4 })
                                          const costFmt = (n: number) => n.toLocaleString(undefined, { maximumFractionDigits: 2 })
                                          return (
                                            <table className="w-full text-xs border-collapse font-mono">
                                              <thead>
                                                <tr className="text-left text-[10px] uppercase tracking-wider text-muted border-b border-border-neutral">
                                                  <th className="py-1 pr-3 font-medium">Date</th>
                                                  <th className="py-1 pr-3 font-medium text-right">Qty</th>
                                                  <th className="py-1 pr-3 font-medium text-right">Avg Price</th>
                                                  <th className="py-1 font-medium text-right">Cost</th>
                                                </tr>
                                              </thead>
                                              <tbody>
                                                {groups.map((g) => (
                                                  <tr key={g.date} className="border-b border-border-neutral/40">
                                                    <td className="py-1 pr-3 text-fg">{g.date}</td>
                                                    <td className="py-1 pr-3 text-right text-fg">{qtyFmt(g.quantity)}</td>
                                                    <td className="py-1 pr-3 text-right text-fg">{priceFmt(g.avgPrice)}</td>
                                                    <td className="py-1 text-right text-fg">{costFmt(g.quantity * g.avgPrice)} {g.currency}</td>
                                                  </tr>
                                                ))}
                                              </tbody>
                                              {groups.length > 1 && (
                                                <tfoot>
                                                  <tr className="text-fg font-semibold">
                                                    <td className="py-1 pr-3">Total</td>
                                                    <td className="py-1 pr-3 text-right">{qtyFmt(totalQty)}</td>
                                                    <td className="py-1 pr-3 text-right">{priceFmt(totalQty ? totalCost / totalQty : 0)}</td>
                                                    <td className="py-1 text-right">{costFmt(totalCost)} {ccy}</td>
                                                  </tr>
                                                </tfoot>
                                              )}
                                            </table>
                                          )
                                        })()}
                                      </div>
                                    </div>
                                  </td>
                                </tr>
                              )}
                            </Fragment>
                          )
                        })}
                      </Fragment>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )
        )}
      </div>
    </div>
  )
}
