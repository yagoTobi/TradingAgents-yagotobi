import { render, act } from '@testing-library/react'
import { Theme as AstryxTheme } from '@astryxdesign/core/theme'
import { neutralTheme } from '@astryxdesign/theme-neutral/built'
import { ThemeProvider, useThemePreference } from '../ThemeContext'
import '../../index.css'

// Helper component to expose hook values
function ThemeConsumer({ onRender }: { onRender: (val: ReturnType<typeof useThemePreference>) => void }) {
  const ctx = useThemePreference()
  onRender(ctx)
  return <AstryxTheme theme={neutralTheme} mode={ctx.effectiveTheme}><span data-testid="theme-mounted" /></AstryxTheme>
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
  const activeTheme = document.documentElement.dataset.theme
  if (expected) {
    expect(activeTheme).toBe('dark')
    return
  }
  expect(activeTheme).toBe('light')
}

beforeEach(() => {
  localStorage.clear()
  delete document.documentElement.dataset.theme
  delete document.documentElement.dataset.astryxTheme
  mockMatchMedia(false)
})

describe('ThemeProvider', () => {
  it('setTheme("dark") sets data-theme="dark" on documentElement', () => {
    let ctx!: ReturnType<typeof useThemePreference>
    render(
      <ThemeProvider>
        <ThemeConsumer onRender={(c) => { ctx = c }} />
      </ThemeProvider>
    )
    act(() => { ctx.setTheme('dark') })
    expectDarkModeActive(true)
  })

  it('setTheme("light") sets data-theme="light" on documentElement', () => {
    document.documentElement.dataset.theme = 'dark'
    let ctx!: ReturnType<typeof useThemePreference>
    render(
      <ThemeProvider>
        <ThemeConsumer onRender={(c) => { ctx = c }} />
      </ThemeProvider>
    )
    act(() => { ctx.setTheme('light') })
    expectDarkModeActive(false)
  })

  it('setTheme("dark") persists to localStorage', () => {
    let ctx!: ReturnType<typeof useThemePreference>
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
    let ctx!: ReturnType<typeof useThemePreference>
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
