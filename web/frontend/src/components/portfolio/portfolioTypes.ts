// Shared types for portfolio components — centralises interfaces that would
// otherwise be duplicated across PortfolioPage and its split sub-modules.

export interface Lot {
  trade_dt: string
  quantity: number
  price_native: number
  currency: string
}

export interface Position {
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

export interface AllocSlice {
  asset_class: string
  value: number
  weight_pct: number
}

export interface SectorSlice {
  sector: string
  value: number
  weight_pct: number
}

export interface PieSlice {
  name: string
  value: number
  color_hex?: string
}

export interface CashCurrencyAmount {
  currency: string
  amount: number
}

export interface CashSummary {
  by_currency: CashCurrencyAmount[]
  base_currency: string | null
  total_base: number
  basis: 'confident' | 'degraded'
  degraded_currencies: string[]
}

export interface SubcatSlice {
  id: number
  label: string
  color_hex: string
  value: number
  weight_pct: number
}

export interface SubcatBucket {
  id: number
  label: string
  color_hex: string
  sort_order: number
  is_seed: number
  deletable: number
}

export interface PortfolioData {
  reconciled?: boolean
  account_id?: string | null
  as_of_date?: string
  nav_eur?: number
  nav_basis?: string
  nav_degraded?: boolean
  cash?: CashSummary | null
  positions?: Position[]
  allocation_by_asset_class?: AllocSlice[]
  allocation_by_sector?: SectorSlice[]
  allocation_by_subcategory?: SubcatSlice[]
}

export interface RefreshStatus {
  status: 'queued' | 'running' | 'done' | 'error'
  error?: string | null
}

export type SortKey =
  | 'instrument' | 'asset_class' | 'quantity' | 'avg_cost_base'
  | 'value' | 'weight_pct' | 'realized_pnl_ytd_base'

export type SortDir = 'asc' | 'desc'

export interface SortState {
  key: SortKey
  dir: SortDir
}

export interface LotGroup {
  date: string
  quantity: number
  avgPrice: number
  currency: string
}

export interface HistPoint {
  date: string
  close: number
}

// Instrument PRICE returns (5D..5Y) — distinct from the user's lot-adjusted P&L
// (Position.realized_pnl_ytd_base / unrealized_pnl_base); do not conflate them.
export type PriceReturnWindowKey =
  | '5d' | '2w' | '1m' | '3m' | '6m' | '1y' | '3y' | '5y'

export interface PriceReturnWindow {
  pct: number // trailing return over the window, in PERCENT (1.23 = +1.23%)
  start_date: string
  start_close: number
}

export interface PriceReturns {
  ticker?: string | null
  as_of: string | null
  latest_close: number | null
  // null when the window's start date precedes the earliest available price.
  windows: Record<PriceReturnWindowKey, PriceReturnWindow | null>
}

export interface GroupedSection {
  subcat: { id: number; label: string; color_hex: string }
  rows: Position[]
}

export function relativeTime(iso: string): string {
  const ms = Date.now() - new Date(iso).getTime()
  const mins = Math.floor(ms / 60_000)
  if (mins < 1) return 'just now'
  if (mins < 60) return `${mins} min ago`
  const hrs = Math.floor(mins / 60)
  if (hrs < 24) return `${hrs} hr ago`
  return `${Math.floor(hrs / 24)} d ago`
}

// Appends a Cash slice so the pie (which normalizes locally) sums to 100% with
// cash; backend allocation arrays are untouched. cashTotal <= 0 is left off — a
// degraded-to-zero base has no meaningful arc (native chips carry the figure).
export function allocationWithCash(
  baseSlices: PieSlice[],
  cashTotal: number | null | undefined,
): PieSlice[] {
  if (cashTotal == null || cashTotal <= 0) return baseSlices
  return [...baseSlices, { name: 'Cash', value: cashTotal }]
}

export function compareBy(a: Position, b: Position, { key, dir }: SortState): number {
  const mul = dir === 'asc' ? 1 : -1
  if (key === 'instrument') return mul * (a.name ?? a.symbol).localeCompare(b.name ?? b.symbol, undefined, { sensitivity: 'base' })
  if (key === 'asset_class') return mul * a.asset_class.localeCompare(b.asset_class, undefined, { sensitivity: 'base' })
  const fields: Record<string, (p: Position) => number | null | undefined> = {
    quantity: (p) => p.quantity, avg_cost_base: (p) => p.avg_cost_base,
    value: (p) => p.value, weight_pct: (p) => p.weight_pct,
    realized_pnl_ytd_base: (p) => p.realized_pnl_ytd_base,
  }
  const av = fields[key]?.(a)
  const bv = fields[key]?.(b)
  if (av == null && bv == null) return 0
  if (av == null) return 1
  if (bv == null) return -1
  return mul * (av - bv)
}

export interface InstrumentTrade {
  trade_dt: string
  buy_sell: string
  quantity_signed: number
  trade_price: number
  currency: string
  proceeds: number
  ib_commission: number
}

export interface InstrumentCorporateAction {
  ex_date: string
  action_type: string
  description?: string | null
  quantity_delta?: number | null
  cash_delta?: number | null
  currency?: string | null
}

export interface InstrumentTransactionHistory {
  instrument_key: string
  trades: InstrumentTrade[]
  corporate_actions: InstrumentCorporateAction[]
}
