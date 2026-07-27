/// <reference types="@testing-library/jest-dom" />
import { act } from 'react'
import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { ThemeProvider } from '../../context/ThemeContext'
import DashboardPage from '../DashboardPage'
import type { SSEEvent } from '../../types'

// ---------------------------------------------------------------------------
// FakeEventSource — same pattern as useSSEStrictMode test
// ---------------------------------------------------------------------------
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

beforeEach(() => {
  FakeEventSource.reset()
  Object.defineProperty(globalThis, 'EventSource', {
    configurable: true, writable: true, value: FakeEventSource,
  })
  Object.defineProperty(window, 'matchMedia', { writable: true, value: matchMediaStub })
})

afterEach(() => {
  if (originalEventSource) {
    Object.defineProperty(globalThis, 'EventSource', originalEventSource)
  } else {
    Reflect.deleteProperty(globalThis, 'EventSource')
  }
  vi.restoreAllMocks()
})

// ---------------------------------------------------------------------------
// Test render helper
// ---------------------------------------------------------------------------
function renderDashboard() {
  return render(
    <ThemeProvider>
      <MemoryRouter
        initialEntries={[{
          pathname: '/tradingagents/dashboard/job-t25',
          state: { ticker: 'NVDA', analysisDate: '2024-01-15', analysts: ['market'] },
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

// ---------------------------------------------------------------------------
// Test 1 — all 9 SSE event types visibly represented
// ---------------------------------------------------------------------------
describe('DashboardPage — 9 SSE event types [A:Banner A:StatusDot A:Token A:Badge A:TabList A:List A:MetadataList]', () => {
  it('visibly represents every event type in the DOM', async () => {
    renderDashboard()
    await waitFor(() => expect(FakeEventSource.active()).toHaveLength(1))

    // 1. agent_status → StatusBadge role="status" aria-label="in_progress"
    act(() => FakeEventSource.emit({
      type: 'agent_status',
      payload: { agent: 'Market Analyst', status: 'in_progress' },
    }))
    await waitFor(() =>
      expect(screen.getByRole('status', { name: 'in_progress' })).toBeInTheDocument(),
    )

    // 2. message → content text visible in MessageFeed List
    act(() => FakeEventSource.emit({
      type: 'message',
      payload: { timestamp: '2024-01-15T10:00:00Z', msg_type: 'Agent', content: 'Market analysis started' },
    }))
    await waitFor(() => expect(screen.getByText('Market analysis started')).toBeInTheDocument())

    // 3. tool_call → tool name visible in MessageFeed as Tool entry
    act(() => FakeEventSource.emit({
      type: 'tool_call',
      payload: { timestamp: '2024-01-15T10:01:00Z', tool_name: 'get_stock_data', args: 'NVDA' },
    }))
    await waitFor(() => expect(screen.getByText(/get_stock_data/)).toBeInTheDocument())

    // 4. report_update → section tab button appears in AnalysisPanel TabList
    // (Tab renders as <button aria-label="..."> — no role="tab")
    act(() => FakeEventSource.emit({
      type: 'report_update',
      payload: { section: 'market_report', title: 'Market Report', content: '# Analysis', is_final: false },
    }))
    await waitFor(() =>
      expect(screen.getByRole('button', { name: /Market Analysis/i })).toBeInTheDocument(),
    )

    // 5. debate_update → investment_plan tab (Research Team Decision) button appears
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

    // 6. stats_update → LLM count updated in Footer MetadataList [A:MetadataList]
    act(() => FakeEventSource.emit({
      type: 'stats_update',
      payload: {
        llm_calls_delta: 77, tool_calls_delta: 3,
        tokens_in_delta: 2000, tokens_out_delta: 800,
        cost_delta: 0.02, elapsed_seconds: 45,
      },
    }))
    await waitFor(() => expect(screen.getByTestId('stat-llm')).toHaveTextContent('77'))

    // 7. analysis_complete → decision badge [A:Badge] appears in header
    act(() => FakeEventSource.emit({ type: 'analysis_complete', payload: { decision: 'Buy' } }))
    await waitFor(() => expect(screen.getByText('BUY')).toBeInTheDocument())

    // 8. error → error-indicator [A:StatusDot A:Token] appears in header
    act(() => FakeEventSource.emit({
      type: 'error',
      payload: { message: 'Analysis encountered an error' },
    }))
    await waitFor(() => expect(screen.getByTestId('error-indicator')).toBeInTheDocument())

    // 9. stream_end → live-indicator [A:StatusDot] removed (streamDone=true)
    act(() => FakeEventSource.emit({ type: 'stream_end', payload: {} }))
    await waitFor(() =>
      expect(screen.queryByTestId('live-indicator')).not.toBeInTheDocument(),
    )
  })
})

// ---------------------------------------------------------------------------
// Test 2 — events render in arrival order (newest-first, no reordering)
// ---------------------------------------------------------------------------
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

    // Messages are prepended (newest first); DOM order must be: third → second → first
    const thirdEl = screen.getByText('Third arrival')
    const secondEl = screen.getByText('Second arrival')
    const firstEl = screen.getByText('First arrival')

    // DOCUMENT_POSITION_FOLLOWING (4): argument follows caller in document order
    expect(thirdEl.compareDocumentPosition(secondEl) & 4).toBeTruthy()
    expect(secondEl.compareDocumentPosition(firstEl) & 4).toBeTruthy()
  })
})
