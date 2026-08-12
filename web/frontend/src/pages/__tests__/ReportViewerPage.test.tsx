/// <reference types="@testing-library/jest-dom" />
import { render, screen, waitFor, fireEvent, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { ThemeProvider } from '../../context/ThemeContext'
import ReportViewerPage from '../ReportViewerPage'

// ---------------------------------------------------------------------------
// Fixtures
// ---------------------------------------------------------------------------

// GFM markdown with table and code block — feeds the todo-4 regression gate
const GFM_CONTENT = `# Market Report

| Symbol | Price | Change |
|--------|-------|--------|
| AAPL   | 185.5 | +1.2%  |

\`\`\`python
price = 185.5
print(f"Current price: {price}")
\`\`\`
`

const MOCK_RESPONSE = {
  run_id: 'test-run-26',
  summary: {
    llm_provider: 'openai',
    deep_think_llm: 'gpt-4o',
    quick_think_llm: 'gpt-4o-mini',
    duration_seconds: 90,
    completed_at: 1705329600,
    llm_calls: 35,
    tokens_in: 40000,
    tokens_out: 10000,
    cost_usd: 0.75,
    price_target: 195,
    horizon_raw: '3-6 months',
  },
  state: {
    company_of_interest: 'AAPL',
    trade_date: '2024-01-15',
    market_report: GFM_CONTENT,
    sentiment_report: '# Sentiment\nBullish sentiment detected.',
    investment_debate_state: {
      bull_history: 'Strong fundamentals.',
      bear_history: 'Macro risk remains.',
    },
    trader_investment_decision: '# Trader Plan\nAccumulate on dips.',
    final_trade_decision: '# Portfolio Manager\n**Rating**: Buy\n\nConviction: high.',
    risk_debate_state: {
      aggressive_history: 'Full position.',
      conservative_history: 'Half position.',
      neutral_history: 'Gradual accumulation.',
      judge_decision: 'Approved.',
    },
    meta: { decision: 'Buy' },
  },
}

// ---------------------------------------------------------------------------
// Test infrastructure
// ---------------------------------------------------------------------------

const matchMediaStub = (query: string) => ({
  matches: false, media: query, onchange: null,
  addListener: () => {}, removeListener: () => {},
  addEventListener: () => {}, removeEventListener: () => {},
  dispatchEvent: () => false,
})

function renderReportViewer(
  initialEntry = '/tradingagents/report/AAPL/2024-01-15',
) {
  return render(
    <ThemeProvider>
      <MemoryRouter initialEntries={[initialEntry]}>
        <Routes>
          <Route path="/tradingagents/report/run/:runId" element={<ReportViewerPage />} />
          <Route path="/tradingagents/report/:ticker/:tradeDate" element={<ReportViewerPage />} />
          <Route path="/tradingagents" element={<div>Setup</div>} />
        </Routes>
      </MemoryRouter>
    </ThemeProvider>,
  )
}

beforeEach(() => {
  Object.defineProperty(window, 'matchMedia', { writable: true, value: matchMediaStub })
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (url: RequestInfo | URL) => {
    const urlStr = String(url)
    if (urlStr.includes('/api/reports/by-key/')) {
      return new Response(JSON.stringify(MOCK_RESPONSE), { status: 200 })
    }
    if (urlStr.includes('/card')) {
      return new Response('null', { status: 200 })
    }
    if (urlStr.includes('/api/config/defaults')) {
      return new Response(
        JSON.stringify({ llm_provider: 'openai', deep_think_llm: 'gpt-4o', quick_think_llm: 'gpt-4o-mini' }),
        { status: 200 },
      )
    }
    return new Response('Not found', { status: 404 })
  })
})

afterEach(() => {
  vi.restoreAllMocks()
})

