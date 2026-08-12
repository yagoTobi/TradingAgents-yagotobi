import { useEffect, useRef, useState } from 'react'
import type { SSEEvent } from '../types'
import { apiUrl } from '../api/client'

const MAX_RECONNECT_ATTEMPTS = 5
const BASE_DELAY_MS = 1000

function jitteredDelay(attempt: number): number {
  const cap = 30_000
  const base = Math.min(BASE_DELAY_MS * Math.pow(2, attempt - 1), cap)
  return Math.round(base * (0.8 + Math.random() * 0.4))
}

export interface UseSSEOptions {
  enabled?: boolean
  onReconnect?: () => void | Promise<void>
}

export interface UseSSEResult {
  connected: boolean
  error: string | null
  reconnecting: boolean
}

export function useSSE(
  jobId: string | null,
  onEvent: (event: SSEEvent) => void,
  opts: UseSSEOptions = {},
): UseSSEResult {
  const { enabled = true, onReconnect } = opts

  const [connected, setConnected] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [reconnecting, setReconnecting] = useState(false)

  const esRef = useRef<EventSource | null>(null)
  const attemptsRef = useRef(0)
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  const onEventRef = useRef(onEvent)
  onEventRef.current = onEvent

  const onReconnectRef = useRef(onReconnect)
  onReconnectRef.current = onReconnect

  useEffect(() => {
    if (!jobId || !enabled) return

    let cancelled = false

    function clearTimer() {
      if (timerRef.current !== null) {
        clearTimeout(timerRef.current)
        timerRef.current = null
      }
    }

    function connect() {
      if (cancelled) return

      const es = new EventSource(apiUrl(`/api/analysis/${jobId}/stream`))
      esRef.current = es

      es.onopen = () => {
        if (cancelled) {
          es.close()
          return
        }
        setConnected(true)
        setError(null)

        attemptsRef.current = 0
        setReconnecting(false)
      }

      es.onmessage = (e) => {
        if (cancelled) return
        try {
          const event = JSON.parse(e.data) as SSEEvent
          onEventRef.current(event)
          if (event.type === 'stream_end') {
            es.close()
            setConnected(false)
          }
        } catch {
          // ignore malformed events
        }
      }

      es.onerror = () => {
        if (cancelled) return
        es.close()
        esRef.current = null
        setConnected(false)

        const attempt = attemptsRef.current + 1
        attemptsRef.current = attempt

        if (attempt >= MAX_RECONNECT_ATTEMPTS) {
          setReconnecting(false)
          setError('Connection lost')
          return
        }

        setReconnecting(true)
        clearTimer()
        timerRef.current = setTimeout(() => {
          void (async () => {
            try {
              await onReconnectRef.current?.()
            } catch {
              // Snapshot hydration is best-effort; reconnect the live stream regardless.
            }
            if (!cancelled) connect()
          })()
        }, jitteredDelay(attempt))
      }
    }

    connect()

    return () => {
      cancelled = true
      clearTimer()
      esRef.current?.close()
      esRef.current = null
      attemptsRef.current = 0
      setConnected(false)
      setReconnecting(false)
    }
  }, [jobId, enabled]) // eslint-disable-line react-hooks/exhaustive-deps

  return { connected, error, reconnecting }
}
