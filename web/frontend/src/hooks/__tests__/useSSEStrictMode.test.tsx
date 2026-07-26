import { StrictMode, act } from 'react'
import { render, screen, waitFor } from '@testing-library/react'
import { useAnalysisState } from '../useAnalysisState'
import { useSSE } from '../useSSE'
import type { SSEEvent } from '../../types'

type MessageHandler = (event: MessageEvent<string>) => void

class FakeEventSource {
  private static sources: FakeEventSource[] = []

  static reset(): void {
    FakeEventSource.sources = []
  }

  static createdCount(): number {
    return FakeEventSource.sources.length
  }

  static activeSources(): FakeEventSource[] {
    return FakeEventSource.sources.filter((source) => !source.closed)
  }

  static emit(event: SSEEvent): void {
    const message = new MessageEvent<string>('message', {
      data: JSON.stringify(event),
    })
    FakeEventSource.activeSources().forEach((source) => {
      source.onmessage?.(message)
    })
  }

  readonly url: string
  onmessage: MessageHandler | null = null
  closed = false

  constructor(url: string | URL) {
    this.url = String(url)
    FakeEventSource.sources.push(this)
  }

  close(): void {
    this.closed = true
  }
}

const originalEventSourceDescriptor = Object.getOwnPropertyDescriptor(globalThis, 'EventSource')

function SSEStrictModeConsumer() {
  const [state, dispatch] = useAnalysisState(['market'], 'NVDA', '2026-07-26', 'job-1')
  useSSE('job-1', dispatch)

  return (
    <ul aria-label="stream messages">
      {state.messages.map((message) => (
        <li key={message.id} data-testid="stream-message">
          {message.content}
        </li>
      ))}
    </ul>
  )
}

beforeEach(() => {
  FakeEventSource.reset()
  Object.defineProperty(globalThis, 'EventSource', {
    configurable: true,
    writable: true,
    value: FakeEventSource,
  })
})

afterEach(() => {
  if (originalEventSourceDescriptor) {
    Object.defineProperty(globalThis, 'EventSource', originalEventSourceDescriptor)
    return
  }
  Reflect.deleteProperty(globalThis, 'EventSource')
})

describe('useSSE under StrictMode', () => {
  it('keeps one active stream and does not duplicate messages after double mount', async () => {
    render(
      <StrictMode>
        <SSEStrictModeConsumer />
      </StrictMode>,
    )

    await waitFor(() => expect(FakeEventSource.createdCount()).toBe(2))

    act(() => {
      FakeEventSource.emit({
        type: 'message',
        payload: {
          timestamp: '2026-07-26T00:00:00Z',
          msg_type: 'Agent',
          content: 'single stream message',
        },
      })
    })

    await waitFor(() => expect(screen.queryAllByTestId('stream-message')).toHaveLength(1))
    expect(screen.getByTestId('stream-message')).toHaveTextContent('single stream message')
    expect(FakeEventSource.activeSources()).toHaveLength(1)
  })
})
