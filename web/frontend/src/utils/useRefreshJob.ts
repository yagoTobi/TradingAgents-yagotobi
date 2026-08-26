import { useCallback, useEffect, useRef, useState } from 'react'
import { pollUntil } from '../api/polling'

const DEFAULT_INTERVAL_MS = 2_000
const DEFAULT_TIMEOUT_MS = 10 * 60 * 1_000

export type RefreshStart =
  | { jobId: string }
  | { unavailableReason: string }

interface RefreshJobOptions<TStatus> {
  start: (signal: AbortSignal) => Promise<RefreshStart>
  loadStatus: (jobId: string, signal: AbortSignal) => Promise<TStatus>
  isTerminal: (status: TStatus) => boolean
  isSuccessful: (status: TStatus) => boolean
  onSuccess?: (status: TStatus, signal: AbortSignal) => void | Promise<void>
  formatError: (error: unknown) => string
  terminalError: (status: TStatus) => string
  intervalMs?: number
  timeoutMs?: number
}

interface RefreshJobResult<TStatus> {
  isRefreshing: boolean
  result: TStatus | null
  error: string | null
  refresh: () => Promise<void>
  cancel: () => void
}

export function useRefreshJob<TStatus>(
  options: RefreshJobOptions<TStatus>,
): RefreshJobResult<TStatus> {
  const optionsRef = useRef(options)
  optionsRef.current = options
  const controllerRef = useRef<AbortController | null>(null)
  const runningRef = useRef(false)
  const [isRefreshing, setIsRefreshing] = useState(false)
  const [result, setResult] = useState<TStatus | null>(null)
  const [error, setError] = useState<string | null>(null)

  const cancel = useCallback(() => {
    controllerRef.current?.abort()
    controllerRef.current = null
    runningRef.current = false
  }, [])

  useEffect(() => cancel, [cancel])

  const refresh = useCallback(async () => {
    if (runningRef.current) return
    runningRef.current = true
    setIsRefreshing(true)
    setError(null)
    setResult(null)

    const controller = new AbortController()
    controllerRef.current?.abort()
    controllerRef.current = controller
    const current = optionsRef.current

    try {
      const started = await current.start(controller.signal)
      if ('unavailableReason' in started) {
        setError(started.unavailableReason)
        return
      }
      const status = await pollUntil({
        load: (signal) => current.loadStatus(
          started.jobId,
          signal ?? controller.signal,
        ),
        isTerminal: current.isTerminal,
        intervalMs: current.intervalMs ?? DEFAULT_INTERVAL_MS,
        timeoutMs: current.timeoutMs ?? DEFAULT_TIMEOUT_MS,
        signal: controller.signal,
      })
      setResult(status)
      if (current.isSuccessful(status)) {
        await current.onSuccess?.(status, controller.signal)
      } else {
        setError(current.terminalError(status))
      }
    } catch (refreshError) {
      if (refreshError instanceof Error && refreshError.name === 'AbortError') return
      setError(current.formatError(refreshError))
    } finally {
      if (controllerRef.current === controller) controllerRef.current = null
      runningRef.current = false
      setIsRefreshing(false)
    }
  }, [])

  return {
    isRefreshing,
    result,
    error,
    refresh,
    cancel,
  }
}
