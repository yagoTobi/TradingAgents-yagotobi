/// <reference types="@testing-library/jest-dom" />
import { act } from 'react'
import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { ThemeProvider } from '../../context/ThemeContext'
import DashboardPage from '../DashboardPage'
import type { SSEEvent } from '../../types'

type MessageHandler = (event: MessageEvent<string>) => void

class FakeEventSource {
  private static instances: FakeEventSource[] = []

  static reset(): void { FakeEventSource.instances = [] }
  static active(): FakeEventSource[] {
    return FakeEventSource.instances.filter((s) => !s.closed)
  }

  static emit(event: SSEEvent): void {
    const msg = new MessageEvent<string>('message', { data: JSON.stringify(event) })
    FakeEventSource.active().forEach((s) => s.onmessage?.(msg))
  }

  static triggerError(): void {
    FakeEventSource.active().forEach((s) => s.onerror?.(new Event('error')))
  }

  readonly url: string
  onmessage: MessageHandler | null = null
  onerror: ((e: Event) => void) | null = null
  onopen: (() => void) | null = null
  closed = false

  constructor(url: string | URL) {
    this.url = String(url)
    FakeEventSource.instances.push(this)
  }

  close(): void { this.closed = true }
}

const originalEventSource = Object.getOwnPropertyDescriptor(globalThis, 'EventSource')

function matchMediaStub(query: string) {
  return {
    matches: false, media: query, onchange: null,
    addListener: () => {}, removeListener: () => {},
    addEventListener: () => {}, removeEventListener: () => {},
    dispatchEvent: () => false,
  }
}

function makeFetchMock(snapshotOverride: unknown = null) {
  return vi.fn().mockResolvedValue({
    ok: true,
    status: 200,
    json: () => Promise.resolve({
      job_id: 'job-t25',
      status: 'running',
      snapshot: snapshotOverride,
      progress_updated_at: null,
    }),
  } as unknown as Response)
}

const RUNNING_SNAPSHOT = {
  status: 'running' as const,
  jobId: 'job-t25',
  ticker: 'NVDA',
  analysisDate: '2024-01-15',
  decision: null,
  agentTeams: [
    {
      team: 'Analyst Team',
      agents: [{ agent: 'Market Analyst', team: 'Analyst Team', status: 'pending' }],
    },
  ],
  messages: [
    {
      id: 'snap-msg-1',
      timestamp: '2024-01-15T09:00:00Z',
      msg_type: 'Agent',
      content: 'Historical message from snapshot',
    },
  ],
  reportSections: {},
  activeReportSection: null,
  researchDebate: null,
  riskDebate: null,
  stats: {
    llm_calls: 5, tool_calls: 2, tokens_in: 1000, tokens_out: 500,
    cost_usd: 0.01, elapsed_seconds: 30, agents_completed: 0, agents_total: 1,
  },
  errorMessage: null,
  streamDone: false,
}

const INTERRUPTED_SNAPSHOT = {
  ...RUNNING_SNAPSHOT,
  status: 'interrupted' as const,
  agentTeams: [],
  messages: [],
  stats: {
    llm_calls: 0, tool_calls: 0, tokens_in: 0, tokens_out: 0,
    cost_usd: 0, elapsed_seconds: 0, agents_completed: 0, agents_total: 0,
  },
}

beforeEach(() => {
  FakeEventSource.reset()
  Object.defineProperty(globalThis, 'EventSource', {
    configurable: true, writable: true, value: FakeEventSource,
  })
  Object.defineProperty(window, 'matchMedia', { writable: true, value: matchMediaStub })
  vi.spyOn(globalThis, 'fetch').mockImplementation(makeFetchMock())
})

afterEach(() => {
  if (originalEventSource) {
    Object.defineProperty(globalThis, 'EventSource', originalEventSource)
  } else {
    Reflect.deleteProperty(globalThis, 'EventSource')
  }
  vi.restoreAllMocks()
})

