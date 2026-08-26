import type { ReactElement, ReactNode } from 'react'
import {
  render,
  type RenderOptions,
  type RenderResult,
} from '@testing-library/react'
import {
  MemoryRouter,
} from 'react-router-dom'
import { ThemeProvider } from '../context/ThemeContext'

interface ProviderProps {
  children: ReactNode
  initialEntries?: string[]
}

export function TestProviders({
  children,
  initialEntries = ['/'],
}: ProviderProps) {
  return (
    <ThemeProvider>
      <MemoryRouter initialEntries={initialEntries}>{children}</MemoryRouter>
    </ThemeProvider>
  )
}

export interface RenderWithProvidersOptions
  extends Omit<RenderOptions, 'wrapper'> {
  initialEntries?: string[]
}

export function renderWithProviders(
  ui: ReactElement,
  {
    initialEntries,
    ...renderOptions
  }: RenderWithProvidersOptions = {},
): RenderResult {
  return render(ui, {
    wrapper: ({ children }) => (
      <TestProviders initialEntries={initialEntries}>{children}</TestProviders>
    ),
    ...renderOptions,
  })
}