// ---------------------------------------------------------------------------
// Test 1: Outline [A:Outline] lists every populated section + clicking activates
// ---------------------------------------------------------------------------
describe('ReportViewerPage — Outline [A:Outline] navigation', () => {
  it('lists all populated report sections and clicking an entry activates it', async () => {
    renderReportViewer()

    // Wait for report to load — outline panel appears
    await waitFor(() => expect(screen.getByTestId('report-outline')).toBeInTheDocument())

    const outline = screen.getByTestId('report-outline')

    // All populated section labels must appear in the outline
    expect(within(outline).getByText('Market Analyst')).toBeInTheDocument()
    expect(within(outline).getByText('Social Analyst')).toBeInTheDocument()
    expect(within(outline).getByText('Research Debate')).toBeInTheDocument()
    expect(within(outline).getByText('Trader Plan')).toBeInTheDocument()
    expect(within(outline).getByText('Portfolio Manager')).toBeInTheDocument()
    expect(within(outline).getByText('Risk Debate')).toBeInTheDocument()

    // Default active: Portfolio Manager (final_trade_decision)
    await waitFor(() => {
      expect(screen.getByTestId('report-content')).toHaveTextContent('Portfolio Manager')
    })

    // Click 'Market Analyst' in the outline → content switches
    fireEvent.click(within(outline).getByText('Market Analyst'))
    await waitFor(() => {
      expect(screen.getByTestId('report-content')).toHaveTextContent('Market Analyst')
    })

    // Click 'Research Debate' → debate view activates
    fireEvent.click(within(outline).getByText('Research Debate'))
    await waitFor(() => {
      expect(screen.getByTestId('report-content')).toHaveTextContent('Research Debate')
    })
  })
})

// ---------------------------------------------------------------------------
// Test 2: GFM + highlight regression (todo-4 gate) via page's rendered content
// ---------------------------------------------------------------------------
describe('ReportViewerPage — GFM + highlight regression [MarkdownRenderer todo-4 gate]', () => {
  it('renders GFM table, hljs syntax highlighting, and .prose wrapper in report body', async () => {
    renderReportViewer()

    await waitFor(() => expect(screen.getByTestId('report-outline')).toBeInTheDocument())

    // Navigate to Market Analyst which has GFM_CONTENT (table + code block)
    const outline = screen.getByTestId('report-outline')
    fireEvent.click(within(outline).getByText('Market Analyst'))

    await waitFor(() => {
      expect(screen.getByTestId('report-content')).toHaveTextContent('Market Analyst')
    })

    // GFM table rendered
    const reportContent = screen.getByTestId('report-content')
    const table = await within(reportContent).findByRole('table')
    expect(within(table).getByRole('columnheader', { name: 'Symbol' })).toBeInTheDocument()

    // highlight.js token classes present on code elements
    await waitFor(() => {
      expect(reportContent.querySelector('[class*="hljs"]')).toBeInTheDocument()
    })

    // .prose ancestor wraps the markdown output
    expect(table.closest('.prose')).not.toBeNull()
  })
})

describe('ReportViewerPage — canonical run identity and cloud artifacts', () => {
  it('loads the selected run by run_id and follows state_url when state is stored remotely', async () => {
    const cloudResponse = {
      ...MOCK_RESPONSE,
      state: null,
      state_url: 'https://artifacts.example/test-run-26/state.json',
    }
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => {
      const urlStr = String(url)
      if (urlStr.endsWith('/api/reports/test-run-26')) {
        return new Response(JSON.stringify(cloudResponse), { status: 200 })
      }
      if (urlStr === cloudResponse.state_url) {
        return new Response(JSON.stringify(MOCK_RESPONSE.state), { status: 200 })
      }
      if (urlStr.endsWith('/api/reports/test-run-26/card')) {
        return new Response('null', { status: 200 })
      }
      if (urlStr.includes('/api/config/defaults')) {
        return new Response(
          JSON.stringify({
            provider: 'openai',
            deep_think_llm: 'gpt-4o',
            quick_think_llm: 'gpt-4o-mini',
          }),
          { status: 200 },
        )
      }
      return new Response('Not found', { status: 404 })
    })

    renderReportViewer('/tradingagents/report/run/test-run-26')

    await waitFor(() => expect(screen.getByTestId('report-outline')).toBeInTheDocument())
    expect(fetchMock).toHaveBeenCalledWith('/api/reports/test-run-26', expect.anything())
    expect(fetchMock).toHaveBeenCalledWith(cloudResponse.state_url, expect.anything())
    expect(screen.queryByText('Loading report…')).not.toBeInTheDocument()
  })
})
