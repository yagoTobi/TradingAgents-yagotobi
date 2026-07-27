/// <reference types="@testing-library/jest-dom" />
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { ThemeProvider } from '../../context/ThemeContext'
import SetupPage from '../SetupPage'

function matchMediaStub(query: string) {
  return {
    matches: false, media: query, onchange: null,
    addListener: () => {}, removeListener: () => {},
    addEventListener: () => {}, removeEventListener: () => {},
    dispatchEvent: () => false,
  }
}

beforeEach(() => {
  Object.defineProperty(window, 'matchMedia', { writable: true, value: matchMediaStub })
})

afterEach(() => { vi.restoreAllMocks() })

function renderSetupPage(url = '/tradingagents') {
  return render(
    <ThemeProvider>
      <MemoryRouter initialEntries={[url]}>
        <Routes>
          <Route path="/tradingagents" element={<SetupPage />} />
        </Routes>
      </MemoryRouter>
    </ThemeProvider>,
  )
}

describe('SetupPage — FieldStatus a11y', () => {
  it('sets aria-invalid on ticker input when Next is clicked with empty ticker [A:FieldStatus]', async () => {
    vi.stubGlobal('fetch', vi.fn().mockImplementation((url: string) => {
      if (url.includes('/api/config/defaults')) {
        return Promise.resolve({
          ok: true,
          json: async () => ({
            provider: 'bedrock',
            deep_think_llm: 'amazon.nova-pro-v1:0',
            quick_think_llm: 'amazon.nova-lite-v1:0',
          }),
        })
      }
      return Promise.resolve({
        ok: true,
        json: async () => ({ providers: { bedrock: { configured: true, quick: [], deep: [] } } }),
      })
    }))

    renderSetupPage()

    const tickerInput = screen.getByPlaceholderText(/e\.g\. NVDA/i)
    expect(tickerInput).toHaveValue('')

    await userEvent.click(screen.getByRole('button', { name: /next/i }))

    await waitFor(() => {
      expect(tickerInput).toHaveAttribute('aria-invalid', 'true')
    })
    expect(tickerInput).toHaveAttribute('aria-describedby')
  })
})

describe('SetupPage — POST payload shape', () => {
  it('submits byte-identical payload to the pre-redesign contract', async () => {
    const modelsMock = {
      providers: {
        openai: {
          configured: true,
          quick: [{ value: 'gpt-4o-mini', label: 'GPT-4o mini' }],
          deep: [{ value: 'gpt-4o', label: 'GPT-4o' }],
        },
      },
    }
    const defaultsMock = { provider: 'openai', deep_think_llm: 'gpt-4o', quick_think_llm: 'gpt-4o-mini' }
    const mockFetch = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/api/config/models'))
        return Promise.resolve({ ok: true, json: async () => modelsMock })
      if (url.includes('/api/config/defaults'))
        return Promise.resolve({ ok: true, json: async () => defaultsMock })
      return Promise.resolve({ ok: true, json: async () => ({ job_id: 'test-job-123' }) })
    })
    vi.stubGlobal('fetch', mockFetch)

    renderSetupPage('/tradingagents?ticker=AAPL')
    const user = userEvent.setup()

    await waitFor(() => expect(screen.getByPlaceholderText(/e\.g\. NVDA/i)).toHaveValue('AAPL'))

    // Step 1: Ticker (pre-filled) → click Next
    await user.click(screen.getByRole('button', { name: /next/i }))

    // Steps 2–5: Date, Language, Analysts, Depth — all have valid defaults
    for (let i = 0; i < 4; i++) {
      await waitFor(() => screen.getByRole('button', { name: /next/i }))
      await user.click(screen.getByRole('button', { name: /next/i }))
    }

    // Step 6: Models — wait for catalog defaults to populate the models
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /run analysis/i })).toBeInTheDocument()
    }, { timeout: 5000 })
    await user.click(screen.getByRole('button', { name: /run analysis/i }))

    // Verify the POST body is the pre-redesign contract
    await waitFor(() => {
      const postCall = mockFetch.mock.calls.find(
        (c: unknown[]) => typeof c[0] === 'string' && (c[0] as string).includes('/api/analysis'),
      )
      expect(postCall).toBeDefined()
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const body = JSON.parse((postCall as any)[1].body as string)
      expect(body).toEqual({
        ticker: 'AAPL',
        analysis_date: expect.stringMatching(/^\d{4}-\d{2}-\d{2}$/),
        analysts: ['market', 'social', 'news', 'fundamentals'],
        llm_provider: 'openai',
        deep_think_llm: 'gpt-4o',
        quick_think_llm: 'gpt-4o-mini',
        max_debate_rounds: 1,
        max_risk_discuss_rounds: 1,
        output_language: 'English',
        checkpoint_enabled: false,
        backend_url: null,
      })
    }, { timeout: 5000 })
  })
})
