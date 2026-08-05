import { BrowserRouter, Routes, Route, Navigate, useParams } from 'react-router-dom'
import AppShellLayout from './components/layout/AppShellLayout'
import PortfolioPage from './pages/PortfolioPage'
import InstrumentPage from './pages/InstrumentPage'
import DigestPage from './pages/DigestPage'
import SvenCarlinPage from './pages/SvenCarlinPage'
import SetupPage from './pages/SetupPage'
import DashboardPage from './pages/DashboardPage'
import ReportViewerPage from './pages/ReportViewerPage'

export function RedirectDashboard() {
  const { jobId } = useParams<{ jobId: string }>()
  return <Navigate to={`/tradingagents/dashboard/${jobId}`} replace />
}

export function RedirectReport() {
  const { ticker, tradeDate } = useParams<{ ticker: string; tradeDate: string }>()
  return <Navigate to={`/tradingagents/report/${ticker}/${tradeDate}`} replace />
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
          <Route path="/" element={<PortfolioPage />} />
          <Route path="/portfolio/instrument/:key" element={<InstrumentPage />} />

          {/* Analyst app — nested under /tradingagents */}
          <Route path="/tradingagents" element={<div className="h-full"><SetupPage /></div>} />
          <Route path="/tradingagents/dashboard/:jobId" element={<div className="h-full"><DashboardPage /></div>} />
          <Route path="/tradingagents/report/:ticker/:tradeDate" element={<div className="h-full"><ReportViewerPage /></div>} />

          {/* Digest */}
          <Route path="/digest" element={<DigestPage />} />
          <Route path="/digest/sven-carlin" element={<SvenCarlinPage />} />

          {/* Legacy redirects — keep for bookmarks + SPA fallback */}
          <Route path="/dashboard/:jobId" element={<RedirectDashboard />} />
          <Route path="/report/:ticker/:tradeDate" element={<RedirectReport />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
