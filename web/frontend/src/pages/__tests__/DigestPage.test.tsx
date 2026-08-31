/// <reference types="@testing-library/jest-dom" />
import { render, screen, waitFor, fireEvent, within } from '@testing-library/react'
import { TestProviders } from '../../test/renderWithProviders'
import DigestPage from '../DigestPage'

afterEach(() => {
  vi.unstubAllGlobals()
})

function Wrapper({ children }: { children: React.ReactNode }) {
  return <TestProviders>{children}</TestProviders>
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
      rolling_summary: 'Consistently bullish on AI semiconductor names.',
      window_n: 5,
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

    it('renders video card with title and channel', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<DigestPage />, { wrapper: Wrapper })
      await waitFor(() => expect(screen.getByText('NVDA AI Bull Case')).toBeInTheDocument())
      expect(within(screen.getByTestId('video-card')).getByText(/TechChannel/)).toBeInTheDocument()
    })

    it('renders stance chips for video tickers', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<DigestPage />, { wrapper: Wrapper })
      await waitFor(() => expect(screen.getAllByTestId('ticker-chip')).toHaveLength(2))
      const chips = screen.getAllByTestId('ticker-chip')
      expect(chips[0].textContent).toContain('NVDA')
      expect(chips[1].textContent).toContain('AMD')
    })

    it('renders wallet badge for held ticker', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<DigestPage />, { wrapper: Wrapper })
      await waitFor(() => expect(screen.getByTestId('wallet-badge')).toBeInTheDocument())
      expect(screen.getByTestId('wallet-badge').textContent).toContain('NVDA')
    })

    it('renders bullet points from report', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<DigestPage />, { wrapper: Wrapper })
      await waitFor(() => expect(screen.getByText('Revenue growing rapidly')).toBeInTheDocument())
      expect(screen.getByText('AI tailwinds strong')).toBeInTheDocument()
    })

    it('renders a structured creator research report instead of the raw rolling Markdown', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<DigestPage />, { wrapper: Wrapper })
      await screen.findByTestId('digest-tab-creators')
      fireEvent.click(screen.getByTestId('digest-tab-creators'))
      await waitFor(() => expect(screen.getByTestId('analyst-card')).toBeInTheDocument())
      expect(screen.getByTestId('creator-report-hero')).toBeInTheDocument()
      expect(screen.getByText('Creator research')).toBeInTheDocument()
      expect(screen.getByText('Latest video reports')).toBeInTheDocument()
      expect(screen.getByTestId('creator-stance-summary')).toHaveTextContent('1 bullish')
      expect(screen.getByTestId('creator-ticker-coverage')).toHaveTextContent('NVDA · 1')
      expect(screen.getByTestId('creator-video-report-vid1')).toBeInTheDocument()
      expect(screen.queryByText('Consistently bullish on AI semiconductor names.')).not.toBeInTheDocument()
    })

    it('shows the resolved channel_name (with channel_id as a secondary label) when present', async () => {
      vi.stubGlobal('fetch', makeDefaultFetch())
      render(<DigestPage />, { wrapper: Wrapper })
      await screen.findByTestId('digest-tab-creators')
      fireEvent.click(screen.getByTestId('digest-tab-creators'))
      const name = await screen.findByTestId('analyst-name')
      expect(name).toHaveTextContent('Tech Channel Research')
      expect(screen.getByText('TechChannel')).toBeInTheDocument()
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
      await screen.findByTestId('digest-tab-creators')
      fireEvent.click(screen.getByTestId('digest-tab-creators'))
      const name = await screen.findByTestId('analyst-name')
      expect(name).toHaveTextContent('TechChannel')
    })

    it('separates creator reports from per-video summaries and shows one creator at a time', async () => {
      const analystsWithTwoCreators = {
        ...ANALYSTS_RESPONSE,
        items: [
          ANALYSTS_RESPONSE.items[0],
          {
            channel_id: 'ValueChannel',
            channel_name: 'Value Channel Research',
            rolling_summary: 'Patiently focused on cash-generative businesses.',
            window_n: 10,
            updated_at: '2026-07-16T09:00:00Z',
          },
        ],
      }
      vi.stubGlobal(
        'fetch',
        vi.fn().mockImplementation((url: string) => {
          const u = String(url)
          if (u.includes('/api/digest/videos')) {
            return Promise.resolve({ ok: true, status: 200, json: async () => VIDEOS_RESPONSE })
          }
          if (u.includes('/api/digest/analysts')) {
            return Promise.resolve({ ok: true, status: 200, json: async () => analystsWithTwoCreators })
          }
          return Promise.reject(new Error(`Unhandled fetch: ${url}`))
        }),
      )
      render(<DigestPage />, { wrapper: Wrapper })

      await screen.findByText('NVDA AI Bull Case')
      expect(screen.queryByTestId('analyst-card')).not.toBeInTheDocument()

      fireEvent.click(screen.getByTestId('digest-tab-creators'))
      expect(await screen.findByTestId('analyst-card')).toBeInTheDocument()
      expect(screen.getByTestId('creator-tab-ValueChannel')).toBeInTheDocument()
      expect(screen.getByText('NVDA AI Bull Case')).toBeInTheDocument()
      expect(screen.queryByText('Patiently focused on cash-generative businesses.')).not.toBeInTheDocument()

      fireEvent.click(screen.getByTestId('creator-tab-ValueChannel'))
      expect(await screen.findByText('Patiently focused on cash-generative businesses.')).toBeInTheDocument()
      expect(screen.getByTestId('creator-report-fallback')).toBeInTheDocument()
      expect(screen.queryByText('NVDA AI Bull Case')).not.toBeInTheDocument()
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
    it('renders the empty state for the active digest view', async () => {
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
      expect(screen.queryByText('No creator reports yet.')).not.toBeInTheDocument()

      fireEvent.click(screen.getByTestId('digest-tab-creators'))
      expect(await screen.findByText('No creator reports yet.')).toBeInTheDocument()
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
