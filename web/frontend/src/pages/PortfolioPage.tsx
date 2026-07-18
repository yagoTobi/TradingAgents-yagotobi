import { useState, useEffect, useCallback, Fragment } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  BarChart2, RefreshCw, AlertTriangle, ArrowRight, LoaderCircle,
  ChevronRight, ChevronDown, ArrowUpRight,
} from 'lucide-react'
import {
  PieChart, Pie, Cell, Tooltip, ResponsiveContainer, Legend,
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
  '#3b82f6',
  '#10b981',
  '#f59e0b',
  '#8b5cf6',
  '#ef4444',
  '#06b6d4',
]

function AllocationPie({ data, heading }: { data: PieSlice[]; heading: string }) {
  if (!data || data.length === 0) return null
  return (
    <div className="mb-6">
      <h2 className="text-xs text-muted uppercase tracking-wider mb-2">{heading}</h2>
      <ResponsiveContainer width="100%" height={220}>
        <PieChart>
          <Pie
            data={data}
            cx="50%"
            cy="50%"
            innerRadius={55}
            outerRadius={90}
            dataKey="value"
            paddingAngle={data.length > 1 ? 2 : 0}
          >
            {data.map((_, index) => (
              <Cell key={`cell-${index}`} fill={PIE_COLORS[index % PIE_COLORS.length]} />
            ))}
          </Pie>
          <Tooltip
            formatter={(value: number) =>
              `€${value.toLocaleString(undefined, { maximumFractionDigits: 0 })}`
            }
            contentStyle={{
              backgroundColor: 'var(--color-surface)',
              border: '1px solid var(--color-border)',
              borderRadius: '6px',
              color: 'var(--color-fg)',
              fontSize: '12px',
            }}
          />
          <Legend
            iconType="circle"
            iconSize={8}
            formatter={(value) => (
              <span style={{ color: 'var(--color-fg)', fontSize: '12px' }}>{value}</span>
            )}
          />
        </PieChart>
      </ResponsiveContainer>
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

// ── TradingView helpers ───────────────────────────────────────────────────────

// IBKR listing_exchange -> TradingView exchange prefix. Best-effort; unmapped -> null (fallback).
const TV_EXCHANGE: Record<string, string> = {
  NASDAQ: 'NASDAQ', NYSE: 'NYSE', ARCA: 'AMEX', BATS: 'BATS', AMEX: 'AMEX',
  XETRA: 'XETR', IBIS: 'XETR',
  LSE: 'LSE', LSEETF: 'LSE',
  SBF: 'EURONEXT', AEB: 'EURONEXT', AMS: 'EURONEXT',
  BVME: 'MIL', EBS: 'SIX', BM: 'BME', BME: 'BME',
}

function tvSymbol(symbol: string, listingExchange: string | null): string | null {
  if (!listingExchange) return null
  const ex = TV_EXCHANGE[listingExchange.toUpperCase()]
  return ex ? `${ex}:${symbol}` : null
}

function tvHref(symbol: string, listingExchange: string | null): string {
  const sym = tvSymbol(symbol, listingExchange)
  return sym
    ? `https://www.tradingview.com/chart/?symbol=${encodeURIComponent(sym)}`
    : `https://www.tradingview.com/symbols/${encodeURIComponent(symbol)}/`
}

// ── Sparkline component ───────────────────────────────────────────────────────

interface HistPoint { date: string; close: number }

function Sparkline({ analystTicker, from, buyPrices }: {
  analystTicker: string
  from: string | null
  buyPrices: number[]
}) {
  const [points, setPoints] = useState<HistPoint[] | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let alive = true
    const qs = new URLSearchParams({ ticker: analystTicker })
    if (from) qs.set('from', from)
    fetch(`${API_BASE}/api/portfolio/history?${qs.toString()}`)
      .then((r) => r.json())
      .then((d) => { if (alive) setPoints(Array.isArray(d.points) ? d.points : []) })
      .catch(() => { if (alive) { setFailed(true); setPoints([]) } })
    return () => { alive = false }
  }, [analystTicker, from])

  if (points === null) return (
    <div className="text-xs text-muted" data-testid="sparkline-loading">Loading chart…</div>
  )
  if (failed || points.length === 0) return (
    <div className="text-xs text-muted" data-testid="sparkline-empty">No chart data available.</div>
  )

  const first = points[0].close
  const last = points[points.length - 1].close
  const lineColor = last >= first ? '#16a34a' : '#dc2626'
  const axisTick = { fill: '#9ca3af', fontSize: 10 }
  const levels = Array.from(new Set(buyPrices.filter((n) => Number.isFinite(n) && n > 0))).slice(0, 4)
  const fmtDate = (d: string) => d?.slice(2, 7)

  return (
    <div data-testid="sparkline">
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

// ─────────────────────────────────────────────────────────────────────────────

export default function PortfolioPage() {
  const navigate = useNavigate()
  const [portfolio, setPortfolio] = useState<PortfolioData | null>(null)
  const [portfolioLoading, setPortfolioLoading] = useState(true)
  const [portfolioError, setPortfolioError] = useState<string | null>(null)

  const [refreshAvailable, setRefreshAvailable] = useState(false)
  const [refreshReason, setRefreshReason] = useState('')
  const [refreshing, setRefreshing] = useState(false)
  const [refreshError, setRefreshError] = useState<string | null>(null)

  const [expanded, setExpanded] = useState<Set<string>>(new Set())

  const fetchPortfolio = useCallback(async () => {
    setPortfolioLoading(true)
    setPortfolioError(null)
    try {
      const r = await fetch(`${API_BASE}/api/portfolio`)
      if (!r.ok) throw new Error(`HTTP ${r.status}`)
      setPortfolio((await r.json()) as PortfolioData)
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
        {portfolioLoading && (
          <p className="text-muted text-sm flex items-center gap-2">
            <LoaderCircle size={14} className="animate-spin text-muted" />
            Loading portfolio…
          </p>
        )}

        {portfolioError && !portfolioLoading && (
          <p className="text-negative text-sm">Failed to load portfolio: {portfolioError}</p>
        )}

        {!portfolioLoading && !portfolioError && portfolio && (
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

              <table className="w-full text-sm border-collapse">
                <thead>
                  <tr className="sticky top-0 z-20 bg-white dark:bg-neutral-900 border-b border-neutral-200 dark:border-neutral-700 text-left text-xs text-muted uppercase tracking-wider">
                    <th className="py-2 w-6 bg-white dark:bg-neutral-900"></th>
                    <th className="py-2 pr-4 bg-white dark:bg-neutral-900">Instrument</th>
                    <th className="py-2 pr-4 bg-white dark:bg-neutral-900">Class</th>
                    <th className="py-2 pr-4 text-right bg-white dark:bg-neutral-900">Qty</th>
                    <th className="py-2 pr-4 text-right bg-white dark:bg-neutral-900">Avg Cost</th>
                    <th className="py-2 pr-4 text-right bg-white dark:bg-neutral-900">Value (€)</th>
                    <th className="py-2 pr-2 text-center bg-white dark:bg-neutral-900">Basis</th>
                    <th className="py-2 pr-4 text-right bg-white dark:bg-neutral-900">Weight</th>
                    <th className="py-2 text-right bg-white dark:bg-neutral-900">YTD P&L</th>
                    <th className="py-2 pl-4 bg-white dark:bg-neutral-900"></th>
                  </tr>
                </thead>
                <tbody>
                  {positions.map((p) => {
                    const isExpanded = expanded.has(p.symbol)
                    const lots = p.lots ?? []
                    return (
                      <Fragment key={p.symbol}>
                        <tr className="border-b border-border-neutral/60 hover:bg-fg/5">
                          <td className="py-2 w-6">
                            <button
                              onClick={() => toggleExpand(p.symbol)}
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
                          <tr className="border-b border-border-neutral/60">
                            <td colSpan={10} className="py-3 px-4 bg-neutral-50 dark:bg-neutral-900/50">
                              <div
                                data-testid={`detail-${p.symbol}`}
                                className="flex flex-col md:flex-row gap-4 text-xs"
                              >
                                <div className="md:w-2/5 flex flex-col gap-1.5">
                                  <div className="text-muted">
                                    First bought:{' '}
                                    <span className="text-fg">{p.first_bought ?? '—'}</span>
                                  </div>
                                  <div className="text-muted">
                                    Unrealized P&L:{' '}
                                    {p.unrealized_pnl_base == null
                                      ? <span className="text-fg">— (cost basis)</span>
                                      : <span className={
                                          p.unrealized_pnl_base >= 0
                                            ? 'text-green-600 dark:text-green-400'
                                            : 'text-red-500 dark:text-red-400'
                                        }>
                                          {p.unrealized_pnl_base >= 0 ? '+' : ''}
                                          {p.unrealized_pnl_base.toLocaleString(undefined, { maximumFractionDigits: 2 })}
                                        </span>
                                    }
                                  </div>
                                  <div className="mt-1">
                                    {lots.length === 0
                                      ? <span className="text-muted">No lot detail available.</span>
                                      : lots.map((lot, i) => (
                                          <div key={i} className="text-muted">
                                            {lot.trade_dt} · {lot.quantity} @ {lot.price_native} {lot.currency}
                                          </div>
                                        ))
                                    }
                                  </div>
                                  <a
                                    href={tvHref(p.symbol, p.listing_exchange ?? null)}
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    className="mt-1 inline-flex items-center gap-1 text-accent hover:underline w-fit"
                                  >
                                    View on TradingView <ArrowUpRight className="w-3 h-3" />
                                  </a>
                                </div>
                                <div className="md:w-3/5 min-w-0">
                                  <Sparkline
                                    analystTicker={p.analyst_ticker}
                                    from={p.first_bought ?? null}
                                    buyPrices={(p.lots ?? []).map((l) => l.price_native)}
                                  />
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
            </div>
          )
        )}
      </div>
    </div>
  )
}
