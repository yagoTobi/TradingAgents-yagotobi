/// <reference types="@testing-library/jest-dom" />
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { ThemeProvider } from '../../../context/ThemeContext'
import RecentReports from '../RecentReports'

vi.mock('@astryxdesign/core/Timestamp', () => ({
  Timestamp: ({ value }: { value: string }) => <time>{value}</time>,
}))

function LocationProbe() {
  const location = useLocation()
  return <output data-testid="location">{location.pathname}</output>
}

function Wrapper({ children }: { children: React.ReactNode }) {
  return (
    <ThemeProvider>
      <MemoryRouter>
        {children}
        <LocationProbe />
      </MemoryRouter>
    </ThemeProvider>
  )
}

beforeEach(() => {
  Object.defineProperty(window, 'matchMedia', {
    writable: true,
    value: () => ({
      matches: false,
      media: '',
      onchange: null,
      addListener: () => {},
      removeListener: () => {},
      addEventListener: () => {},
      removeEventListener: () => {},
      dispatchEvent: () => false,
    }),
  })
})

afterEach(() => {
  vi.restoreAllMocks()
})

it('navigates to the selected report by run_id even when runs share ticker and date', async () => {
  vi.spyOn(globalThis, 'fetch').mockResolvedValue(
    new Response(
      JSON.stringify({
        reports: [
          {
            run_id: 'AAPL_2024-01-15_200',
            ticker: 'AAPL',
            trade_date: '2024-01-15',
            modified_at: 200,
            decision: 'Buy',
          },
          {
            run_id: 'AAPL_2024-01-15_100',
            ticker: 'AAPL',
            trade_date: '2024-01-15',
            modified_at: 100,
            decision: 'Hold',
          },
        ],
      }),
      { status: 200 },
    ),
  )

  render(<RecentReports />, { wrapper: Wrapper })

  const reports = await screen.findAllByText('AAPL')
  fireEvent.click(reports[1])

  await waitFor(() => {
    expect(screen.getByTestId('location')).toHaveTextContent(
      '/tradingagents/report/run/AAPL_2024-01-15_100',
    )
  })
})

it('shows a load error instead of hiding the recent analyses section', async () => {
  vi.spyOn(globalThis, 'fetch').mockResolvedValue(
    new Response(
      JSON.stringify({ detail: 'report index unavailable' }),
      { status: 503 },
    ),
  )

  render(<RecentReports />, { wrapper: Wrapper })

  expect(await screen.findByTestId('recent-reports-error')).toHaveTextContent(
    'Recent analyses could not be loaded',
  )
  expect(screen.queryByText('Recent Analyses')).not.toBeInTheDocument()
})
