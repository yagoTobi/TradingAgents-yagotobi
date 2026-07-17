/// <reference types="@testing-library/jest-dom" />
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { ThemeProvider } from '../../context/ThemeContext'
import PortfolioPage from '../PortfolioPage'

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

function Wrapper({ children }: { children: React.ReactNode }) {
  return (
    <ThemeProvider>
      <MemoryRouter>{children}</MemoryRouter>
    </ThemeProvider>
  )
}

describe('PortfolioPage', () => {
  it('renders Portfolio heading', () => {
    render(<PortfolioPage />, { wrapper: Wrapper })
    expect(screen.getByRole('heading', { name: /portfolio/i })).toBeInTheDocument()
  })
  it('renders CTA link to /tradingagents', () => {
    render(<PortfolioPage />, { wrapper: Wrapper })
    const link = screen.getByRole('link', { name: /run an analysis/i })
    expect(link).toBeInTheDocument()
    expect(link).toHaveAttribute('href', '/tradingagents')
  })
})
