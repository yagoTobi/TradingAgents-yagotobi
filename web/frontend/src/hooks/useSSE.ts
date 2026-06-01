import { useEffect, useRef, useState } from 'react'
import type { SSEEvent } from '../types'

const API_BASE = import.meta.env.VITE_API_BASE ?? ''

interface UseSSEResult {
  connected: boolean
  error: string | null
}

export function useSSE(
  jobId: string | null,
  onEvent: (event: SSEEvent) => void,
): UseSSEResult {
  const [connected, setConnected] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const esRef = useRef<EventSource | null>(null)

  useEffect(() => {
    if (!jobId) return

    const es = new EventSource(`${API_BASE}/api/analysis/${jobId}/stream`)
    esRef.current = es

    es.onopen = () => setConnected(true)

    es.onmessage = (e) => {
      try {
        const event = JSON.parse(e.data) as SSEEvent
        onEvent(event)
        if (event.type === 'stream_end') {
          es.close()
          setConnected(false)
        }
      } catch {
        // ignore malformed events
      }
    }

    es.onerror = () => {
      setError('Connection lost')
      setConnected(false)
      es.close()
    }

    return () => {
      es.close()
      setConnected(false)
    }
  }, [jobId]) // eslint-disable-line react-hooks/exhaustive-deps

  return { connected, error }
}
