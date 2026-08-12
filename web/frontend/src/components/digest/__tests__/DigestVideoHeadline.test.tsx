/// <reference types="@testing-library/jest-dom" />
import type { ReactNode } from 'react'
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { ThemeProvider } from '../../../context/ThemeContext'
import { DigestVideoSection } from '../DigestVideoSection'
import type { VideoItem } from '../digestTypes'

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

function makeVideo(bullets: string[], headline?: string): VideoItem {
  return {
    video_id: 'vid-1',
    title: 'Test video',
    channel_id: 'chan',
    channel_name: 'Chan',
    published_at: '2026-07-17T10:00:00Z',
    report: {
      summary: bullets.join('\n'),
      bullets: { status: 'ok', partial: false, headline: headline ?? null, bullets },
      overall_stance: 'bullish',
    },
    tickers: [],
    wallet_relevant: false,
    freshness: { fetched_at: null, summarized_at: null },
  }
}

describe('DigestVideoSection headline + markdown bullets', () => {
  it('renders the headline prominently above the bullets when present', () => {
    const video = makeVideo(
      ['Plain bullet one', 'Plain bullet two'],
      'This is the one-line takeaway of the video',
    )
    render(<DigestVideoSection videos={[video]} walletFilter={false} />, { wrapper: Wrapper })

    const headlineEl = screen.getByTestId('video-headline')
    expect(headlineEl).toHaveTextContent('This is the one-line takeaway of the video')

    const firstBullet = screen.getByText('Plain bullet one')
    expect(
      headlineEl.compareDocumentPosition(firstBullet) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
  })

  it('renders no headline block when the headline is absent', () => {
    const video = makeVideo(['Plain bullet one', 'Plain bullet two'])
    render(<DigestVideoSection videos={[video]} walletFilter={false} />, { wrapper: Wrapper })

    expect(screen.queryByTestId('video-headline')).not.toBeInTheDocument()
    expect(screen.getByTestId('bullets-list')).toBeInTheDocument()
    expect(screen.getByText('Plain bullet one')).toBeInTheDocument()
  })

  it('renders the full bullet text without truncation', () => {
    const longBullet =
      'Successful investing requires owning businesses based on intrinsic value rather than speculating on short-term price movements'
    const video = makeVideo([longBullet], 'Takeaway')
    render(<DigestVideoSection videos={[video]} walletFilter={false} />, { wrapper: Wrapper })

    expect(screen.getByText(longBullet)).toBeInTheDocument()
  })

  it('renders **bold** markdown in a bullet as a <strong> element, not literal asterisks', () => {
    const video = makeVideo(['Buy **NVDA** before earnings'], 'Takeaway')
    const { container } = render(<DigestVideoSection videos={[video]} walletFilter={false} />, {
      wrapper: Wrapper,
    })

    const strong = container.querySelector('strong')
    expect(strong).toBeInTheDocument()
    expect(strong).toHaveTextContent('NVDA')
    expect(container.textContent).not.toContain('**')
  })

  it('renders a bullet without bold markdown as plain wrapped text', () => {
    const video = makeVideo(['A plain claim with no emphasis'], 'Takeaway')
    const { container } = render(<DigestVideoSection videos={[video]} walletFilter={false} />, {
      wrapper: Wrapper,
    })

    expect(screen.getByText('A plain claim with no emphasis')).toBeInTheDocument()
    expect(container.querySelector('li strong')).toBeNull()
  })
})
