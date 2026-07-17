import { useState, useEffect, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { BarChart2, RefreshCw, AlertTriangle } from 'lucide-react'
import { PieChart, Pie, Cell, Tooltip, ResponsiveContainer, Legend } from 'recharts'

const API_BASE = import.meta.env.VITE_API_BASE ?? ''

interface Position {
  symbol: string
  asset_class: string
  quantity: number
  avg_cost_base: number
  value: number
  value_basis: string   // "market" | "cost"
  weight_pct: number
  realized_pnl_ytd_base: number
  analyst_ticker: string
  ticker_unverified: boolean
}

interface AllocSlice {
  asset_class: string
  value: number
  weight_pct: number
}

interface PortfolioData {
  reconciled?: boolean
  account_id?: string | null
  as_of_date?: string
  nav_eur?: number
  nav_basis?: string
  positions?: Position[]
  allocation_by_asset_class?: AllocSlice[]
}

interface RefreshStatus {
  status: 'queued' | 'running' | 'done' | 'error'
  error?: string | null
}

// Explicit hex colours for SVG fills — CSS variables do not work inside SVG paint.
// Sourced from the design token palette in src/index.css.
const PIE_COLORS = [
  '#3b82f6',  // blue  — matches --color-accent light
  '#10b981',  // green
  '#f59e0b',  // amber
  '#8b5cf6',  // purple
  '#ef4444',  // red
  '#06b6d4',  // cyan
]

function AllocationPie({ data }: { data: AllocSlice[] }) {
  if (!data || data.length === 0) return null

  // Single-slice guard: recharts renders a full circle but no arcs for 1 slice.
  // paddingAngle is forced to 0 in the single-slice case to avoid a rendering glitch.
  const pieData = data.map((d) => ({ name: d.asset_class, value: d.value }))

  return (
    <div className="mb-6">
      <h2 className="text-xs text-muted uppercase tracking-wider mb-2">Allocation</h2>
      <ResponsiveContainer width="100%" height={220}>
        <PieChart>
          <Pie
            data={pieData}
            cx="50%"
            cy="50%"
            innerRadius={55}
            outerRadius={90}
            dataKey="value"
            paddingAngle={pieData.length > 1 ? 2 : 0}
          >
            {pieData.map((_, index) => (
              <Cell
                key={`cell-${index}`}
                fill={PIE_COLORS[index % PIE_COLORS.length]}
              />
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
  if (mins < 1) return 'just now'
  if (mins < 60) return `${mins} min ago`
  const hrs = Math.floor(mins / 60)
  if (hrs < 24) return `${hrs} hr ago`
  return `${Math.floor(hrs / 24)} d ago`
}

const POLL_INTERVAL_MS = 2000

export default function PortfolioPage() {
  const navigate = useNavigate()
  const [portfolio, setPortfolio] = useState<PortfolioData | null>(null)
  const [portfolioLoading, setPortfolioLoading] = useState(true)
  const [portfolioError, setPortfolioError] = useState<string | null>(null)

  const [refreshAvailable, setRefreshAvailable] = useState(false)
  const [refreshReason, setRefreshReason] = useState('')
  const [refreshing, setRefreshing] = useState(false)
  const [refreshError, setRefreshError] = useState<string | null>(null)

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
        if (j.status === 'done') {
          await fetchPortfolio()
          return
        }
        if (j.status === 'error') {
          throw new Error(j.error ?? 'Refresh failed')
        }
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

  const asOf = portfolio?.as_of_date
  const positions = portfolio?.positions ?? []

  return (
    <div data-testid="portfolio-page" className="flex flex-col h-full">
      {/* ── Header ── */}
      <div className="flex items-center justify-between px-6 py-4 border-b border-neutral-200 dark:border-neutral-700">
        <div className="flex items-center gap-3">
          <BarChart2 className="w-5 h-5 text-accent" />
          <h1 className="text-lg font-semibold text-fg">Portfolio</h1>
          {asOf && (
            <span className="text-xs text-muted">Last pulled: {relativeTime(asOf)}</span>
          )}
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={handleRefresh}
            disabled={!refreshAvailable || refreshing}
            title={!refreshAvailable ? refreshReason || 'IBKR Flex not configured' : undefined}
            className="inline-flex items-center gap-2 px-3 py-1.5 text-sm rounded border border-neutral-300 dark:border-neutral-600 text-fg hover:border-accent hover:text-accent disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? 'animate-spin' : ''}`} />
            {refreshing ? 'Refreshing…' : 'Refresh from IBKR'}
          </button>
        </div>
      </div>

      {/* ── Summary bar (NAV, basis, date, count, reconciled badge) ── */}
      {portfolio && positions.length > 0 && (
        <div className="flex items-center gap-4 px-6 py-3 border-b border-neutral-200 dark:border-neutral-700 text-sm">
          <span className="text-fg font-semibold">
            €{portfolio.nav_eur?.toLocaleString(undefined, { maximumFractionDigits: 0 })}
          </span>
          <span className="text-muted capitalize">{portfolio.nav_basis}</span>
          {portfolio.as_of_date && (
            <span className="text-muted">as of {portfolio.as_of_date}</span>
          )}
          <span className="text-muted">
            {positions.length} position{positions.length !== 1 ? 's' : ''}
          </span>
          {portfolio.reconciled && (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-medium bg-green-100 dark:bg-green-900/40 text-green-700 dark:text-green-400 border border-green-200 dark:border-green-800">
              Reconciled ✓
            </span>
          )}
        </div>
      )}

      {refreshError && (
        <div className="mx-6 mt-3 px-3 py-2 bg-red-50 dark:bg-red-950 border border-red-200 dark:border-red-800 text-red-600 dark:text-red-400 text-sm rounded">
          Refresh failed: {refreshError}
        </div>
      )}

      {/* ── Body ── */}
      <div className="flex-1 overflow-auto px-6 py-4">
        {portfolioLoading && <p className="text-muted text-sm">Loading portfolio…</p>}

        {portfolioError && !portfolioLoading && (
          <p className="text-red-500 text-sm">Failed to load portfolio: {portfolioError}</p>
        )}

        {!portfolioLoading && !portfolioError && portfolio && (
          positions.length === 0 ? (
            <div className="flex flex-col items-center justify-center h-full text-center py-16">
              <BarChart2 className="w-8 h-8 text-neutral-400 mb-4" />
              <p className="text-muted text-sm">
                No positions found. Run a Flex pull to populate your portfolio.
              </p>
            </div>
          ) : (
            <div>
              {/* Pie chart — only when allocation data is present */}
              {portfolio.allocation_by_asset_class && portfolio.allocation_by_asset_class.length > 0 && (
                <AllocationPie data={portfolio.allocation_by_asset_class} />
              )}

              {!portfolio.reconciled && (
                <div className="mb-4 flex items-center gap-2 px-3 py-2 bg-yellow-50 dark:bg-yellow-950 border border-yellow-300 dark:border-yellow-700 text-yellow-700 dark:text-yellow-400 text-sm rounded">
                  <AlertTriangle className="w-4 h-4 shrink-0" />
                  <span>Positions shown may be unreconciled as of {portfolio.as_of_date}</span>
                </div>
              )}
              <table className="w-full text-sm border-collapse">
                <thead>
                  <tr className="border-b border-neutral-200 dark:border-neutral-700 text-left text-xs text-muted uppercase tracking-wider">
                    <th className="py-2 pr-4">Symbol</th>
                    <th className="py-2 pr-4">Class</th>
                    <th className="py-2 pr-4 text-right">Qty</th>
                    <th className="py-2 pr-4 text-right">Avg Cost</th>
                    <th className="py-2 pr-4 text-right">Value (€)</th>
                    <th className="py-2 pr-2 text-center">Basis</th>
                    <th className="py-2 pr-4 text-right">Weight</th>
                    <th className="py-2 text-right">YTD P&L</th>
                    <th className="py-2 pl-4"></th>
                  </tr>
                </thead>
                <tbody>
                  {positions.map((p) => (
                    <tr
                      key={p.symbol}
                      className="border-b border-neutral-100 dark:border-neutral-800 hover:bg-neutral-50 dark:hover:bg-neutral-800/50"
                    >
                      <td className="py-2 pr-4 font-medium text-fg">{p.symbol}</td>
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
                              ? 'bg-blue-100 dark:bg-blue-900/40 text-blue-700 dark:text-blue-400'
                              : 'bg-neutral-100 dark:bg-neutral-800 text-muted'
                          }`}
                        >
                          {p.value_basis === 'market' ? 'M' : 'C'}
                        </span>
                      </td>
                      <td className="py-2 pr-4 text-right text-fg">
                        {p.weight_pct?.toFixed(1)}%
                      </td>
                      <td
                        className={`py-2 text-right text-sm ${
                          p.realized_pnl_ytd_base >= 0
                            ? 'text-green-600 dark:text-green-400'
                            : 'text-red-500 dark:text-red-400'
                        }`}
                      >
                        {p.realized_pnl_ytd_base >= 0 ? '+' : ''}
                        {p.realized_pnl_ytd_base?.toLocaleString(undefined, {
                          maximumFractionDigits: 0,
                        })}
                      </td>
                      <td className="py-2 pl-4">
                        <button
                          onClick={() => navigate(`/tradingagents?ticker=${encodeURIComponent(p.analyst_ticker)}`)}
                          title={p.ticker_unverified ? `Unverified ticker: ${p.analyst_ticker} — please verify before running` : undefined}
                          className="inline-flex items-center gap-1 px-2 py-1 text-xs rounded border border-neutral-300 dark:border-neutral-600 text-muted hover:border-accent hover:text-accent transition-colors whitespace-nowrap"
                        >
                          Analyse →
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )
        )}
      </div>
    </div>
  )
}
