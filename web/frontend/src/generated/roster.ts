// GENERATED — DO NOT EDIT. Run: python scripts/generate_roster_ts.py
import type { ReportSectionKey } from '../types'

export const TEAM_ORDER = [
  'Analyst Team',
  'Research Team',
  'Trading Team',
  'Risk Management',
  'Portfolio Management',
]

export const ANALYST_AGENTS: Record<string, string> = {
  market: 'Market Analyst',
  social: 'Social Analyst',
  news: 'News Analyst',
  fundamentals: 'Fundamentals Analyst',
}

export const FIXED_TEAMS: Record<string, string[]> = {
  'Research Team': ['Bull Researcher', 'Bear Researcher', 'Research Manager'],
  'Trading Team': ['Trader'],
  'Risk Management': ['Aggressive Analyst', 'Neutral Analyst', 'Conservative Analyst'],
  'Portfolio Management': ['Portfolio Manager'],
}

export const SECTION_TITLES: Record<ReportSectionKey, string> = {
  market_report: 'Market Analysis',
  sentiment_report: 'Social Sentiment',
  news_report: 'News Analysis',
  fundamentals_report: 'Fundamentals Analysis',
  investment_plan: 'Research Team Decision',
  trader_investment_plan: 'Trading Team Plan',
  final_trade_decision: 'Portfolio Manager Decision',
}
