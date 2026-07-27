import { render, act } from '@testing-library/react'
import { ThemeProvider, useTheme } from '../ThemeContext'
import '../../index.css'

// Helper component to expose hook values
function ThemeConsumer({ onRender }: { onRender: (val: ReturnType<typeof useTheme>) => void }) {
  const ctx = useTheme()
  onRender(ctx)
  return null
}

function mockMatchMedia(prefersDark: boolean) {
  Object.defineProperty(window, 'matchMedia', {
    writable: true,
    value: (query: string) => ({
      matches: query === '(prefers-color-scheme: dark)' ? prefersDark : false,
      media: query,
      onchange: null,
      addListener: () => {},
      removeListener: () => {},
      addEventListener: () => {},
      removeEventListener: () => {},
      dispatchEvent: () => false,
    }),
  })
}

function expectDarkModeActive(expected: boolean) {
  const isActive = document.documentElement.classList.contains('dark')
  if (expected) {
    expect(isActive).toBe(true)
    return
  }
  expect(isActive).toBe(false)
}

beforeEach(() => {
  localStorage.clear()
  document.documentElement.classList.remove('dark')
  mockMatchMedia(false)
})

describe('ThemeProvider', () => {
  it('setTheme("dark") adds .dark class to documentElement', () => {
    let ctx!: ReturnType<typeof useTheme>
    render(
      <ThemeProvider>
        <ThemeConsumer onRender={(c) => { ctx = c }} />
      </ThemeProvider>
    )
    act(() => { ctx.setTheme('dark') })
    expectDarkModeActive(true)
  })

  it('setTheme("light") removes .dark class', () => {
    document.documentElement.classList.add('dark')
    let ctx!: ReturnType<typeof useTheme>
    render(
      <ThemeProvider>
        <ThemeConsumer onRender={(c) => { ctx = c }} />
      </ThemeProvider>
    )
    act(() => { ctx.setTheme('light') })
    expectDarkModeActive(false)
  })

  it('setTheme("dark") persists to localStorage', () => {
    let ctx!: ReturnType<typeof useTheme>
    render(
      <ThemeProvider>
        <ThemeConsumer onRender={(c) => { ctx = c }} />
      </ThemeProvider>
    )
    act(() => { ctx.setTheme('dark') })
    expect(localStorage.getItem('theme')).toBe('dark')
  })

  it('system preference dark → effectiveTheme is dark', () => {
    mockMatchMedia(true)
    let ctx!: ReturnType<typeof useTheme>
    render(
      <ThemeProvider>
        <ThemeConsumer onRender={(c) => { ctx = c }} />
      </ThemeProvider>
    )
    expect(ctx.effectiveTheme).toBe('dark')
  })

  it('resolves Tailwind v4 CSS custom properties in jsdom', () => {
    const rootStyles = getComputedStyle(document.documentElement)
    const loadedCss = Array.from(document.querySelectorAll('style'))
      .map((style) => style.textContent ?? '')
      .join('\n')

    expect(rootStyles.getPropertyValue('--legacy-color-accent').trim()).not.toBe('')
    expect(loadedCss).not.toContain('@theme')
  })
})