function renderDashboard(stateOverride?: { ticker?: string; analysisDate?: string; analysts?: string[] } | null) {
  const entryState = stateOverride !== undefined
    ? stateOverride
    : { ticker: 'NVDA', analysisDate: '2024-01-15', analysts: ['market'] }

  return render(
    <ThemeProvider>
      <MemoryRouter
        initialEntries={[{
          pathname: '/tradingagents/dashboard/job-t25',
          state: entryState,
        }]}
      >
        <Routes>
          <Route path="/tradingagents/dashboard/:jobId" element={<DashboardPage />} />
          <Route path="/tradingagents" element={<div>Setup</div>} />
        </Routes>
      </MemoryRouter>
    </ThemeProvider>,
  )
}

describe('DashboardPage — 9 SSE event types [A:Banner A:StatusDot A:Token A:Badge A:TabList A:List A:MetadataList]', () => {
  it('visibly represents every event type in the DOM', async () => {
    renderDashboard()
    await waitFor(() => expect(FakeEventSource.active()).toHaveLength(1))

    act(() => FakeEventSource.emit({
      type: 'agent_status',
      payload: { agent: 'Market Analyst', status: 'in_progress' },
    }))
    await waitFor(() =>
      expect(screen.getByRole('status', { name: 'in_progress' })).toBeInTheDocument(),
    )

    act(() => FakeEventSource.emit({
      type: 'message',
      payload: { timestamp: '2024-01-15T10:00:00Z', msg_type: 'Agent', content: 'Market analysis started' },
    }))
    await waitFor(() => expect(screen.getByText('Market analysis started')).toBeInTheDocument())

    act(() => FakeEventSource.emit({
      type: 'tool_call',
      payload: { timestamp: '2024-01-15T10:01:00Z', tool_name: 'get_stock_data', args: 'NVDA' },
    }))
    await waitFor(() => expect(screen.getByText(/get_stock_data/)).toBeInTheDocument())

    act(() => FakeEventSource.emit({
      type: 'report_update',
      payload: { section: 'market_report', title: 'Market Report', content: '# Analysis', is_final: false },
    }))
    await waitFor(() =>
      expect(screen.getByRole('button', { name: /Market Analysis/i })).toBeInTheDocument(),
    )

    act(() => FakeEventSource.emit({
      type: 'debate_update',
      payload: {
        team: 'research', round: 1, total_rounds: 2,
        bull: 'Bullish view', bear: 'Bearish view', manager: null,
        latest_speaker: 'bull', is_final: false,
      },
    }))
    await waitFor(() =>
      expect(screen.getByRole('button', { name: /Research Team Decision/i })).toBeInTheDocument(),
    )

    act(() => FakeEventSource.emit({
      type: 'stats_update',
      payload: {
        llm_calls_delta: 77, tool_calls_delta: 3,
        tokens_in_delta: 2000, tokens_out_delta: 800,
        cost_delta: 0.02, elapsed_seconds: 45,
      },
    }))
    await waitFor(() => expect(screen.getByTestId('stat-llm')).toHaveTextContent('77'))

    act(() => FakeEventSource.emit({ type: 'analysis_complete', payload: { decision: 'Buy' } }))
    await waitFor(() => expect(screen.getByText('BUY')).toBeInTheDocument())

    act(() => FakeEventSource.emit({
      type: 'error',
      payload: { message: 'Analysis encountered an error' },
    }))
    await waitFor(() => expect(screen.getByTestId('error-indicator')).toBeInTheDocument())

    act(() => FakeEventSource.emit({ type: 'stream_end', payload: {} }))
    await waitFor(() =>
      expect(screen.queryByTestId('live-indicator')).not.toBeInTheDocument(),
    )
  })
})

