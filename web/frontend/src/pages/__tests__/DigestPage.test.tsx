/// <reference types="@testing-library/jest-dom" />
import { render, screen, waitFor, fireEvent, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { ThemeProvider } from '../../context/ThemeContext'
import DigestPage from '../DigestPage'

// ── Environment ───────────────────────────────────────────────────────────────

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

function Wrapper({ children }: { children: React.ReactNode }) {
  return (
    <ThemeProvider>
      <MemoryRouter>{children}</MemoryRouter>
    </ThemeProvider>
  )
}

// ── Fixtures ──────────────────────────────────────────────────────────────────

const VIDEOS_RESPONSE = {
  items: [
    {
      video_id: 'vid1',
      title: 'NVDA AI Bull Case',
      channel_id: 'TechChannel',
      published_at: '2026-07-17T10:00:00Z',
      report: {
        summary: 'Strong buy thesis',
        bullets: {
          status: 'ok',
          partial: false,
          bullets: ['Revenue growing rapidly', 'AI tailwinds strong'],
        },
        overall_stance: 'bullish',
      },
      tickers: [
        {
          ticker: 'NVDA',
          stance: 'bullish',
          held: true,
          matched_symbol: 'NVDA',
          ticker_unverified: false,
          cross_ref_status: 'matched',
        },
        {
          ticker: 'AMD',
          stance: 'neutral',
          held: false,
          matched_symbol: null,
          ticker_unverified: false,
          cross_ref_status: null,
        },
      ],
      wallet_relevant: true,
      freshness: 'fresh',
    },
  ],
  total: 1,
  limit: 20,
  offset: 0,
  generated_at: '2026-07-17T10:30:00Z',
}

const ANALYSTS_RESPONSE = {
  items: [
    {
      channel_id: 'TechChannel',
      channel_name: 'Tech Channel Research',
      rolling_summary: [
        '**Global view**',
        '',
        'The channel is maintaining a broadly bullish macro view across the last 10 videos.',
        '',
        '**Trend**',
        '',
        'The newer videos have shifted more bullish than the older videos in this window.',
        '',
        '**Dominant themes**',
        '',
        '- **AI and semiconductors (8 of 10):** AI demand and chip earnings repeatedly shape the channel view.',
        '- **Earnings and valuation (6 of 10):** Earnings delivery and valuation expectations remain recurring anchors.',
        '',
        '**Stance mix**',
        '',
        '6 bullish · 2 neutral · 2 bearish',
        '',
        '**Consistency**',
        '',
        'Bullish is the recurring stance (6 of 10), but the sequence is not uniform.',
        '',
        '_This is a channel-level synthesis of up to 10 videos, not an individual video summary or investment recommendation._',
      ].join('\n'),
      window_n: 10,
      updated_at: '2026-07-17T09:00:00Z',
    },
  ],
  total: 1,
  generated_at: '2026-07-17T10:30:00Z',
}

type FetchInit = { method?: string } | undefined

function makeDefaultFetch() {
  return vi.fn().mockImplementation((url: string, init?: FetchInit) => {
    const u = String(url)
    if (init?.method === 'POST' && u.includes('/api/digest/youtube/refresh')) {
      return Promise.resolve({
        ok: true,
        status: 200,
        json: async () => ({ available: true, job_id: 'job1', status: 'queued' }),
      })
    }
    if (u.includes('/api/digest/refresh/')) {
      return Promise.resolve({
        ok: true,
        status: 200,
        json: async () => ({ job_id: 'job1', status: 'done', counts: { videos: 3, analysts: 1 } }),
      })
    }
    if (u.includes('/api/digest/videos')) {
      return Promise.resolve({ ok: true, status: 200, json: async () => VIDEOS_RESPONSE })
    }
    if (u.includes('/api/digest/analysts')) {
      return Promise.resolve({ ok: true, status: 200, json: async () => ANALYSTS_RESPONSE })
    }
    return Promise.reject(new Error(`Unhandled fetch: ${url}`))
  })
}

// ── Tests ─────────────────────────────────────────────────────────────────────

describe('DigestPage', () => {
  // ── (a) Data rendering ────────────────────────────────────────────────────
  describe('seeded data renders correctly', () => {
    it('renders the Analyst Digest heading', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<DigestPage />, { wrapper: Wrapper })
      await waitFor(() =>
        expect(screen.getByRole('heading', { name: /analyst digest/i })).toBeInTheDocument(),
      )
    })

    it('renders the selected channel video and channel trend heading', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<DigestPage />, { wrapper: Wrapper })
      await waitFor(() => expect(screen.getByText('NVDA AI Bull Case')).toBeInTheDocument())
      expect(within(screen.getByTestId('video-card')).getByText('NVDA AI Bull Case')).toBeInTheDocument()
      expect(screen.getByTestId('analyst-name')).toHaveTextContent('Tech Channel Research')
    })

    it('renders stance chips for video tickers', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<DigestPage />, { wrapper: Wrapper })
      await waitFor(() => expect(screen.getAllByTestId('ticker-chip')).toHaveLength(2))
      const chips = screen.getAllByTestId('ticker-chip')
      expect(chips[0].textContent).toContain('NVDA')
      expect(chips[1].textContent).toContain('AMD')
    })

    it('shows the matched wallet symbol on a held ticker', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<DigestPage />, { wrapper: Wrapper })
      await waitFor(() => expect(screen.getByText('NVDA · NVDA')).toBeInTheDocument())
    })

    it('renders bullet points from report', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<DigestPage />, { wrapper: Wrapper })
      await waitFor(() => expect(screen.getByText('Revenue growing rapidly')).toBeInTheDocument())
      expect(screen.getByText('AI tailwinds strong')).toBeInTheDocument()
    })

    it('renders analyst rolling view card', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<DigestPage />, { wrapper: Wrapper })
      await waitFor(() => expect(screen.getByTestId('analyst-card')).toBeInTheDocument())
      expect(
        screen.getByText(/broadly bullish macro view across the last 10 videos/i),
      ).toBeInTheDocument()
      expect(screen.getByText(/channel-level synthesis of up to 10 videos/i)).toBeInTheDocument()
    })

    it('shows the resolved channel_name when present', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<DigestPage />, { wrapper: Wrapper })
      const name = await screen.findByTestId('analyst-name')
      expect(name).toHaveTextContent('Tech Channel Research')
    })

    it('falls back to the raw channel_id when channel_name is null', async () => {
      const analystsWithoutName = {
        ...ANALYSTS_RESPONSE,
        items: [{ ...ANALYSTS_RESPONSE.items[0], channel_name: null }],
      }
      vi.stubGlobal(
        'fetch',
        vi.fn().mockImplementation((url: string) => {
          const u = String(url)
          if (u.includes('/api/digest/analysts')) {
            return Promise.resolve({ ok: true, status: 200, json: async () => analystsWithoutName })
          }
          if (u.includes('/api/digest/videos')) {
            return Promise.resolve({ ok: true, status: 200, json: async () => VIDEOS_RESPONSE })
          }
          return Promise.reject(new Error(`Unhandled fetch: ${url}`))
        }),
      )
      render(<DigestPage />, { wrapper: Wrapper })
      const name = await screen.findByTestId('analyst-name')
      expect(name).toHaveTextContent('TechChannel')
    })

    it('switches both the visible reports and trend panel when a channel tab is selected', async () => {
      const multiChannelVideos = {
        ...VIDEOS_RESPONSE,
        items: [
          VIDEOS_RESPONSE.items[0],
          {
            ...VIDEOS_RESPONSE.items[0],
            video_id: 'vid2',
            title: 'Energy Cash Flow Outlook',
            channel_id: 'ValueChannel',
            channel_name: 'Value Channel',
            tickers: [],
            wallet_relevant: false,
          },
        ],
        total: 2,
      }
      const multiChannelAnalysts = {
        ...ANALYSTS_RESPONSE,
        items: [
          ANALYSTS_RESPONSE.items[0],
          {
            channel_id: 'ValueChannel',
            channel_name: 'Value Channel',
            rolling_summary: [
              '**Global view**',
              '',
              'The channel is maintaining a mixed to neutral macro view across the last 10 videos.',
              '',
              '**Trend**',
              '',
              'The overall tone is broadly steady.',
              '',
              '**Dominant themes**',
              '',
              '- **Energy and commodities (6 of 10):** Commodity cycles repeatedly shape the channel view.',
              '',
              '**Stance mix**',
              '',
              '7 neutral · 3 bullish',
              '',
              '**Consistency**',
              '',
              'Neutral is the recurring stance.',
            ].join('\n'),
            window_n: 10,
            updated_at: '2026-07-17T09:00:00Z',
          },
        ],
        total: 2,
      }
      vi.stubGlobal(
        'fetch',
        vi.fn().mockImplementation((url: string) => {
          const u = String(url)
          if (u.includes('/api/digest/videos')) {
            return Promise.resolve({ ok: true, status: 200, json: async () => multiChannelVideos })
          }
          if (u.includes('/api/digest/analysts')) {
            return Promise.resolve({ ok: true, status: 200, json: async () => multiChannelAnalysts })
          }
          return Promise.reject(new Error(`Unhandled fetch: ${url}`))
        }),
      )

      render(<DigestPage />, { wrapper: Wrapper })

      await screen.findByText('NVDA AI Bull Case')
      expect(screen.queryByText('Energy Cash Flow Outlook')).not.toBeInTheDocument()
      expect(screen.getByTestId('rolling-summary')).toHaveTextContent('broadly bullish macro view')

      fireEvent.click(screen.getByRole('button', { name: /value channel/i }))

      expect(await screen.findByText('Energy Cash Flow Outlook')).toBeInTheDocument()
      expect(screen.queryByText('NVDA AI Bull Case')).not.toBeInTheDocument()
      expect(screen.getByTestId('rolling-summary')).toHaveTextContent(/energy and commodities/i)
      expect(screen.getByTestId('analyst-name')).toHaveTextContent('Value Channel')
    })

    it('does not request or render Dataroma on the YouTube digest page', async () => {
      const fetchMock = makeDefaultFetch()
      vi.stubGlobal('fetch', fetchMock)
      render(<DigestPage />, { wrapper: Wrapper })
      await screen.findByText('NVDA AI Bull Case')

      const urls = fetchMock.mock.calls.map((call: unknown[]) => String(call[0]))
      expect(urls.some((url) => url.includes('/api/digest/dataroma'))).toBe(false)
      expect(screen.queryByTestId('dataroma-card')).not.toBeInTheDocument()
      expect(screen.queryByText('Dataroma aggregates')).not.toBeInTheDocument()
      expect(screen.queryByText('No Dataroma data yet.')).not.toBeInTheDocument()
    })

    it('keeps Superinvestor source names off the digest pull result', async () => {
      const fetchMock = makeDefaultFetch()
      vi.stubGlobal('fetch', fetchMock)
      render(<DigestPage />, { wrapper: Wrapper })
      await screen.findByText('NVDA AI Bull Case')

      fireEvent.click(screen.getByTestId('pull-now-button'))
      await screen.findByTestId('pull-counts')
      const postUrls = fetchMock.mock.calls
        .filter((call: unknown[]) => (call[1] as FetchInit)?.method === 'POST')
        .map((call: unknown[]) => String(call[0]))
      expect(postUrls).toContain('/api/digest/youtube/refresh')
      expect(postUrls.some((url) => url.includes('/api/superinvestors/refresh'))).toBe(false)
      expect(screen.getByTestId('pull-counts')).not.toHaveTextContent('dataroma')
    })

    it('shows partial badge when bullets.partial is true', async () => {
      const partialFetch = vi.fn().mockImplementation((url: string, init?: FetchInit) => {
        const u = String(url)
        if (init?.method === 'POST') return Promise.resolve({ ok: true, status: 200, json: async () => ({}) })
        if (u.includes('/api/digest/videos')) {
          return Promise.resolve({
            ok: true,
            status: 200,
            json: async () => ({
              items: [
                {
                  ...VIDEOS_RESPONSE.items[0],
                  report: {
                    summary: '',
                    bullets: { status: 'ok', partial: true, bullets: ['Partial bullet'] },
                    overall_stance: 'neutral',
                  },
                },
              ],
              total: 1,
            }),
          })
        }
        if (u.includes('/api/digest/analysts')) return Promise.resolve({ ok: true, status: 200, json: async () => ({ items: [] }) })
        return Promise.reject(new Error(`Unhandled: ${url}`))
      })
      vi.stubGlobal('fetch', partialFetch)
      render(<DigestPage />, { wrapper: Wrapper })
      await waitFor(() => expect(screen.getByTestId('partial-badge')).toBeInTheDocument())
    })

    it('renders video embed thumbnail with src containing the video_id', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<DigestPage />, { wrapper: Wrapper })
      await waitFor(() => expect(screen.getByTestId('video-embed')).toBeInTheDocument())
      const embed = screen.getByTestId('video-embed')
      const img = embed.querySelector('img')
      expect(img).not.toBeNull()
      expect(img?.getAttribute('src')).toContain('vid1')
    })

    it('shows summary-error when overall_stance is error', async () => {
      const errorFetch = vi.fn().mockImplementation((url: string, init?: FetchInit) => {
        const u = String(url)
        if (init?.method === 'POST') return Promise.resolve({ ok: true, status: 200, json: async () => ({}) })
        if (u.includes('/api/digest/videos')) {
          return Promise.resolve({
            ok: true,
            status: 200,
            json: async () => ({
              items: [
                {
                  ...VIDEOS_RESPONSE.items[0],
                  report: {
                    summary: '',
                    bullets: { status: 'error', partial: false, bullets: [] },
                    overall_stance: 'error',
                  },
                },
              ],
              total: 1,
            }),
          })
        }
        if (u.includes('/api/digest/analysts')) return Promise.resolve({ ok: true, status: 200, json: async () => ({ items: [] }) })
        return Promise.reject(new Error(`Unhandled: ${url}`))
      })
      vi.stubGlobal('fetch', errorFetch)
      render(<DigestPage />, { wrapper: Wrapper })
      await waitFor(() => expect(screen.getByTestId('summary-error')).toBeInTheDocument())
      expect(screen.getByTestId('summary-error').textContent).toContain('Summary failed')
    })
  })

  // ── (b) Pull-now flow ─────────────────────────────────────────────────────
  describe('Pull-now flow', () => {
    it('fires POST, polls until done, shows counts, and refetches sections', async () => {
      const mockFetch = makeDefaultFetch()
      vi.stubGlobal('fetch', mockFetch)
      render(<DigestPage />, { wrapper: Wrapper })
      await waitFor(() => expect(screen.getByText('NVDA AI Bull Case')).toBeInTheDocument())

      fireEvent.click(screen.getByTestId('pull-now-button'))

      await waitFor(() => expect(screen.getByTestId('pull-counts')).toBeInTheDocument())
      expect(screen.getByTestId('pull-counts').textContent).toContain('videos: 3')

      // POST was fired
      expect(mockFetch).toHaveBeenCalledWith(
        expect.stringContaining('/api/digest/youtube/refresh'),
        expect.objectContaining({ method: 'POST' }),
      )
      // Poll GET was fired
      expect(mockFetch).toHaveBeenCalledWith(
        expect.stringContaining('/api/digest/refresh/job1'),
        expect.objectContaining({ signal: expect.any(AbortSignal) }),
      )
      // Refetch of videos after done
      const videosCalls = mockFetch.mock.calls.filter((c: unknown[]) =>
        String(c[0]).includes('/api/digest/videos'),
      )
      expect(videosCalls.length).toBeGreaterThanOrEqual(2)
    })

    it('formats nested per-stage count objects instead of rendering [object Object]', async () => {
      const mockFetch = vi.fn().mockImplementation((url: string, init?: FetchInit) => {
        const u = String(url)
        if (init?.method === 'POST' && u.includes('/api/digest/youtube/refresh')) {
          return Promise.resolve({ ok: true, status: 200, json: async () => ({ available: true, job_id: 'job1', status: 'queued' }) })
        }
        if (u.includes('/api/digest/refresh/')) {
          return Promise.resolve({
            ok: true,
            status: 200,
            json: async () => ({
              job_id: 'job1',
              status: 'done',
              counts: {
                youtube: { added: 3, per_channel: {}, errors: {} },
                transcripts: { total: 3, attempted: 3, ok: 3, no_captions: 0 },
                summarize: { total: 39, summarized: 39, errors: 0 },
              },
            }),
          })
        }
        if (u.includes('/api/digest/videos')) return Promise.resolve({ ok: true, status: 200, json: async () => VIDEOS_RESPONSE })
        if (u.includes('/api/digest/analysts')) return Promise.resolve({ ok: true, status: 200, json: async () => ANALYSTS_RESPONSE })
        return Promise.reject(new Error(`Unhandled fetch: ${url}`))
      })
      vi.stubGlobal('fetch', mockFetch)
      render(<DigestPage />, { wrapper: Wrapper })
      await waitFor(() => expect(screen.getByText('NVDA AI Bull Case')).toBeInTheDocument())

      fireEvent.click(screen.getByTestId('pull-now-button'))

      await waitFor(() => expect(screen.getByTestId('pull-counts')).toBeInTheDocument())
      const text = screen.getByTestId('pull-counts').textContent ?? ''
      expect(text).not.toContain('[object Object]')
      expect(text).toContain('youtube: 3 new')
      expect(text).toContain('transcripts: 3/3 ok')
      expect(text).toContain('summarize: 39/39')
    })

    it('shows "already running" error on 409 response', async () => {
      const mock409 = vi.fn().mockImplementation((url: string, init?: FetchInit) => {
        const u = String(url)
        if (init?.method === 'POST' && u.includes('/api/digest/youtube/refresh')) {
          return Promise.resolve({
            ok: false,
            status: 409,
            json: async () => ({ detail: 'already running' }),
          })
        }
        if (u.includes('/api/digest/videos'))  return Promise.resolve({ ok: true, status: 200, json: async () => ({ items: [] }) })
        if (u.includes('/api/digest/analysts')) return Promise.resolve({ ok: true, status: 200, json: async () => ({ items: [] }) })
        return Promise.reject(new Error(`Unhandled: ${url}`))
      })
      vi.stubGlobal('fetch', mock409)
      render(<DigestPage />, { wrapper: Wrapper })
      await waitFor(() => expect(screen.queryByText('Loading digest…')).not.toBeInTheDocument())

      fireEvent.click(screen.getByTestId('pull-now-button'))

      await waitFor(() => expect(screen.getByTestId('pull-error')).toBeInTheDocument())
      expect(screen.getByTestId('pull-error').textContent).toContain('already running')
    })
  })

  // ── (c) Wallet filter toggle ──────────────────────────────────────────────
  describe('wallet filter toggle', () => {
    it('refetches videos with wallet_relevant=true after toggle', async () => {
      const mockFetch = makeDefaultFetch()
      vi.stubGlobal('fetch', mockFetch)
      render(<DigestPage />, { wrapper: Wrapper })
      await waitFor(() => expect(screen.getByText('NVDA AI Bull Case')).toBeInTheDocument())

      fireEvent.click(screen.getByTestId('wallet-filter-toggle'))

      await waitFor(() => {
        const urls = mockFetch.mock.calls.map((c: unknown[]) => String(c[0]))
        expect(urls.some((u) => u.includes('wallet_relevant=true'))).toBe(true)
      })
    })
  })

  // ── (e) Empty state ───────────────────────────────────────────────────────
  describe('empty state', () => {
    it('renders EmptyState for each section when all digest data is empty', async () => {
      vi.stubGlobal(
        'fetch',
        vi.fn().mockImplementation((url: string) => {
          const u = String(url)
          if (u.includes('/api/digest/videos'))   return Promise.resolve({ ok: true, status: 200, json: async () => ({ items: [] }) })
          if (u.includes('/api/digest/analysts'))  return Promise.resolve({ ok: true, status: 200, json: async () => ({ items: [] }) })
          return Promise.reject(new Error(`Unhandled: ${url}`))
        }),
      )
      render(<DigestPage />, { wrapper: Wrapper })
      await waitFor(() =>
        expect(screen.getByText('No video reports yet.')).toBeInTheDocument(),
      )
      expect(screen.queryByTestId('analyst-card')).not.toBeInTheDocument()
    })

    it('shows a load error instead of treating a failed request as empty data', async () => {
      vi.stubGlobal(
        'fetch',
        vi.fn().mockImplementation((url: string) => {
          const u = String(url)
          if (u.includes('/api/digest/videos')) {
            return Promise.resolve({
              ok: false,
              status: 503,
              json: async () => ({ detail: 'video digest unavailable' }),
            })
          }
          if (u.includes('/api/digest/analysts')) {
            return Promise.resolve({ ok: true, status: 200, json: async () => ({ items: [] }) })
          }
          return Promise.reject(new Error(`Unhandled: ${url}`))
        }),
      )

      render(<DigestPage />, { wrapper: Wrapper })

      expect(await screen.findByTestId('digest-load-error')).toHaveTextContent(
        'Digest data could not be loaded',
      )
      expect(screen.getByTestId('digest-load-error')).toHaveTextContent(
        'video digest unavailable',
      )
    })
  })

  // ── (d) Cloud local-only ──────────────────────────────────────────────────
  describe('cloud local-only state', () => {
    it('shows local-only message and hides sections when videos returns available:false', async () => {
      vi.stubGlobal(
        'fetch',
        vi.fn().mockImplementation((url: string) => {
          const u = String(url)
          if (u.includes('/api/digest/videos')) {
            return Promise.resolve({
              ok: true,
              status: 200,
              json: async () => ({ available: false, reason: 'local-only' }),
            })
          }
          if (u.includes('/api/digest/analysts')) {
            return Promise.resolve({ ok: true, status: 200, json: async () => ({ items: [], total: 0 }) })
          }
          return Promise.reject(new Error(`Unhandled: ${url}`))
        }),
      )
      render(<DigestPage />, { wrapper: Wrapper })
      await waitFor(() =>
        expect(screen.getByTestId('local-only-message')).toBeInTheDocument(),
      )
      expect(screen.queryByTestId('videos-grid')).not.toBeInTheDocument()
      expect(screen.queryByTestId('analyst-card')).not.toBeInTheDocument()
    })
  })
})
