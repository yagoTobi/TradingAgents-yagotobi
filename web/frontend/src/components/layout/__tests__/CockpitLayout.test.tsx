/// <reference types="@testing-library/jest-dom" />
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { ThemeProvider } from '../../../context/ThemeContext'
import AppShellLayout from '../AppShellLayout'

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

function Wrapper({ children, initialEntry = '/' }: { children: React.ReactNode; initialEntry?: string }) {
  return (
    <ThemeProvider>
      <MemoryRouter initialEntries={[initialEntry]}>{children}</MemoryRouter>
    </ThemeProvider>
  )
}

describe('AppShellLayout', () => {
  it('renders 3 nav links and marks the current route active', () => {
    expect.assertions(4)
    render(<AppShellLayout />, {
      wrapper: ({ children }) => <Wrapper initialEntry="/digest">{children}</Wrapper>,
    })

    expect(screen.getByRole('link', { name: /portfolio/i })).toBeInTheDocument()
    expect(screen.getAllByRole('link', { name: /^tradingagents$/i }).some((link) => link.getAttribute('href') === '/tradingagents')).toBe(true)
    expect(screen.getByRole('link', { name: /analyst digest/i })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /analyst digest/i, current: 'page' })).toBeInTheDocument()
  })

  it('links Sven Carlin to its canonical research route and marks deep links active', () => {
    render(<AppShellLayout />, {
      wrapper: ({ children }) => (
        <Wrapper initialEntry="/sven-carlin/research/FLOW">{children}</Wrapper>
      ),
    })

    const svenLink = screen.getByRole('link', { name: /sven carlin research/i })
    expect(svenLink).toHaveAttribute('href', '/sven-carlin/research')
    expect(svenLink).toHaveAttribute('aria-current', 'page')
    expect(screen.getByRole('link', { name: /analyst digest/i })).toHaveAttribute(
      'aria-current',
      'page',
    )
  })

  it('renders theme toggle button', () => {
    render(<AppShellLayout />, { wrapper: Wrapper })
    expect(screen.getByRole('button', { name: /toggle theme/i })).toBeInTheDocument()
  })

  it('renders outlet', () => {
    render(<AppShellLayout />, { wrapper: Wrapper })
    expect(screen.getByTestId('outlet')).toBeInTheDocument()
  })

  it('clips overflow at the fill-height app shell boundary', () => {
    render(<AppShellLayout />, { wrapper: Wrapper })
    expect(screen.getByTestId('app-shell')).toHaveStyle({ overflow: 'hidden' })
  })
})
