/// <reference types="@testing-library/jest-dom" />
import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { ThemeProvider } from '../../context/ThemeContext'
import SetupPage from '../SetupPage'

beforeEach(() => {
  Object.defineProperty(window, 'matchMedia', {
    writable: true,
    value: (query: string) => ({
      matches: false, media: query, onchange: null,
      addListener: () => {}, removeListener: () => {},
      addEventListener: () => {}, removeEventListener: () => {},
      dispatchEvent: () => false,
    }),
  })
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
    ok: true,
    json: async () => ({
      providers: { bedrock: { configured: true, quick: [], deep: [] } },
    }),
  }))
})

afterEach(() => { vi.restoreAllMocks() })

function renderWithRoute(url: string) {
  return render(
    <ThemeProvider>
      <MemoryRouter initialEntries={[url]}>
        <Routes>
          <Route path="/tradingagents" element={<SetupPage />} />
        </Routes>
      </MemoryRouter>
    </ThemeProvider>
  )
}

describe('SetupPage ticker prefill', () => {
  it('pre-fills ticker field from ?ticker= query param', () => {
    renderWithRoute('/tradingagents?ticker=VWCE.DE')
    // The ticker input should have the pre-filled value
    const input = screen.getByPlaceholderText(/e\.g\. NVDA/i)
    expect(input).toHaveValue('VWCE.DE')
  })

  it('shows verify-ticker caveat when pre-filled', () => {
    renderWithRoute('/tradingagents?ticker=VWCE.DE')
    expect(screen.getByText(/verify this is the correct yahoo finance symbol/i)).toBeInTheDocument()
  })

  it('does not show caveat when no ticker param', () => {
    renderWithRoute('/tradingagents')
    expect(screen.queryByText(/verify this is the correct/i)).not.toBeInTheDocument()
  })
})
