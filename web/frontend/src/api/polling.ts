interface PollUntilOptions<T> {
  load: (signal?: AbortSignal) => Promise<T>
  isTerminal: (value: T) => boolean
  intervalMs: number
  timeoutMs: number
  signal?: AbortSignal
}

function abortError(): DOMException {
  return new DOMException('The operation was aborted', 'AbortError')
}

function wait(ms: number, signal?: AbortSignal): Promise<void> {
  if (signal?.aborted) return Promise.reject(abortError())

  return new Promise((resolve, reject) => {
    const timer = setTimeout(resolve, ms)
    signal?.addEventListener(
      'abort',
      () => {
        clearTimeout(timer)
        reject(abortError())
      },
      { once: true },
    )
  })
}

export async function pollUntil<T>({
  load,
  isTerminal,
  intervalMs,
  timeoutMs,
  signal,
}: PollUntilOptions<T>): Promise<T> {
  const deadline = Date.now() + timeoutMs

  while (true) {
    if (signal?.aborted) throw abortError()
    const value = await load(signal)
    if (isTerminal(value)) return value
    if (Date.now() >= deadline) throw new Error('Polling timed out')
    await wait(intervalMs, signal)
  }
}
