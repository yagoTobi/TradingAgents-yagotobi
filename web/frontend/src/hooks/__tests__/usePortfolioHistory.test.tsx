import { renderHook, waitFor } from '@testing-library/react'
import {
  clearPortfolioHistoryCache,
  usePortfolioHistory,
} from '../usePortfolioHistory'

beforeEach(() => {
  clearPortfolioHistoryCache()
})

afterEach(() => {
  vi.restoreAllMocks()
})

describe('usePortfolioHistory', () => {
  it('loads history with the requested ticker, start date, and ISIN', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        points: [{ date: '2026-01-02', close: 123.45 }],
      }),
    } as Response)
    vi.stubGlobal('fetch', fetchMock)

    const { result } = renderHook(() => usePortfolioHistory({
      ticker: 'AAPL',
      from: '2026-01-01',
      isin: 'US0378331005',
    }))

    await waitFor(() => expect(result.current.points).toHaveLength(1))
    expect(result.current.failed).toBe(false)
    expect(String(fetchMock.mock.calls[0]?.[0])).toContain(
      'ticker=AAPL&from=2026-01-01&isin=US0378331005',
    )
  })

  it('reuses successful history across consumers until the cache is cleared', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        points: [{ date: '2026-01-02', close: 123.45 }],
      }),
    } as Response)
    vi.stubGlobal('fetch', fetchMock)

    const first = renderHook(() => usePortfolioHistory({ ticker: 'AAPL' }))
    await waitFor(() => expect(first.result.current.points).toHaveLength(1))
    first.unmount()

    const second = renderHook(() => usePortfolioHistory({ ticker: 'AAPL' }))
    await waitFor(() => expect(second.result.current.points).toHaveLength(1))
    expect(fetchMock).toHaveBeenCalledTimes(1)
    second.unmount()

    clearPortfolioHistoryCache()
    const third = renderHook(() => usePortfolioHistory({ ticker: 'AAPL' }))
    await waitFor(() => expect(third.result.current.points).toHaveLength(1))
    expect(fetchMock).toHaveBeenCalledTimes(2)
  })

  it('exposes a failed empty state for non-abort errors', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('offline')))

    const { result } = renderHook(() => usePortfolioHistory({ ticker: 'AAPL' }))

    await waitFor(() => expect(result.current.failed).toBe(true))
    expect(result.current.points).toEqual([])
  })
})
