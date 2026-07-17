/// <reference types="@testing-library/jest-dom" />
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { ThemeProvider } from '../../context/ThemeContext'
import DigestPage from '../DigestPage'

// Mock matchMedia for jsdom
beforeEach(() => {
  Object.defineProperty(window, 'matchMedia', {
    writable: true,
    value: vi.fn().mockImplementation((query: string) => ({
      matches: false,
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })),
  })
})

function Wrapper({ children }: { children: React.ReactNode }) {
  return (
    <ThemeProvider>
      <MemoryRouter>{children}</MemoryRouter>
    </ThemeProvider>
  )
}

describe('DigestPage', () => {
  it('renders Digest heading', () => {
    render(<DigestPage />, { wrapper: Wrapper })
    expect(screen.getByRole('heading', { name: /analyst digest/i })).toBeInTheDocument()
  })
  it('renders coming soon message', () => {
    render(<DigestPage />, { wrapper: Wrapper })
    expect(screen.getByText(/m3.m4/i)).toBeInTheDocument()
  })
})