describe('DashboardPage — arrival order', () => {
  it('renders messages with newest first, preserving insertion order', async () => {
    renderDashboard()
    await waitFor(() => expect(FakeEventSource.active()).toHaveLength(1))

    act(() => FakeEventSource.emit({
      type: 'message',
      payload: { timestamp: '2024-01-15T10:00:00Z', msg_type: 'Agent', content: 'First arrival' },
    }))
    await waitFor(() => expect(screen.getByText('First arrival')).toBeInTheDocument())

    act(() => FakeEventSource.emit({
      type: 'message',
      payload: { timestamp: '2024-01-15T10:01:00Z', msg_type: 'Agent', content: 'Second arrival' },
    }))
    await waitFor(() => expect(screen.getByText('Second arrival')).toBeInTheDocument())

    act(() => FakeEventSource.emit({
      type: 'message',
      payload: { timestamp: '2024-01-15T10:02:00Z', msg_type: 'Agent', content: 'Third arrival' },
    }))
    await waitFor(() => expect(screen.getByText('Third arrival')).toBeInTheDocument())

    const thirdEl = screen.getByText('Third arrival')
    const secondEl = screen.getByText('Second arrival')
    const firstEl = screen.getByText('First arrival')

    expect(thirdEl.compareDocumentPosition(secondEl) & 4).toBeTruthy()
    expect(secondEl.compareDocumentPosition(firstEl) & 4).toBeTruthy()
  })
})

describe('DashboardPage — snapshot seeding', () => {
  it('renders snapshot messages before any SSE event arrives', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(
      makeFetchMock(RUNNING_SNAPSHOT),
    )

    renderDashboard()

    await waitFor(() => expect(FakeEventSource.active()).toHaveLength(1))

    expect(screen.getByText('Historical message from snapshot')).toBeInTheDocument()
  })
})

describe('DashboardPage — SSE sequencing', () => {
  it('shows loading state while seeding and opens SSE only after seed resolves', async () => {
    let resolveFetch!: (value: unknown) => void
    const pendingFetch = new Promise((resolve) => { resolveFetch = resolve })

    vi.spyOn(globalThis, 'fetch').mockReturnValue(
      pendingFetch as unknown as Promise<Response>,
    )

    renderDashboard()

    expect(screen.getByTestId('seed-loading')).toBeInTheDocument()
    expect(FakeEventSource.active()).toHaveLength(0)

    act(() => {
      resolveFetch({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ job_id: 'job-t25', status: 'running', snapshot: null }),
      })
    })

    await waitFor(() => expect(FakeEventSource.active()).toHaveLength(1))
    expect(screen.queryByTestId('seed-loading')).not.toBeInTheDocument()
  })
})

describe('DashboardPage — interrupted status', () => {
  it('renders interrupted as a distinct terminal state with explanation, not a spinner', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(
      makeFetchMock(INTERRUPTED_SNAPSHOT),
    )

    renderDashboard()

    await waitFor(() => expect(FakeEventSource.active()).toHaveLength(1))

    expect(screen.getByTestId('interrupted-indicator')).toBeInTheDocument()
    expect(screen.getByTestId('interrupted-banner')).toBeInTheDocument()
    expect(screen.getByText(/interrupted before completing/i)).toBeInTheDocument()
    expect(screen.queryByTestId('analyzing-indicator')).not.toBeInTheDocument()
  })

  it('keeps interrupted status after SSE error event arrives', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(
      makeFetchMock(INTERRUPTED_SNAPSHOT),
    )

    renderDashboard()

    await waitFor(() => expect(FakeEventSource.active()).toHaveLength(1))

    act(() => FakeEventSource.emit({
      type: 'error',
      payload: { message: 'Analysis was interrupted before it finished' },
    }))

    await waitFor(() => expect(screen.getByTestId('interrupted-indicator')).toBeInTheDocument())
    expect(screen.queryByTestId('error-indicator')).not.toBeInTheDocument()
  })
})

describe('DashboardPage — resilience without location.state', () => {
  it('renders ticker from snapshot when navigated to directly (no location.state)', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(
      makeFetchMock({
        ...RUNNING_SNAPSHOT,
        ticker: 'TSLA',
        analysisDate: '2024-06-01',
      }),
    )

    renderDashboard(null)

    await waitFor(() => expect(screen.getByRole('heading', { name: 'TSLA' })).toBeInTheDocument())
    expect(screen.queryByTestId('seed-error')).not.toBeInTheDocument()
  })

  it('shows seed-error when job is 404 and no location.state', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue({
      ok: false,
      status: 404,
      json: () => Promise.resolve({ detail: 'Job not found' }),
    } as unknown as Response)

    renderDashboard(null)

    await waitFor(() => expect(screen.getByTestId('seed-error')).toBeInTheDocument())
    expect(screen.getByText(/not found/i)).toBeInTheDocument()
  })
})
