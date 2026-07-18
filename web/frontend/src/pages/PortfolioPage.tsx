import { useState, useEffect, useCallback, useMemo, Fragment } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  BarChart2, RefreshCw, AlertTriangle, ArrowRight, ArrowUp, ArrowDown, LoaderCircle,
  ChevronRight, ChevronDown, ArrowUpRight, Search,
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
  subcategory?: { id: string; label: string; color_hex?: string } | null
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

function AllocationPie({ data, heading }: { data: PieSlice[]; heading: string }) {
  if (!data || data.length === 0) return null
  const total = data.reduce((sum, d) => sum + d.value, 0)
  const pct = (v: number) => (total > 0 ? (v / total) * 100 : 0)
  const sorted = [...data].sort((a, b) => b.value - a.value)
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
                      <span className="w-2.5 h-2.5 rounded-full shrink-0" style={{ background: PIE_COLORS[i % PIE_COLORS.length] }} />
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
                stroke="var(--color-bg)"
                strokeWidth={1.5}
                isAnimationActive={false}
              >
                {sorted.map((d, i) => (
                  <Cell key={d.name} fill={PIE_COLORS[i % PIE_COLORS.length]} />
                ))}
              </Pie>
              <Tooltip
                formatter={(value: number) =>
                  `€${value.toLocaleString(undefined, { maximumFractionDigits: 0 })} · ${pct(value).toFixed(1)}%`
                }
                contentStyle={{
                  backgroundColor: 'var(--color-surface)',
                  border: '1px solid var(--color-border)',
                  borderRadius: '6px',
                  color: 'var(--color-fg)',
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

function monthsAgoIso(months: number): string {
  const d = new Date()
  d.setMonth(d.getMonth() - months)
  return d.toISOString().slice(0, 10)
}

type SparkRange = '6M' | '1Y' | 'MAX'

// Default the snapshot window to whatever actually covers the holding period —
// a position first bought last November is uninformative on a 6-month view.
function defaultSparkRange(firstBought: string | null): SparkRange {
  if (!firstBought) return '6M'
  const months = (Date.now() - new Date(firstBought).getTime()) / (1000 * 60 * 60 * 24 * 30.44)
  if (months <= 6) return '6M'
  if (months <= 12) return '1Y'
  return 'MAX'
}

function sparkRangeFrom(range: SparkRange, firstBought: string | null): string {
  if (range === '6M') return monthsAgoIso(6)
  if (range === '1Y') return monthsAgoIso(12)
  return firstBought ?? monthsAgoIso(60)
}

function RangeSwitch({ range, onChange }: { range: SparkRange; onChange: (r: SparkRange) => void }) {
  return (
    <div className="inline-flex rounded border border-border-neutral overflow-hidden">
      {(['6M', '1Y', 'MAX'] as SparkRange[]).map((r) => (
        <button
          key={r}
          onClick={() => onChange(r)}
          className={`px-1.5 py-0.5 text-[10px] font-mono transition-colors ${
            range === r ? 'bg-accent/15 text-accent' : 'text-muted hover:text-fg hover:bg-fg/5'
          }`}
        >
          {r}
        </button>
      ))}
    </div>
  )
}

// ── Column sorting ────────────────────────────────────────────────────────────

type SortKey = 'instrument' | 'asset_class' | 'quantity' | 'avg_cost_base' | 'value' | 'weight_pct' | 'pnl_pct' | 'ytd_pnl_pct' | 'pnl_abs'
type SortDir = 'asc' | 'desc'
interface SortState { key: SortKey; dir: SortDir }

function costBasis(p: Position): number {
  return (p.avg_cost_base ?? 0) * (p.quantity ?? 0)
}
function pnlPct(p: Position): number | null {
  const cost = costBasis(p)
  return p.unrealized_pnl_base != null && cost > 0 ? (p.unrealized_pnl_base / cost) * 100 : null
}
function ytdPnlPct(p: Position): number | null {
  const cost = costBasis(p)
  return cost > 0 ? (p.realized_pnl_ytd_base / cost) * 100 : null
}
function pnlAbs(p: Position): number | null {
  return p.unrealized_pnl_base ?? null
}
const DERIVED_SORT: Record<string, (p: Position) => number | null> = {
  pnl_pct: pnlPct,
  ytd_pnl_pct: ytdPnlPct,
  pnl_abs: pnlAbs,
}

function compareBy(a: Position, b: Position, { key, dir }: SortState): number {
  const mul = dir === 'asc' ? 1 : -1
  if (key === 'instrument') {
    return mul * (a.name ?? a.symbol).localeCompare(b.name ?? b.symbol, undefined, { sensitivity: 'base' })
  }
  if (key === 'asset_class') {
    return mul * a.asset_class.localeCompare(b.asset_class, undefined, { sensitivity: 'base' })
  }
  const derived = DERIVED_SORT[key]
  const av = derived ? derived(a) : (a as unknown as Record<string, number>)[key]
  const bv = derived ? derived(b) : (b as unknown as Record<string, number>)[key]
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
    <th className={`py-2 bg-surface ${alignCls} ${extraCls}`}>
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

function Sparkline({ analystTicker, firstBought, isin, buyPrices }: {
  analystTicker: string
  firstBought: string | null
  isin?: string | null
  buyPrices: number[]
}) {
  const [points, setPoints] = useState<HistPoint[] | null>(null)
  const [failed, setFailed] = useState(false)
  const [range, setRange] = useState<SparkRange>(() => defaultSparkRange(firstBought))
  const from = sparkRangeFrom(range, firstBought)

  useEffect(() => {
    setFailed(false)
    const cacheKey = `${analystTicker}:${from}`
    if (HISTORY_CACHE.has(cacheKey)) {
      setPoints(HISTORY_CACHE.get(cacheKey)!)
      return
    }
    let alive = true
    const qs = new URLSearchParams({ ticker: analystTicker, from })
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
      <div className="flex items-center gap-2">
        <RangeSwitch range={range} onChange={setRange} />
        {fullChartLink}
      </div>
    </div>
  )

  const first = points[0].close
  const last = points[points.length - 1].close
  const changePct = first > 0 ? ((last - first) / first) * 100 : 0
  const up = last >= first
  const isDark = document.documentElement.classList.contains('dark')
  const lineColor = SNAPSHOT_COLORS[isDark ? 'dark' : 'light'][up ? 'up' : 'down']
  const axisTick = { fill: '#9ca3af', fontSize: 10 }
  const levels = Array.from(new Set(buyPrices.filter((n) => Number.isFinite(n) && n > 0))).slice(0, 4)
  const fmtDate = (d: string) => d?.slice(2, 7)

  return (
    <div data-testid="sparkline" className="rounded-md border border-border-neutral bg-surface px-3 pt-2 pb-1 animate-fade-in motion-reduce:animate-none">
      <div className="flex items-center justify-between text-xs mb-1">
        <div className="flex items-center gap-2">
          <span className="text-muted uppercase tracking-wider text-[10px]">{range} snapshot</span>
          <span className={`font-mono font-medium ${up ? 'text-positive' : 'text-negative'}`}>
            {up ? '+' : ''}{changePct.toFixed(1)}%
          </span>
          <span className="font-mono text-fg">{last.toLocaleString(undefined, { maximumFractionDigits: 2 })}</span>
        </div>
        <div className="flex items-center gap-2">
          <RangeSwitch range={range} onChange={setRange} />
          {fullChartLink}
        </div>
      </div>
      <ResponsiveContainer width="100%" height={170}>
        <LineChart data={points} margin={{ top: 6, right: 10, bottom: 0, left: 0 }}>
          <XAxis dataKey="date" tick={axisTick} tickFormatter={fmtDate} minTickGap={40} axisLine={false} tickLine={false} />
          <YAxis tick={axisTick} domain={['auto', 'auto']} width={44} axisLine={false} tickLine={false}
                 tickFormatter={(v: number) => v.toLocaleString(undefined, { maximumFractionDigits: 0 })} />
          <Tooltip
            formatter={(v: number) => v.toLocaleString(undefined, { maximumFractionDigits: 2 })}
            labelFormatter={(l) => String(l)}
            contentStyle={{ backgroundColor: 'var(--color-surface)', border: '1px solid var(--color-border)', borderRadius: 6, color: 'var(--color-fg)', fontSize: 12 }}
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
  const [query, setQuery] = useState('')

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

  useEffect(() => {
    fetch(`${API_BASE}/api/portfolio/refresh`)
      .then((r) => r.json())
      .then((d) => {
        setRefreshAvailable(Boolean(d.available))
        setRefreshReason(d.reason ?? '')
      })
      .catch(() => setRefreshAvailable(false))
    fetchPortfolio()
  }, [fetchPortfolio])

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

  const asOf      = portfolio?.as_of_date
  const positions = portfolio?.positions ?? []

  const sortedPositions = useMemo(() => {
    if (!sort) return positions
    return [...positions].sort((a, b) => compareBy(a, b, sort))
  }, [positions, sort])

  const visiblePositions = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return sortedPositions
    return sortedPositions.filter((p) => {
      const hay = [p.name, p.symbol, p.analyst_ticker, p.sector, p.subcategory?.label]
        .filter(Boolean)
        .join(' ')
        .toLowerCase()
      return hay.includes(q)
    })
  }, [sortedPositions, query])

  function handleSort(key: SortKey) {
    setSort((prev) => {
      if (!prev || prev.key !== key) return { key, dir: 'desc' }
      if (prev.dir === 'desc') return { key, dir: 'asc' }
      return null
    })
  }

  const usingSectorData = (portfolio?.allocation_by_sector?.length ?? 0) > 0
  const sectorPieData: PieSlice[] = usingSectorData
    ? (portfolio?.allocation_by_sector ?? []).map((s) => ({ name: s.sector, value: s.value }))
    : (portfolio?.allocation_by_asset_class ?? []).map((s) => ({ name: s.asset_class, value: s.value }))
  const pieHeading = usingSectorData ? 'Allocation by sector' : 'Allocation'

  return (
    <div data-testid="portfolio-page" className="flex flex-col h-full">
      <div className="flex items-center justify-between px-6 py-4 border-b border-border-neutral">
        <div className="flex items-center gap-3">
          <BarChart2 className="w-5 h-5 text-accent" />
          <h1 className="text-lg font-semibold text-fg">Portfolio</h1>
          {asOf && <span className="text-xs text-muted">Last pulled: {relativeTime(asOf)}</span>}
        </div>
        <div className="flex items-center gap-2">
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

      <div className="flex-1 overflow-auto px-6 py-4">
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
            <div className="animate-fade-in motion-reduce:animate-none">
              {sectorPieData.length > 0 && (
                <AllocationPie data={sectorPieData} heading={pieHeading} />
              )}

              {!portfolio.reconciled && (
                <div className="mb-4 flex items-center gap-2 px-3 py-2 bg-warning/10 border border-warning/40 text-warning text-sm rounded">
                  <AlertTriangle className="w-4 h-4 shrink-0" />
                  <span>Positions shown may be unreconciled as of {portfolio.as_of_date}</span>
                </div>
              )}

              <div className="mb-3 flex items-center gap-3">
                <div className="relative flex-1 max-w-xs">
                  <Search size={14} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-muted pointer-events-none" />
                  <input
                    type="text"
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    placeholder="Search instrument, ticker, sector…"
                    aria-label="Search positions"
                    className="w-full bg-surface border border-border-neutral rounded-md pl-8 pr-3 py-1.5 text-xs text-fg placeholder:text-muted focus:outline-none focus:border-accent focus:ring-2 focus:ring-accent/20 transition-colors"
                  />
                </div>
                {query && (
                  <span className="text-xs text-muted whitespace-nowrap">
                    {visiblePositions.length} of {positions.length}
                  </span>
                )}
              </div>

              <table className="w-full text-sm border-collapse">
                <thead>
                  <tr className="sticky top-0 z-20 bg-surface border-b border-border-neutral text-left text-xs text-muted">
                    <th className="py-2 w-6 bg-surface"></th>
                    <SortableTh label="Instrument" sortKey="instrument" sort={sort} onSort={handleSort} extraCls="pr-4" />
                    <SortableTh label="Class" sortKey="asset_class" sort={sort} onSort={handleSort} extraCls="pr-4" />
                    <SortableTh label="Qty" sortKey="quantity" sort={sort} onSort={handleSort} align="right" extraCls="pr-4" />
                    <SortableTh label="Avg Cost" sortKey="avg_cost_base" sort={sort} onSort={handleSort} align="right" extraCls="pr-4" />
                    <SortableTh label="Value (€)" sortKey="value" sort={sort} onSort={handleSort} align="right" extraCls="pr-4" />
                    <th className="py-2 pr-2 text-center bg-surface uppercase tracking-wider">Basis</th>
                    <SortableTh label="Weight" sortKey="weight_pct" sort={sort} onSort={handleSort} align="right" extraCls="pr-4" />
                    <SortableTh label="P&L %" sortKey="pnl_pct" sort={sort} onSort={handleSort} align="right" extraCls="pr-4" />
                    <SortableTh label="YTD %" sortKey="ytd_pnl_pct" sort={sort} onSort={handleSort} align="right" extraCls="pr-4" />
                    <SortableTh label="P&L" sortKey="pnl_abs" sort={sort} onSort={handleSort} align="right" />
                    <th className="py-2 pl-4 bg-surface"></th>
                  </tr>
                </thead>
                <tbody>
                  {visiblePositions.map((p, idx) => {
                    const rowKey = `${p.symbol}:${p.listing_exchange ?? idx}`
                    const isExpanded = expanded.has(rowKey)
                    const lots = p.lots ?? []
                    const pnlP = pnlPct(p)
                    const ytdP = ytdPnlPct(p)
                    const pnlA = pnlAbs(p)
                    return (
                      <Fragment key={rowKey}>
                        <tr className="border-b border-border-neutral/60 hover:bg-fg/5">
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
                          <td className="py-2 pr-4 text-right text-sm">
                            {pnlP == null
                              ? <span className="text-muted">—</span>
                              : <span className={pnlP >= 0 ? 'text-positive' : 'text-negative'}>{pnlP >= 0 ? '+' : ''}{pnlP.toFixed(1)}%</span>}
                          </td>
                          <td className="py-2 pr-4 text-right text-sm">
                            {ytdP == null
                              ? <span className="text-muted">—</span>
                              : <span className={ytdP >= 0 ? 'text-positive' : 'text-negative'}>{ytdP >= 0 ? '+' : ''}{ytdP.toFixed(1)}%</span>}
                          </td>
                          <td className="py-2 text-right text-sm">
                            {pnlA == null
                              ? <span className="text-muted">—</span>
                              : <span className={pnlA >= 0 ? 'text-positive' : 'text-negative'}>{pnlA >= 0 ? '+' : ''}{pnlA.toLocaleString(undefined, { maximumFractionDigits: 0 })}</span>}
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
                          <tr className="border-b border-border-neutral/60">
                            <td colSpan={12} className="py-3 px-4 bg-surface/60">
                              <div
                                data-testid={`detail-${p.symbol}`}
                                className="flex flex-col md:flex-row gap-4 text-xs"
                              >
                                <div className="md:w-3/5 min-w-0">
                                  <Sparkline
                                    analystTicker={p.analyst_ticker}
                                    firstBought={p.first_bought ?? null}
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
                                        <tfoot>
                                          <tr className="text-fg font-semibold border-t border-border-neutral">
                                            <td className="py-1 pr-3">Total</td>
                                            <td className="py-1 pr-3 text-right">{qtyFmt(totalQty)}</td>
                                            <td className="py-1 pr-3 text-right">{priceFmt(totalQty ? totalCost / totalQty : 0)}</td>
                                            <td className="py-1 text-right">{costFmt(totalCost)} {ccy}</td>
                                          </tr>
                                        </tfoot>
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
                </tbody>
              </table>
              {query && visiblePositions.length === 0 && (
                <div className="py-6 text-center text-sm text-muted">No positions match &ldquo;{query}&rdquo;.</div>
              )}
            </div>
          )
        )}
      </div>
    </div>
  )
}
