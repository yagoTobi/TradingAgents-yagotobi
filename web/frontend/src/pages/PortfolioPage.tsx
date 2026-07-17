import { Link } from 'react-router-dom'
import { BarChart2 } from 'lucide-react'

export default function PortfolioPage() {
  return (
    <div
      data-testid="portfolio-page"
      className="flex flex-col items-center justify-center h-full text-center px-6"
    >
      <div className="max-w-md">
        <div className="w-16 h-16 mx-auto mb-6 rounded-2xl bg-neutral-100 dark:bg-neutral-800 flex items-center justify-center">
          <BarChart2 className="w-8 h-8 text-neutral-400" />
        </div>
        <h1 className="text-2xl font-semibold text-fg mb-2">
          Portfolio
        </h1>
        <p className="text-muted text-sm mb-6">
          Portfolio view arrives in M2. Track your positions, performance, and allocation across all your assets.
        </p>
        <Link
          to="/tradingagents"
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-accent text-white text-sm font-medium hover:opacity-90 transition-opacity"
        >
          Run an analysis →
        </Link>
      </div>
    </div>
  )
}
