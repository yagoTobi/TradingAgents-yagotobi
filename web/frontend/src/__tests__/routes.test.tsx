import { render, screen } from '@testing-library/react'
import { MemoryRouter, Routes, Route } from 'react-router-dom'
import { ThemeProvider } from '../context/ThemeContext'
import { RedirectDashboard, RedirectReport, RedirectSvenCarlin } from '../App'

beforeEach(() => {
  Object.defineProperty(window, 'matchMedia', {
    writable: true,
    value: (query: string) => ({
      matches: false,
      media: query,
      onchange: null,
      addListener: () => {},
      removeListener: () => {},
      addEventListener: () => {},
      removeEventListener: () => {},
      dispatchEvent: () => false,
    }),
  })
})

function renderAtPath(path: string) {
  return render(
    <ThemeProvider>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          {/* redirect routes */}
          <Route path="/dashboard/:jobId" element={<RedirectDashboard />} />
          <Route path="/report/:ticker/:tradeDate" element={<RedirectReport />} />
          <Route path="/digest/sven-carlin/*" element={<RedirectSvenCarlin />} />
          {/* targets */}
          <Route path="/tradingagents/dashboard/:jobId" element={<div data-testid="dashboard-page" />} />
          <Route path="/tradingagents/report/:ticker/:tradeDate" element={<div data-testid="report-page" />} />
          <Route path="/sven-carlin/research" element={<div data-testid="sven-research-page" />} />
          <Route path="/" element={<div data-testid="portfolio-page" />} />
        </Routes>
      </MemoryRouter>
    </ThemeProvider>
  )
}

describe('route redirects', () => {
  it('/dashboard/:jobId redirects to /tradingagents/dashboard/:jobId', () => {
    renderAtPath('/dashboard/abc123')
    expect(screen.getByTestId('dashboard-page')).toBeInTheDocument()
  })

  it('/report/:ticker/:tradeDate redirects to /tradingagents/report/:ticker/:tradeDate', () => {
    renderAtPath('/report/AAPL/2024-01-01')
    expect(screen.getByTestId('report-page')).toBeInTheDocument()
  })

  it('/digest/sven-carlin redirects to /sven-carlin/research', () => {
    renderAtPath('/digest/sven-carlin')
    expect(screen.getByTestId('sven-research-page')).toBeInTheDocument()
  })

  it('/digest/sven-carlin/research preserves the canonical child route', () => {
    renderAtPath('/digest/sven-carlin/research')
    expect(screen.getByTestId('sven-research-page')).toBeInTheDocument()
  })

  it('/ renders portfolio-page', () => {
    renderAtPath('/')
    expect(screen.getByTestId('portfolio-page')).toBeInTheDocument()
  })
})
