/**
 * Tests for todo 9: astryx Theme mount (system mode)
 *
 * Verifies:
 * 1. `data-astryx-theme` is set on documentElement after mounting Theme
 * 2. `data-theme` is ABSENT in system mode (Theme.js:189 removes it when mode='system')
 * 3. Smoke: an astryx Button renders inside Theme
 *
 * KNOWN: astryx exports its own theme hook and context — do NOT import them
 * by bare name here; name collision with site's context/ThemeContext.tsx is
 * resolved in a later todo (15). Theme is imported from the narrow subpath.
 */
import { render, screen } from '@testing-library/react'
import { Theme } from '@astryxdesign/core/theme'
import { neutralTheme } from '@astryxdesign/theme-neutral/built'
import { Button } from '@astryxdesign/core'

function mockMatchMedia() {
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
}

beforeEach(() => {
  mockMatchMedia()
  document.documentElement.removeAttribute('data-astryx-theme')
  document.documentElement.removeAttribute('data-theme')
})

afterEach(() => {
  document.documentElement.removeAttribute('data-astryx-theme')
  document.documentElement.removeAttribute('data-theme')
})

describe('astryx Theme mount — system mode', () => {
  it('documentElement has data-astryx-theme and data-theme is absent', () => {
    render(<Theme theme={neutralTheme}><div /></Theme>)
    // Root Theme syncs data-astryx-theme to <html> (Theme.js:193)
    expect(document.documentElement.hasAttribute('data-astryx-theme')).toBe(true)
    // mode defaults to 'system' → Theme.js:189 removeAttribute('data-theme')
    expect(document.documentElement.hasAttribute('data-theme')).toBe(false)
  })
})

describe('astryx component smoke test', () => {
  it('renders astryx Button inside Theme', () => {
    render(
      <Theme theme={neutralTheme}>
        {/* Button.label is the required accessible name (aria-label) */}
        <Button label="Smoke" />
      </Theme>,
    )
    expect(screen.getByRole('button', { name: 'Smoke' })).toBeInTheDocument()
  })
})
