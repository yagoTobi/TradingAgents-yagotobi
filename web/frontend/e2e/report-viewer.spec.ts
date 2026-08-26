import { test, expect } from '@playwright/test'

// ---------------------------------------------------------------------------
// Fixtures
// ---------------------------------------------------------------------------

const TICKER = 'AAPL'
const TRADE_DATE = '2024-01-15'
const REPORT_URL = `/tradingagents/report/${TICKER}/${TRADE_DATE}`

const GFM_CONTENT = `# Market Report

| Symbol | Price  | Change |
|--------|--------|--------|
| AAPL   | 185.5  | +1.2%  |
| SPY    | 475.0  | +0.3%  |

\`\`\`python
price = 185.5
print(f"Current price: {price}")
\`\`\`
`

const MALFORMED_CONTENT = `# Market Report (Malformed Table)

| Bad header only
| -- unclosed row

This paragraph should still render after the broken table.

Normal text content continues here.
`

function makeReportBody(marketReport: string) {
  return JSON.stringify({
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
      company_of_interest: TICKER,
      trade_date: TRADE_DATE,
      market_report: marketReport,
      sentiment_report: '# Sentiment\nBullish sentiment detected.',
      investment_debate_state: {
        bull_history: 'Strong fundamentals.',
        bear_history: 'Macro risk remains.',
      },
      trader_investment_decision: '# Trader Plan\nAccumulate on dips.',
      final_trade_decision: `# Portfolio Manager\n**Rating**: Buy\n\nConviction: high.`,
      risk_debate_state: {
        aggressive_history: 'Full position.',
        conservative_history: 'Half position.',
        neutral_history: 'Gradual accumulation.',
        judge_decision: 'Approved.',
      },
      meta: { decision: 'Buy' },
    },
  })
}

function mockRoutes(page: import('@playwright/test').Page, marketReport: string) {
  return Promise.all([
    page.route('**/api/reports/by-key/**', (route) =>
      route.fulfill({ status: 200, contentType: 'application/json', body: makeReportBody(marketReport) }),
    ),
    page.route('**/api/reports/**/card', (route) =>
      route.fulfill({ status: 404, body: 'not found' }),
    ),
    page.route('**/api/config/defaults', (route) =>
      route.fulfill({
        status: 200, contentType: 'application/json',
        body: JSON.stringify({ llm_provider: 'openai', deep_think_llm: 'gpt-4o', quick_think_llm: 'gpt-4o-mini' }),
      }),
    ),
  ])
}

// ---------------------------------------------------------------------------
// QA HAPPY — mocked report, three outline clicks, table + hljs present
// ---------------------------------------------------------------------------
test.describe('ReportViewerPage QA HAPPY', () => {
  test('light mode — three outline clicks, GFM table and hljs code present', async ({ page, context }, testInfo) => {
    await context.addInitScript(() => localStorage.setItem('theme', 'light'))
    await mockRoutes(page, GFM_CONTENT)
    await page.goto(REPORT_URL)

    // Wait for report to load
    await expect(page.getByTestId('report-outline')).toBeVisible({ timeout: 10_000 })
    await expect(page.getByRole('heading', { name: TICKER })).toBeVisible()

    // Click 1: Market Analyst — section with GFM table + code block
    await page.getByTestId('report-outline').getByText('Market Analyst').click()
    await expect(page.getByTestId('report-content')).toContainText('Market Analyst')

    // GFM table rendered
    await expect(page.locator('table').first()).toBeVisible()

    // highlight.js code classes present
    await expect(page.locator('[class*="hljs"]').first()).toBeVisible()

    // Click 2: Research Debate — debate view activates
    await page.getByTestId('report-outline').getByText('Research Debate').click()
    await expect(page.getByText('Bull Researcher')).toBeVisible()

    // Click 3: Portfolio Manager — switches back to markdown
    await page.getByTestId('report-outline').getByText('Portfolio Manager').click()
    await expect(page.getByTestId('report-content')).toContainText('Portfolio Manager')

    await page.screenshot({ path: testInfo.outputPath('qa-happy-light.png') })
  })

  test('dark mode — outline activates sections and report renders', async ({ page, context }, testInfo) => {
    await context.addInitScript(() => localStorage.setItem('theme', 'dark'))
    await mockRoutes(page, GFM_CONTENT)
    await page.goto(REPORT_URL)

    await expect(page.getByTestId('report-outline')).toBeVisible({ timeout: 10_000 })

    // Click Market Analyst — GFM table still renders in dark mode
    await page.getByTestId('report-outline').getByText('Market Analyst').click()
    await expect(page.locator('table').first()).toBeVisible()

    await page.screenshot({ path: testInfo.outputPath('qa-happy-dark.png') })
  })
})

// ---------------------------------------------------------------------------
// QA FAILURE — malformed table: page renders rest of content, does not blank
// ---------------------------------------------------------------------------
test.describe('ReportViewerPage QA FAILURE (malformed table resilience)', () => {
  test('renders remaining report content when markdown contains a malformed table', async ({ page, context }, testInfo) => {
    await context.addInitScript(() => localStorage.setItem('theme', 'light'))
    await mockRoutes(page, MALFORMED_CONTENT)
    await page.goto(REPORT_URL)

    await expect(page.getByTestId('report-outline')).toBeVisible({ timeout: 10_000 })

    // Navigate to Market Analyst section with the malformed table
    await page.getByTestId('report-outline').getByText('Market Analyst').click()

    // Page must NOT blank — paragraph after the broken table renders
    await expect(
      page.getByText('This paragraph should still render after the broken table.'),
    ).toBeVisible()

    // Company heading and section structure still visible
    await expect(page.getByRole('heading', { name: TICKER })).toBeVisible()
    await expect(page.getByTestId('report-outline')).toBeVisible()

    await page.screenshot({
      path: testInfo.outputPath('qa-failure-malformed.png'),
    })
  })
})
