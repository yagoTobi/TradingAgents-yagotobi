import { lazy, Suspense } from 'react'
import {
  BrowserRouter,
  Routes,
  Route,
  Navigate,
  useLocation,
  useParams,
} from 'react-router-dom'
import { Spinner } from '@astryxdesign/core/Spinner'
import AppShellLayout from './components/layout/AppShellLayout'

const PortfolioPage = lazy(() => import('./pages/PortfolioPage'))
const PortfolioAnalyticsPage = lazy(() => import('./pages/PortfolioAnalyticsPage'))
const InstrumentPage = lazy(() => import('./pages/InstrumentPage'))
const DigestPage = lazy(() => import('./pages/DigestPage'))
const SvenCarlinPage = lazy(() => import('./pages/SvenCarlinPage'))
const SuperinvestorPage = lazy(() => import('./pages/SuperinvestorPage'))
const SetupPage = lazy(() => import('./pages/SetupPage'))
const DashboardPage = lazy(() => import('./pages/DashboardPage'))
const ReportViewerPage = lazy(() => import('./pages/ReportViewerPage'))

function RouteFallback() {
  return (
    <div
      className="flex h-full min-h-48 items-center justify-center"
      role="status"
      aria-label="Loading page"
      data-testid="route-loading"
    >
      <Spinner />
    </div>
  )
}

function lazyRoute(children: React.ReactNode) {
  return (
    <Suspense fallback={<RouteFallback />}>
      {children}
    </Suspense>
  )
}

export function RedirectDashboard() {
  const { jobId } = useParams<{ jobId: string }>()
  return <Navigate to={`/tradingagents/dashboard/${jobId}`} replace />
}

export function RedirectReport() {
  const { ticker, tradeDate } = useParams<{ ticker: string; tradeDate: string }>()
  return <Navigate to={`/tradingagents/report/${ticker}/${tradeDate}`} replace />
}

export function RedirectSvenCarlin() {
  const { '*': suffix = '' } = useParams<{ '*': string }>()
  const { search } = useLocation()
  const destination = suffix || 'research'
  return <Navigate to={`/sven-carlin/${destination}${search}`} replace />
}

export default function App() {
  return (
    <BrowserRouter
      future={{
        v7_startTransition: true,
        v7_relativeSplatPath: true,
      }}
    >
      <Routes>
        <Route element={<AppShellLayout />}>
          {/* Portfolio — default landing + instrument detail */}
          <Route path="/" element={lazyRoute(<PortfolioPage />)} />
          <Route path="/portfolio/instrument/:key" element={lazyRoute(<InstrumentPage />)} />
          <Route path="/portfolio/analytics/*" element={lazyRoute(<PortfolioAnalyticsPage />)} />

          {/* Analyst app — nested under /tradingagents */}
          <Route path="/tradingagents" element={lazyRoute(<SetupPage />)} />
          <Route path="/tradingagents/dashboard/:jobId" element={lazyRoute(<DashboardPage />)} />
          <Route path="/tradingagents/report/run/:runId" element={lazyRoute(<ReportViewerPage />)} />
          <Route path="/tradingagents/report/:ticker/:tradeDate" element={lazyRoute(<ReportViewerPage />)} />

          {/* Digest */}
          <Route path="/digest" element={lazyRoute(<DigestPage />)} />
          <Route path="/digest/superinvestors" element={lazyRoute(<SuperinvestorPage />)} />

          {/* Sven Carlin research workspace */}
          <Route path="/sven-carlin" element={<Navigate to="/sven-carlin/research" replace />} />
          <Route path="/sven-carlin/*" element={lazyRoute(<SvenCarlinPage />)} />

          {/* Legacy redirects — keep for bookmarks + SPA fallback */}
          <Route path="/digest/sven-carlin/*" element={<RedirectSvenCarlin />} />
          <Route path="/dashboard/:jobId" element={<RedirectDashboard />} />
          <Route path="/report/:ticker/:tradeDate" element={<RedirectReport />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
