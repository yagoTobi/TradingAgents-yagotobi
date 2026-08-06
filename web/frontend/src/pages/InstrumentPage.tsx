// InstrumentPage — dedicated page for a single portfolio holding.
// Route: /portfolio/instrument/:key  (no nav entry — reached from holdings rows only).
//
// States:  invalid-key → reject immediately
//          loading     → while portfolio data is fetched
//          not-found   → key valid but no matching position
//          loaded      → header + skeleton child panels (T24 populates panels)

import { Link, useParams } from 'react-router-dom'
import { AlertTriangle, ArrowLeft, Search } from 'lucide-react'
import { sanitizeInstrumentKey } from '../lib/sanitizeInstrumentKey'
import { usePortfolioData } from '../hooks/usePortfolioData'
import { InstrumentHeader } from '../components/instrument/InstrumentHeader'
import { InstrumentPriceChart } from '../components/instrument/InstrumentPriceChart'
import { InstrumentReturnWindows } from '../components/instrument/InstrumentReturnWindows'
import { InstrumentLots } from '../components/instrument/InstrumentLots'
import { InstrumentTransactions } from '../components/instrument/InstrumentTransactions'
import { InstrumentEvents } from '../components/instrument/InstrumentEvents'
import { InstrumentNotes } from '../components/instrument/InstrumentNotes'
import { PageContainer } from '../components/layout/PageContainer'

// ── Sub-state components ─────────────────────────────────────────────────────

function BackLink() {
  return (
    <div className="flex items-center gap-2 px-6 py-3 border-b border-border shrink-0">
      <Link
        to="/"
        className="flex items-center gap-1.5 text-sm text-muted hover:text-fg transition-colors"
      >
        <ArrowLeft className="w-4 h-4" />
        Portfolio
      </Link>
    </div>
  )
}

function LoadingState() {
  return (
    <div
      data-testid="instrument-loading"
      className="flex items-center justify-center h-full py-16"
    >
      <p role="status" aria-live="polite" className="text-sm text-muted">
        Loading instrument…
      </p>
    </div>
  )
}

function ErrorState({ message }: { readonly message: string }) {
  return (
    <div data-testid="instrument-error" className="flex items-center gap-2 px-6 py-4">
      <AlertTriangle className="w-4 h-4 text-negative shrink-0" />
      <p role="alert" className="text-sm text-negative">
        Failed to load instrument: {message}
      </p>
    </div>
  )
}

function InvalidKeyState({ rawKey }: { readonly rawKey: string }) {
  return (
    <div
      data-testid="instrument-invalid"
      className="flex flex-col items-center justify-center h-full py-16 text-center gap-3"
    >
      <AlertTriangle className="w-8 h-8 text-negative" />
      <p className="text-sm text-fg font-medium">Invalid instrument key</p>
      <p className="text-xs text-muted max-w-xs break-all">
        &ldquo;{rawKey}&rdquo; is not a valid instrument key.
      </p>
      <Link to="/" className="text-sm text-muted hover:text-fg underline">
        Back to portfolio
      </Link>
    </div>
  )
}

function NotFoundState({ instrumentKey }: { readonly instrumentKey: string }) {
  return (
    <div
      data-testid="instrument-not-found"
      className="flex flex-col items-center justify-center h-full py-16 text-center gap-3"
    >
      <Search className="w-8 h-8 text-muted" />
      <p className="text-sm text-fg font-medium">Instrument not found</p>
      <p className="text-xs text-muted max-w-xs break-all">
        No holding found for key &ldquo;{instrumentKey}&rdquo;.
      </p>
      <Link to="/" className="text-sm text-muted hover:text-fg underline">
        Back to portfolio
      </Link>
    </div>
  )
}

// ── Main page ────────────────────────────────────────────────────────────────

export default function InstrumentPage() {
  const { key: rawKey } = useParams<{ key: string }>()
  const instrumentKey = sanitizeInstrumentKey(rawKey)

  const { portfolio, portfolioLoading, portfolioError } = usePortfolioData()

  // 1. Invalid key — reject before any fetch result is needed
  if (!instrumentKey) {
    return <InvalidKeyState rawKey={rawKey ?? ''} />
  }

  // 2. Still loading and no cached data yet
  if (portfolioLoading && !portfolio) {
    return <LoadingState />
  }

  // 3. Fetch failed and no cached data
  if (portfolioError && !portfolio) {
    return <ErrorState message={portfolioError} />
  }

  // 4. Portfolio loaded — find the position
  const position = portfolio?.positions?.find(
    (p) => p.instrument_key === instrumentKey,
  ) ?? null

  // 5. Key valid but no matching position in the portfolio
  if (portfolio && !position) {
    return <NotFoundState instrumentKey={instrumentKey} />
  }

  // 6. Edge: portfolio not yet available (should not happen, but guard)
  if (!position) {
    return <LoadingState />
  }

  // 7. Loaded
  return (
    <div data-testid="instrument-page" className="flex flex-col h-full">
      <BackLink />
      <div className="flex-1 overflow-auto px-6 pb-6 pt-5 flex flex-col gap-6">
        <PageContainer className="flex flex-col gap-6">
          <InstrumentHeader position={position} />
          <InstrumentPriceChart position={position} />
          <InstrumentReturnWindows
            instrumentKey={instrumentKey}
            ticker={position.analyst_ticker}
            isin={position.isin}
          />
          <InstrumentLots position={position} />
          <InstrumentTransactions instrumentKey={instrumentKey} />
          <InstrumentEvents instrumentKey={instrumentKey} />
          <InstrumentNotes instrumentKey={instrumentKey} />
        </PageContainer>
      </div>
    </div>
  )
}
