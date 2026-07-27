/// <reference types="@testing-library/jest-dom" />
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { ThemeProvider } from '../../../context/ThemeContext'
import CockpitLayout from '../CockpitLayout'

beforeEach(() => {
  localStorage.clear()
  delete document.documentElement.dataset.theme
  delete document.documentElement.dataset.astryxTheme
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

// Mock Outlet
vi.mock('react-router-dom', async () => {
  const actual = await vi.importActual('react-router-dom')
  return { ...actual, Outlet: () => <div data-testid="outlet" /> }
})

function Wrapper({ children }: { children: React.ReactNode }) {
  return (
    <ThemeProvider>
      <MemoryRouter>{children}</MemoryRouter>
    </ThemeProvider>
  )
}

describe('CockpitLayout', () => {
  it('renders 3 nav links', () => {
    render(<CockpitLayout />, { wrapper: Wrapper })
    expect(screen.getByRole('link', { name: /portfolio/i })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /tradingagents/i })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /digest/i })).toBeInTheDocument()
  })

  it('renders theme toggle button', () => {
    render(<CockpitLayout />, { wrapper: Wrapper })
    expect(screen.getByRole('button', { name: /toggle theme/i })).toBeInTheDocument()
  })

  it('renders outlet', () => {
    render(<CockpitLayout />, { wrapper: Wrapper })
    expect(screen.getByTestId('outlet')).toBeInTheDocument()
  })
})
