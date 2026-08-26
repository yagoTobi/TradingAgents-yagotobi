// GENERATED - DO NOT EDIT. Run: .venv/bin/python scripts/generate_portfolio_ts.py

export interface CashCurrencyAmount {
  currency: string
  amount: number
}

export interface PortfolioCash {
  by_currency: Array<CashCurrencyAmount>
  base_currency: string | null
  total_base: number
  basis: 'confident' | 'degraded'
  degraded_currencies: Array<string>
}

export interface PortfolioLot {
  trade_dt: string
  quantity: number
  price_native: number
  currency: string | null
}

export interface PortfolioSubcategory {
  id: number
  label: string
  color_hex: string
}

export interface PortfolioPosition {
  symbol: string
  asset_class: string
  currency: string | null
  listing_exchange: string | null
  quantity: number
  avg_cost_base: number
  value: number
  value_basis: 'market' | 'cost'
  weight_pct: number
  realized_pnl_ytd_base: number
  analyst_ticker: string
  ticker_unverified: boolean
  name: string
  sector: string
  unrealized_pnl_base: number | null
  first_bought: string | null
  lots: Array<PortfolioLot>
  isin: string | null
  instrument_key: string
  subcategory: PortfolioSubcategory
}

export interface AssetClassAllocation {
  asset_class: string
  value: number
  weight_pct: number
}

export interface SectorAllocation {
  sector: string
  value: number
  weight_pct: number
}

export interface SubcategoryAllocation {
  id: number
  label: string
  color_hex: string
  value: number
  weight_pct: number
}

export interface SinceExit {
  analyst_ticker: string | null
  ticker_unverified: boolean | null
  as_of: string | null
  exit_price: number | null
  current_price: number | null
  pct_change: number | null
}

export interface ClosedPosition {
  account_id: string
  con_id: number
  symbol: string
  name: string | null
  isin: string | null
  listing_exchange: string | null
  asset_class: string
  currency: string
  base_currency: string | null
  matching_rule: 'FIFO'
  view: 'management'
  episode_index: number
  quantity: number
  entry_date: string
  entry_avg_price_native: number
  entry_avg_price_base: number
  exit_date: string
  exit_avg_price_native: number
  exit_avg_price_base: number
  cost_basis_base: number
  proceeds_base: number
  fees_base: number
  realized_pnl_base: number
  holding_period_days: number
  since_exit: SinceExit | null
  subcategory: PortfolioSubcategory | null
}

export interface ClosedPositionsResponse {
  matching_rule: 'FIFO'
  view: 'management'
  closed_positions: Array<ClosedPosition>
  unmatched_count: number
  available: boolean
  reason: string | null
}

export interface PortfolioResponse {
  reconciled: boolean
  account_id: string | null
  as_of_date: string | null
  holdings_basis: 'broker' | 'ledger'
  nav_eur: number
  nav_basis: 'market' | 'cost' | 'mixed'
  nav_degraded: boolean
  cash: PortfolioCash | null
  positions: Array<PortfolioPosition>
  allocation_by_asset_class: Array<AssetClassAllocation>
  allocation_by_sector: Array<SectorAllocation>
  allocation_by_subcategory: Array<SubcategoryAllocation>
  closed_history: ClosedPositionsResponse
}

export interface PriceReturnWindow {
  pct: number
  start_date: string
  start_close: number
}

export interface PriceReturnWindows {
  '5d': PriceReturnWindow | null
  '2w': PriceReturnWindow | null
  '1m': PriceReturnWindow | null
  '3m': PriceReturnWindow | null
  '6m': PriceReturnWindow | null
  ytd: PriceReturnWindow | null
  '1y': PriceReturnWindow | null
  '3y': PriceReturnWindow | null
  '5y': PriceReturnWindow | null
}

export interface PriceReturns {
  ticker: string | null
  as_of: string | null
  latest_close: number | null
  windows: PriceReturnWindows
}

export interface PortfolioReturnInstrumentRequest {
  key: string
  ticker: string
  isin?: string | null
}

export interface PortfolioReturnsBatchRequest {
  instruments: Array<PortfolioReturnInstrumentRequest>
}

export interface PortfolioReturnItem {
  ticker: string | null
  as_of: string | null
  latest_close: number | null
  windows: PriceReturnWindows
  key: string
}

export interface PortfolioReturnsBatchResponse {
  items: Array<PortfolioReturnItem>
}

export interface PortfolioSubcategoryBucket {
  id: number
  label: string
  color_hex: string
  sort_order: number
  is_seed: number
  deletable: number
}

export interface PortfolioSubcategoriesResponse {
  subcategories: Array<PortfolioSubcategoryBucket>
}
