/// <reference types="@testing-library/jest-dom" />
/// <reference types="node" />
import { readFileSync } from 'node:fs'
import path from 'node:path'
import type { ReactNode } from 'react'
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { ThemeProvider } from '../../../context/ThemeContext'
import { DigestVideoSection } from '../DigestVideoSection'
import type { VideoItem } from '../digestTypes'

// ── Shared cross-stack fixture ──────────────────────────────────────────────
// This is the SAME file the backend suite writes from the real _video_item()
// payload (tests/web/test_digest_contract.py). Reading it here - instead of
// hand-mocking a shape - is the whole point: the defect existed precisely
// because each suite mocked its own disagreeing shape. This fixture is the
// single source of truth, loaded straight off disk so both stacks agree.
const fixturePath = path.resolve(process.cwd(), '../../tests/fixtures/digest_video_item.json')
const rawFixture = readFileSync(fixturePath, 'utf-8')

// Parse the real backend payload through the VideoItem type the component consumes.
const backendVideo = JSON.parse(rawFixture) as VideoItem

// Expected bullet strings, read from the REAL backend shape (report.bullets.bullets),
// independent of the frontend VideoReport type this task proves wrong.
const expectedBullets = (
  JSON.parse(rawFixture) as { report: { bullets: { bullets: string[] } } }
).report.bullets.bullets

// ── Environment (mirrors DigestPage.test.tsx known-good setup) ──────────────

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

function Wrapper({ children }: { children: ReactNode }) {
  return (
    <ThemeProvider>
      <MemoryRouter>{children}</MemoryRouter>
    </ThemeProvider>
  )
}

// ── Tests ───────────────────────────────────────────────────────────────────

describe('digest cross-stack contract (frontend consumer)', () => {
  it('renders the bullets list from the real backend payload (report.bullets)', () => {
    render(<DigestVideoSection videos={[backendVideo]} walletFilter={false} />, {
      wrapper: Wrapper,
    })

    // FAILS on the current codebase: DigestVideoSection reads
    // video.report.bullets_json.bullets, but the real payload carries the bullets
    // under report.bullets - so bullets is [] and this list is never rendered.
    expect(screen.getByTestId('bullets-list')).toBeInTheDocument()
  })

  it('renders every bullet string the backend actually sent', () => {
    render(<DigestVideoSection videos={[backendVideo]} walletFilter={false} />, {
      wrapper: Wrapper,
    })

    expect(expectedBullets.length).toBeGreaterThan(0)
    for (const bullet of expectedBullets) {
      expect(screen.getByText(bullet)).toBeInTheDocument()
    }
  })
})
