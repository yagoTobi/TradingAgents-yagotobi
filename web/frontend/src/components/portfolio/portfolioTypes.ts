// Shared types for portfolio components — centralises interfaces that would
// otherwise be duplicated across PortfolioPage and its split sub-modules.

import type {
  AssetClassAllocation,
  CashCurrencyAmount as GeneratedCashCurrencyAmount,
  ClosedPosition as GeneratedClosedPosition,
  ClosedPositionsResponse,
  PortfolioCash,
  PortfolioLot,
  PortfolioPosition,
  PortfolioResponse,
  PortfolioSubcategoryBucket,
  PriceReturns as GeneratedPriceReturns,
  PriceReturnWindow as GeneratedPriceReturnWindow,
  PriceReturnWindows,
  SectorAllocation,
  SinceExit as GeneratedSinceExit,
  SubcategoryAllocation,
} from '../../generated/portfolio'

export type Lot = PortfolioLot
export type Position = PortfolioPosition
export type AllocSlice = AssetClassAllocation
export type SectorSlice = SectorAllocation
export type CashCurrencyAmount = GeneratedCashCurrencyAmount
export type CashSummary = PortfolioCash
export type SubcatSlice = SubcategoryAllocation
export type SubcatBucket = PortfolioSubcategoryBucket
export type PortfolioData = PortfolioResponse
export type PriceReturnWindow = GeneratedPriceReturnWindow
export type PriceReturns = GeneratedPriceReturns
export type SinceExit = GeneratedSinceExit
export type ClosedPosition = GeneratedClosedPosition
export type ClosedPositionsPayload = ClosedPositionsResponse

export interface PieSlice {
  name: string
  value: number
  color_hex?: string
  children?: PieSlice[]
}

export interface RefreshStatus {
  status: 'queued' | 'running' | 'done' | 'error'
  error?: string | null
}

export type SortKey =
  | 'instrument' | 'quantity' | 'avg_cost_base'
  | 'value' | 'weight_pct' | 'unrealized_pnl_base'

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
export type PriceReturnWindowKey = keyof PriceReturnWindows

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
  const fields: Record<string, (p: Position) => number | null | undefined> = {
    quantity: (p) => p.quantity, avg_cost_base: (p) => p.avg_cost_base,
    value: (p) => p.value, weight_pct: (p) => p.weight_pct,
    unrealized_pnl_base: (p) => p.unrealized_pnl_base,
  }
  const av = fields[key]?.(a)
  const bv = fields[key]?.(b)
  if (av == null && bv == null) return 0
  if (av == null) return 1
  if (bv == null) return -1
  return mul * (av - bv)
}

export function portfolioPositionKey(position: Position): string {
  return position.instrument_key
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
