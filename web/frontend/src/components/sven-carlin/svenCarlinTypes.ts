// TypeScript interfaces for the Sven Carlin API fields consumed by the UI.
// Table row types extend Record<string, unknown> for the Astryx Table component.

export type SleeveSignal = 'eligible' | 'watch' | 'outside' | 'review'

export interface CoverageRow extends Record<string, unknown> {
  stock?: string | null
  ticker: string
  stockKey?: string | null
  sleeveSignal?: SleeveSignal
  priceOrMktCap: number | null
  intrinsic10pct: number | null
  ratio: number | null
  lynchType?: string | null
  comment?: string | null
  mainRisk?: string | null
  strategy?: string | null
  ratingJul?: string | null
  ratingAug?: string | null
}

export interface StockStory {
  what?: string | null
  why?: string | null
  catch?: string | null
}

export interface Risk {
  title: string
  plain?: string | null
}

export interface StockSummary extends Record<string, unknown> {
  detailKey?: string
  ticker: string
  name?: string | null
  exchange?: string | null
  country?: string | null
  sector?: string | null
  lynchType?: string | null
  ratingCurrent?: string | null
  story?: StockStory | null
  risks?: Risk[]
}

export interface RatingEntry {
  date: string
  rating: string
}

export interface StockKeyStats {
  pe?: number | null
  divYieldPct?: number | null
  marketCap?: string | null
  fcfYieldPct?: number | null
}

export interface Writeup {
  body: string
  frontmatter?: Record<string, unknown>
}

export interface StockDetail extends StockSummary {
  keyStats?: StockKeyStats | null
  ratingHistory?: RatingEntry[]
  verdictQuote?: string | null
  writeup?: Writeup | null
}

export interface PortfolioPosition {
  ticker: string
  name?: string | null
  valueEUR?: number | null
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
  ticker?: string | null
  title: string
  summary?: string | null
}

export interface QuadrantPoint {
  ticker: string
  name?: string | null
  stockKey?: string
  risk?: string | number | null
  reward?: string | number | null
  riskReason?: string | null
  rewardReason?: string | null
  rating?: string | null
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
    rules?: PhilosophyRule[]
    quotes?: PhilosophyQuote[]
    marketView2026?: string | null
  }
  quadrant: {
    asOf?: string | null
    points?: QuadrantPoint[]
  }
}
