import { test, expect } from '@playwright/test'

// ---------------------------------------------------------------------------
// Mock SSE event sequences
// ---------------------------------------------------------------------------
const SSE_JOB = 'job-qa-t25'
const SSE_FAIL_JOB = 'job-qa-t25-fail'

const SSE_EVENTS = [
  { type: 'agent_status', payload: { agent: 'Market Analyst', status: 'in_progress' } },
  {
    type: 'message',
    payload: {
      timestamp: '2024-01-15T10:00:00Z',
      msg_type: 'Agent',
      content: 'Analyzing NVDA market data…',
    },
  },
  {
    type: 'tool_call',
    payload: {
      timestamp: '2024-01-15T10:01:00Z',
      tool_name: 'get_stock_fundamentals',
      args: 'NVDA,2024-01-15',
    },
  },
  {
    type: 'report_update',
    payload: {
      section: 'market_report',
      title: 'Market Analysis',
      content: '# NVDA Market Analysis\n\nStrong upward momentum with high volume.',
      is_final: false,
    },
  },
  {
    type: 'debate_update',
    payload: {
      team: 'research',
      round: 1,
      total_rounds: 2,
      bull: 'NVDA has strong AI tailwinds.',
      bear: 'Valuation is stretched.',
      manager: null,
      latest_speaker: 'bull',
      is_final: false,
    },
  },
  {
    type: 'stats_update',
    payload: {
      llm_calls_delta: 8,
      tool_calls_delta: 5,
      tokens_in_delta: 3000,
      tokens_out_delta: 1200,
      cost_delta: 0.03,
      elapsed_seconds: 60,
    },
  },
  { type: 'analysis_complete', payload: { decision: 'Buy' } },
  { type: 'stream_end', payload: {} },
]

function buildSSEBody(events: object[]): string {
  return events.map((e) => `data: ${JSON.stringify(e)}\n\n`).join('')
}

// ---------------------------------------------------------------------------
// QA HAPPY — mocked SSE stream drives progress and messages
// Note: no LLM API keys are available in this environment.
//       The SSE stream itself is mocked with all 9 event types in the exact
//       shape that sse_handler.py / router_jobs.py produces.
//       See issues.md for mock rationale.
// ---------------------------------------------------------------------------
test.describe('DashboardPage QA HAPPY (mocked SSE — no LLM keys)', () => {
  test.beforeEach(async ({ page }) => {
    await page.route(`**/api/analysis/${SSE_JOB}/stream`, (route) =>
      route.fulfill({
        status: 200,
        headers: { 'Content-Type': 'text/event-stream', 'Cache-Control': 'no-cache' },
        body: buildSSEBody(SSE_EVENTS),
      }),
    )
  })

  test('light mode — stream drives agent progress and messages', async ({ page, context }, testInfo) => {
    await context.addInitScript(() => localStorage.setItem('theme', 'light'))
    await page.goto(`/tradingagents/dashboard/${SSE_JOB}`)

    // Assert messages stream in
    await expect(page.getByText('Analyzing NVDA market data…')).toBeVisible({ timeout: 10_000 })

    // Assert report tab appeared (report_update event)
    // Tab renders as <button aria-label="..."> — no role="tab"
    await expect(page.getByRole('button', { name: /Market Analysis/i })).toBeVisible()

    // Assert decision badge appeared (analysis_complete event)
    await expect(page.getByText('BUY')).toBeVisible()

    // Screenshot mid-stream (all events processed by the time assertions pass)
    await page.screenshot({
      path: testInfo.outputPath('qa-happy-light.png'),
      fullPage: false,
    })
  })

  test('dark mode — stream drives agent progress and messages', async ({ page, context }, testInfo) => {
    await context.addInitScript(() => localStorage.setItem('theme', 'dark'))
    await page.goto(`/tradingagents/dashboard/${SSE_JOB}`)

    await expect(page.getByText('Analyzing NVDA market data…')).toBeVisible({ timeout: 10_000 })
    await expect(page.getByText('BUY')).toBeVisible()

    await page.screenshot({
      path: testInfo.outputPath('qa-happy-dark.png'),
      fullPage: false,
    })
  })
})

// ---------------------------------------------------------------------------
// QA FAILURE — SSE connection aborted → Banner [A:Banner] must appear
// ---------------------------------------------------------------------------
test.describe('DashboardPage QA FAILURE (SSE connection lost)', () => {
  test('surfaces connection-lost Banner rather than silently freezing', async ({ page, context }, testInfo) => {
    await context.addInitScript(() => localStorage.setItem('theme', 'light'))

    // Abort the SSE request so EventSource fires onerror
    await page.route(`**/api/analysis/${SSE_FAIL_JOB}/stream`, (route) => route.abort())

    await page.goto(`/tradingagents/dashboard/${SSE_FAIL_JOB}`)

    // Banner [A:Banner] must surface the connection-lost message
    await expect(page.getByText(/Connection lost/i)).toBeVisible({ timeout: 20_000 })

    await page.screenshot({
      path: testInfo.outputPath('qa-failure.png'),
      fullPage: false,
    })
  })
})
