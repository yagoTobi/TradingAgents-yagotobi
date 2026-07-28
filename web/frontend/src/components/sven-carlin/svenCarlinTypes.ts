// TypeScript interfaces for Sven Carlin Research API responses.
// Interfaces used as Table row types extend Record<string, unknown>
// as required by the Astryx Table component.

export interface CoverageRow extends Record<string, unknown> {
  stock?: string | null
  ticker: string
  priceOrMktCap: number | null
  intrinsic10pct: number | null
  ratio: number | null
  updated?: string | null
  lynchType?: string | null
  comment?: string | null
  mainRisk?: string | null
  strategy?: string | null
  wouldSvenBuy?: string | null
  ratingMay?: string | null
  ratingJul?: string | null
}

export interface StockSummary extends Record<string, unknown> {
  ticker: string
  name?: string | null
  exchange?: string | null
  country?: string | null
  sector?: string | null
  currency?: string | null
  lynchType?: string | null
  ratingCurrent?: string | null
}

export interface RatingEntry {
  date: string
  rating: string
  source?: string | null
}

export interface StockStory {
  what?: string | null
  why?: string | null
  catch?: string | null
}

export interface ValuationScenario {
  label: string
  probability?: number | null
  presentValue?: number | null
  narrative?: string | null
}

export interface Valuation {
  metric?: string | null
  startValue?: number | null
  discountRatePct?: number | null
  scenarios?: ValuationScenario[]
  intrinsicValue?: number | null
  ratio?: number | null
  buyBelowPrice?: number | null
}

export interface Risk {
  title: string
  plain?: string | null
}

export interface PortfolioMembership {
  portfolio: string
  weightPct?: number | null
  status?: string | null
}

export interface Writeup {
  frontmatter: Record<string, unknown>
  body: string
}

export interface StockDetail extends StockSummary {
  story?: StockStory | null
  ratingHistory?: RatingEntry[]
  priceAtAnalysis?: { value: number; date?: string } | null
  keyStats?: Record<string, unknown> | null
  valuation?: Valuation | null
  risks?: Risk[]
  verdictQuote?: string | null
  portfolioMembership?: PortfolioMembership[]
  sources?: unknown[]
  writeup?: Writeup | null
}

export interface PortfolioPosition {
  ticker: string
  name?: string | null
  qty?: number | null
  localPrice?: number | null
  valueEUR?: number | null
  weightPct?: number | null
}

export interface PortfolioSnapshot {
  date: string
  totalValueEUR?: number | null
  positions?: PortfolioPosition[]
  cashEUR?: number | null
  cashWeightPct?: number | null
}

export interface PortfolioTransaction {
  date: string
  action: string
  ticker?: string | null
  name?: string | null
  qty?: number | null
  price?: string | null
  note?: string | null
}

export interface Portfolio {
  id: string
  name: string
  startDate?: string | null
  startingCapital?: string | null
  contributionRule?: string | null
  strategy?: string | null
  rules?: string[]
  performanceNote?: string | null
  snapshots?: PortfolioSnapshot[]
  transactions?: PortfolioTransaction[]
}

export interface TimelineEvent {
  date: string
  type?: string | null
  ticker?: string | null
  title: string
  summary?: string | null
  source?: string | null
  kind?: string | null
}

export interface QuadrantPoint {
  ticker: string
  name?: string | null
  risk?: string | number | null
  reward?: string | number | null
}

export interface PhilosophyRule {
  portfolio?: string
  rule: string
}

export interface PhilosophyQuote {
  text: string
  source?: string | null
  topic?: string | null
}

export interface PhilosophyData {
  philosophy: {
    portfolioComparison?: unknown[]
    rules?: PhilosophyRule[]
    quotes?: PhilosophyQuote[]
    marketView2026?: string | null
    [key: string]: unknown
  }
  quadrant: {
    asOf?: string | null
    axes?: unknown
    points?: QuadrantPoint[]
    note?: string | null
    [key: string]: unknown
  }
  ftse_aim: unknown
}
