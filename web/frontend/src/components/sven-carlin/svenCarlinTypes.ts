// Sven Carlin Research — TypeScript type definitions
// All optional fields are marked with ? — defensive against absent keys in API responses

export interface CoverageRow extends Record<string, unknown> {
  ticker: string
  stock?: string
  priceOrMktCap: number
  intrinsic10pct?: number
  ratio: number
  updated?: string
  lynchType?: string
  comment?: string
  mainRisk?: string
  strategy?: string
  wouldSvenBuy?: string
  ratingMay?: string
  ratingJul?: string
}

export interface CoverageResponse {
  items: CoverageRow[]
}

// ── Stocks ───────────────────────────────────────────────────────────────────

export interface StockSummary extends Record<string, unknown> {
  ticker: string
  name?: string
  exchange?: string
  country?: string
  sector?: string
  currency?: string
  lynchType?: string
  ratingCurrent?: string
}

export interface StocksResponse {
  items: StockSummary[]
  total?: number
}

export interface RatingHistoryEntry {
  date?: string
  rating?: string
  source?: string
}

export interface StockStory {
  what?: string
  why?: string
  catch?: string
}

export interface StockWriteup {
  frontmatter?: Record<string, unknown>
  body?: string
}

export interface StockDetail extends Record<string, unknown> {
  ticker: string
  name?: string
  exchange?: string
  country?: string
  sector?: string
  currency?: string
  lynchType?: string
  story?: StockStory
  ratingCurrent?: string
  ratingHistory?: RatingHistoryEntry[]
  priceAtAnalysis?: number
  keyStats?: Record<string, unknown>
  valuation?: Record<string, unknown>
  risks?: string[]
  verdictQuote?: string
  portfolioMembership?: string[]
  sources?: string[]
  writeup?: StockWriteup | null
}

// ── Portfolios ───────────────────────────────────────────────────────────────

export interface Portfolio extends Record<string, unknown> {
  id: string
  name?: string
  startDate?: string
  startingCapital?: number
  contributionRule?: string
  strategy?: string
  rules?: string[]
  performanceNote?: string
  snapshots?: unknown
  transactions?: unknown
}

export interface PortfoliosResponse {
  items: Portfolio[]
  total?: number
}

// ── Timeline ─────────────────────────────────────────────────────────────────

export interface TimelineEvent extends Record<string, unknown> {
  date: string
  type?: string
  ticker?: string | null
  title?: string
  summary?: string
  source?: string
  kind?: string
}

export interface TimelineResponse {
  items: TimelineEvent[]
  total?: number
}

// ── Philosophy ───────────────────────────────────────────────────────────────

export interface QuadrantPoint extends Record<string, unknown> {
  ticker?: string
  name?: string
  risk?: string | number
  reward?: string | number
}

export interface PhilosophyContent {
  portfolioComparison?: unknown
  rules?: string[]
  quotes?: string[]
  marketView2026?: string
  summary?: string
}

export interface QuadrantData {
  asOf?: string
  axes?: unknown
  points?: QuadrantPoint[]
  note?: string
}

export interface PhilosophyResponse {
  philosophy?: PhilosophyContent
  quadrant?: QuadrantData
  ftse_aim?: unknown
}
