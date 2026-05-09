import { BrowserRouter, Routes, Route } from 'react-router-dom'
import SetupPage from './pages/SetupPage'
import DashboardPage from './pages/DashboardPage'
import ReportViewerPage from './pages/ReportViewerPage'

export default function App() {
  return (
    <BrowserRouter
      future={{
        v7_startTransition: true,
        v7_relativeSplatPath: true,
      }}
    >
      <Routes>
        <Route path="/" element={<SetupPage />} />
        <Route path="/dashboard/:jobId" element={<DashboardPage />} />
        <Route path="/report/:ticker/:tradeDate" element={<ReportViewerPage />} />
      </Routes>
    </BrowserRouter>
  )
}
