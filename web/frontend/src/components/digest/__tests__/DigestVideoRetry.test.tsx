/// <reference types="@testing-library/jest-dom" />
import type { ReactNode } from 'react'
import { render, screen, waitFor, fireEvent } from '@testing-library/react'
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

afterEach(() => {
  vi.unstubAllGlobals()
})

function Wrapper({ children }: { children: ReactNode }) {
  return (
    <ThemeProvider>
      <MemoryRouter>{children}</MemoryRouter>
    </ThemeProvider>
  )
}

function makeVideo(overrides: Partial<VideoItem>): VideoItem {
  return {
    video_id: 'vid-ok',
    title: 'Title',
    channel_id: 'chan',
    channel_name: 'Chan',
    published_at: '2026-07-17T10:00:00Z',
    report: {
      summary: 'ok summary',
      bullets: { status: 'ok', partial: false, bullets: ['a bullet'] },
      overall_stance: 'bullish',
    },
    tickers: [],
    wallet_relevant: false,
    freshness: { fetched_at: null, summarized_at: null },
    ...overrides,
  }
}

const errorVideo = makeVideo({
  video_id: 'vid-err',
  report: {
    summary: '',
    bullets: {
      status: 'error',
      partial: false,
      bullets: [],
      error: 'boom',
      error_type: 'summary_error',
    },
    overall_stance: 'error',
  },
})

const okVideo = makeVideo({ video_id: 'vid-ok' })

describe('DigestVideoSection retry control', () => {
  it('shows the Retry control only on the error card', () => {
    render(<DigestVideoSection videos={[errorVideo, okVideo]} walletFilter={false} />, {
      wrapper: Wrapper,
    })
    expect(screen.getAllByTestId('summary-retry')).toHaveLength(1)
    expect(screen.getByTestId('summary-error')).toBeInTheDocument()
    expect(screen.getByTestId('bullets-list')).toBeInTheDocument()
  })

  it('issues a POST to the resummarize endpoint and refreshes the card on success', async () => {
    const refreshed = makeVideo({
      video_id: 'vid-err',
      report: {
        summary: 'fixed',
        bullets: { status: 'ok', partial: false, bullets: ['Recovered bullet'] },
        overall_stance: 'bullish',
      },
    })
    const mockFetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => refreshed,
    })
    vi.stubGlobal('fetch', mockFetch)

    render(<DigestVideoSection videos={[errorVideo]} walletFilter={false} />, {
      wrapper: Wrapper,
    })

    fireEvent.click(screen.getByTestId('summary-retry'))

    await waitFor(() =>
      expect(mockFetch).toHaveBeenCalledWith(
        expect.stringContaining('/api/digest/videos/vid-err/resummarize'),
        expect.objectContaining({ method: 'POST' }),
      ),
    )

    await waitFor(() => expect(screen.getByText('Recovered bullet')).toBeInTheDocument())
    expect(screen.queryByTestId('summary-error')).not.toBeInTheDocument()
  })
})
