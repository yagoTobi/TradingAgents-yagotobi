/// <reference types="@testing-library/jest-dom" />
import { act, useRef } from 'react'
import { render, screen, waitFor } from '@testing-library/react'
import { useSSE } from '../useSSE'
import type { SSEEvent } from '../../types'

type MessageHandler = (event: MessageEvent<string>) => void

class FakeEventSource {
  private static instances: FakeEventSource[] = []

  static reset(): void { FakeEventSource.instances = [] }
  static created(): FakeEventSource[] { return FakeEventSource.instances }
  static active(): FakeEventSource[] {
    return FakeEventSource.instances.filter((s) => !s.closed)
  }

  static triggerError(): void {
    FakeEventSource.active().forEach((s) => s.onerror?.(new Event('error')))
  }

  static triggerOpen(): void {
    FakeEventSource.active().forEach((s) => s.onopen?.())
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

function Consumer({
  jobId,
  enabled,
  onReconnect,
}: {
  jobId: string | null
  enabled?: boolean
  onReconnect?: () => void | Promise<void>
}) {
  const events = useRef<SSEEvent[]>([])
  const { connected, error, reconnecting } = useSSE(
    jobId,
    (e) => { events.current.push(e) },
    { enabled, onReconnect },
  )
  return (
    <>
      {connected && <span data-testid="connected" />}
      {reconnecting && <span data-testid="reconnecting" />}
      {error && <span data-testid="error">{error}</span>}
    </>
  )
}

beforeEach(() => {
  FakeEventSource.reset()
  Object.defineProperty(globalThis, 'EventSource', {
    configurable: true, writable: true, value: FakeEventSource,
  })
})

afterEach(() => {
  if (originalEventSource) {
    Object.defineProperty(globalThis, 'EventSource', originalEventSource)
  } else {
    Reflect.deleteProperty(globalThis, 'EventSource')
  }
  vi.restoreAllMocks()
})

describe('useSSE — enabled flag', () => {
  it('does not create EventSource when enabled is false', () => {
    render(<Consumer jobId="job-1" enabled={false} />)
    expect(FakeEventSource.created()).toHaveLength(0)
  })

  it('creates EventSource once enabled becomes true', async () => {
    const { rerender } = render(<Consumer jobId="job-1" enabled={false} />)
    expect(FakeEventSource.created()).toHaveLength(0)

    rerender(<Consumer jobId="job-1" enabled={true} />)
    await waitFor(() => expect(FakeEventSource.created()).toHaveLength(1))
  })
})

describe('useSSE — initial connection', () => {
  it('sets connected after onopen fires', async () => {
    render(<Consumer jobId="job-1" />)
    await waitFor(() => expect(FakeEventSource.active()).toHaveLength(1))

    act(() => FakeEventSource.triggerOpen())
    await waitFor(() => expect(screen.getByTestId('connected')).toBeInTheDocument())
    expect(screen.queryByTestId('reconnecting')).not.toBeInTheDocument()
    expect(screen.queryByTestId('error')).not.toBeInTheDocument()
  })
})

describe('useSSE — reconnect backoff', () => {
  beforeEach(() => { vi.useFakeTimers() })
  afterEach(() => { vi.useRealTimers() })

  it('shows reconnecting state after first onerror', async () => {
    render(<Consumer jobId="job-1" />)
    await act(async () => {})

    expect(FakeEventSource.created()).toHaveLength(1)

    act(() => FakeEventSource.triggerError())

    expect(screen.getByTestId('reconnecting')).toBeInTheDocument()
    expect(screen.queryByTestId('error')).not.toBeInTheDocument()
  })

  it('stops retrying after MAX_RECONNECT_ATTEMPTS and shows Connection lost', async () => {
    render(<Consumer jobId="job-1" />)
    await act(async () => {})

    for (let i = 0; i < 5; i++) {
      act(() => FakeEventSource.triggerError())

      if (i < 4) {
        await act(async () => { vi.runAllTimers() })
        expect(FakeEventSource.active()).toHaveLength(1)
      }
    }

    expect(screen.getByTestId('error')).toHaveTextContent('Connection lost')
    expect(screen.queryByTestId('reconnecting')).not.toBeInTheDocument()
  })

  it('hydrates through onReconnect before opening the replacement stream', async () => {
    let finishHydration: (() => void) | undefined
    const hydration = new Promise<void>((resolve) => { finishHydration = resolve })
    const onReconnect = vi.fn(() => hydration)
    render(<Consumer jobId="job-1" onReconnect={onReconnect} />)
    await act(async () => {})

    act(() => FakeEventSource.triggerError())
    expect(screen.getByTestId('reconnecting')).toBeInTheDocument()

    await act(async () => { vi.runAllTimers() })
    expect(onReconnect).toHaveBeenCalledOnce()
    expect(FakeEventSource.created()).toHaveLength(1)

    await act(async () => { finishHydration?.() })
    expect(FakeEventSource.created()).toHaveLength(2)

    act(() => FakeEventSource.triggerOpen())
    expect(screen.queryByTestId('reconnecting')).not.toBeInTheDocument()
  })

  it('does NOT call onReconnect on the initial connection', async () => {
    const onReconnect = vi.fn()
    render(<Consumer jobId="job-1" onReconnect={onReconnect} />)
    await act(async () => {})

    act(() => FakeEventSource.triggerOpen())

    expect(onReconnect).not.toHaveBeenCalled()
  })
})

describe('useSSE — null jobId', () => {
  it('does not create EventSource when jobId is null', () => {
    render(<Consumer jobId={null} />)
    expect(FakeEventSource.created()).toHaveLength(0)
  })
})
