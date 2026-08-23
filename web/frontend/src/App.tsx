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

function LazyRoute({ children }: { children: React.ReactNode }) {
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
          <Route path="/" element={<LazyRoute><PortfolioPage /></LazyRoute>} />
          <Route path="/portfolio/instrument/:key" element={<LazyRoute><InstrumentPage /></LazyRoute>} />

          {/* Analyst app — nested under /tradingagents */}
          <Route path="/tradingagents" element={<LazyRoute><div className="h-full"><SetupPage /></div></LazyRoute>} />
          <Route path="/tradingagents/dashboard/:jobId" element={<LazyRoute><div className="h-full"><DashboardPage /></div></LazyRoute>} />
          <Route path="/tradingagents/report/run/:runId" element={<LazyRoute><div className="h-full"><ReportViewerPage /></div></LazyRoute>} />
          <Route path="/tradingagents/report/:ticker/:tradeDate" element={<LazyRoute><div className="h-full"><ReportViewerPage /></div></LazyRoute>} />

          {/* Digest */}
          <Route path="/digest" element={<LazyRoute><DigestPage /></LazyRoute>} />
          <Route path="/digest/superinvestors" element={<LazyRoute><SuperinvestorPage /></LazyRoute>} />

          {/* Sven Carlin research workspace */}
          <Route path="/sven-carlin" element={<Navigate to="/sven-carlin/research" replace />} />
          <Route path="/sven-carlin/*" element={<LazyRoute><SvenCarlinPage /></LazyRoute>} />

          {/* Legacy redirects — keep for bookmarks + SPA fallback */}
          <Route path="/digest/sven-carlin/*" element={<RedirectSvenCarlin />} />
          <Route path="/dashboard/:jobId" element={<RedirectDashboard />} />
          <Route path="/report/:ticker/:tradeDate" element={<RedirectReport />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
