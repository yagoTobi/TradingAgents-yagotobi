import { pollUntil } from '../polling'

it('polls until the public terminal predicate accepts a result', async () => {
  interface Status {
    status: string
    value?: number
  }
  const load = vi.fn()
    .mockResolvedValueOnce({ status: 'queued' })
    .mockResolvedValueOnce({ status: 'running' })
    .mockResolvedValueOnce({ status: 'done', value: 42 })

  const result = await pollUntil<Status>({
    load,
    isTerminal: (value) => value.status === 'done',
    intervalMs: 1,
    timeoutMs: 100,
  })

  expect(result).toEqual({ status: 'done', value: 42 })
  expect(load).toHaveBeenCalledTimes(3)
})

it('stops before the next request when its signal is aborted', async () => {
  const controller = new AbortController()
  const load = vi.fn().mockImplementation(async () => {
    controller.abort()
    return { status: 'running' }
  })

  await expect(
    pollUntil({
      load,
      isTerminal: () => false,
      intervalMs: 1,
      timeoutMs: 100,
      signal: controller.signal,
    }),
  ).rejects.toMatchObject({ name: 'AbortError' })
  expect(load).toHaveBeenCalledOnce()
})
