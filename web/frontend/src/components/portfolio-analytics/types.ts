export interface AnalyticsPoint {
  date: string
  nav: number
}

export interface AttributionItem {
  label: string
  value: number
}

export interface MandateRule {
  rule_id: string
  rule_key: string
  label: string
  rule_type: 'allocation' | 'position' | 'portfolio'
  minimum_percent: number | null
  target_percent: number | null
  maximum_percent: number | null
  review_above_percent: number | null
  approval_above_percent: number | null
  mapped_subcategory_ids: number[]
  notes: string
  sort_order: number
}

export interface Mandate {
  mandate_id: string
  version_label: string
  status: 'draft' | 'active' | 'superseded'
  effective_from: string
  objective: string
  base_currency: string
  benchmark: string
  time_horizon: string
  liquidity_needs: string
  drawdown_tolerance: string
  exclusions: string[]
  notes: string
  rules: MandateRule[]
}

export interface PortfolioAnalytics {
  account_id: string
  base_currency: string
  generated_at: string
  clocks: {
    account_history_start: string
    active_program_start: string
    mandate_effective_from: string
  }
  performance: {
    available: boolean
    from_date?: string
    to_date?: string
    opening_nav?: number
    ending_nav?: number
    net_external_contributions?: number
    net_investment_result?: number
    twr?: number | null
    xirr?: number | null
    annualized_volatility?: number | null
    downside_volatility?: number | null
    max_drawdown?: number | null
    series: AnalyticsPoint[]
    daily_returns?: Array<{
      date: string
      return: number
      nav: number
      external_flow: number
    }>
    drawdowns?: Array<{
      date: string
      drawdown: number
    }>
  }
  attribution: AttributionItem[]
  risk: {
    top_positions: Array<{ symbol: string; value: number; weight: number }>
    position_count?: number
    largest_position_weight?: number
    top_5_weight: number
    top_10_weight?: number
    hhi: number
    effective_position_count?: number
    currency_proxy: Array<{ currency: string; value: number; weight: number }>
    currency_methodology: string
    return_statistics: Record<string, number | null>
  }
  mandate: Mandate
  mandate_compliance: {
    available: boolean
    as_of_date?: string
    mapping_coverage: number
    rules: Array<{
      rule_key: string
      label: string
      actual_percent: number | null
      minimum_percent: number | null
      target_percent: number | null
      maximum_percent: number | null
      review_above_percent: number | null
      approval_above_percent: number | null
      status: 'below' | 'within' | 'above' | 'unknown'
      detail: string | null
    }>
  }
  backcast: {
    available: boolean
    horizon_years: number
    methodology: string
    reason: string
  }
  data_quality: {
    latest_nav_date: string | null
    nav_observations: number
    cash_flow_rows: number
    official_period_rows: number
    issues: Array<{ code: string; severity: string; message: string }>
    recent_pulls: Array<Record<string, string | number | null>>
  }
}

export interface PortfolioBackcast {
  available: boolean
  decision_grade?: boolean
  target_coverage_met?: boolean
  coverage_grade?: 'target' | 'decision-grade' | 'non-decision-grade'
  account_id?: string
  horizon_years?: number
  holdings_as_of?: string
  from_date?: string
  to_date?: string
  total_return?: number
  annualized_return?: number | null
  annualized_volatility?: number | null
  downside_volatility?: number | null
  max_drawdown?: number | null
  peak_date?: string | null
  trough_date?: string | null
  recovery_date?: string | null
  recovery_days?: number | null
  recovered?: boolean
  coverage_weight?: number
  covered_weight?: number
  excluded_weight?: number
  cash_weight?: number
  modelled_weight?: number
  series: Array<{ date: string; value: number }>
  benchmarks?: Array<{
    mapping_key: string
    name: string
    role: 'primary' | 'diagnostic'
    ticker: string
    source: string
    price_currency: string
    series: Array<{ date: string; value: number }>
    total_return: number | null
    annualized_return: number | null
    annualized_volatility: number | null
    correlation: number | null
    beta: number | null
    excess_return: number | null
    tracking_error: number | null
    observations: number
    notes: string
  }>
  excluded?: Array<{
    symbol: string
    isin?: string | null
    attempted_ticker?: string | null
    currency: string
    weight: number
    failure_reason: string
  }>
  reason: string | null
  methodology?: string
  limitations?: string[]
  data_sources?: Array<{
    mapping_key: string
    ticker: string
    provider?: string
    series_type?: string
    identifier_method?: string
    source: string
    snapshot_version?: string | null
    from_date?: string | null
    to_date?: string | null
    row_count: number
    adjusted: boolean
    status: string
  }>
}
