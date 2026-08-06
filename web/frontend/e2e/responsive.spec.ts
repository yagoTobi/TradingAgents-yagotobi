import { test, expect } from '@playwright/test'

const VIEWPORTS = [
  { width: 1280, height: 800 },
  { width: 1440, height: 900 },
  { width: 1920, height: 1080 },
  { width: 2560, height: 1440 },
]

const PORTFOLIO_DATA = {
  nav_eur: 52_000,
  nav_basis: 'market',
  as_of_date: '2024-01-15',
  reconciled: true,
  positions: [
    {
      symbol: 'AAPL',
      name: 'Apple Inc.',
      analyst_ticker: 'AAPL',
      asset_class: 'Equity',
      quantity: 10,
      avg_cost_base: 150,
      value: 1_850,
      weight_pct: 3.7,
      value_basis: 'market',
      realized_pnl_ytd_base: 200,
      subcategory: { id: 1, label: 'Tech', color_hex: '#0171E3' },
      listing_exchange: 'NASDAQ',
      ticker_unverified: false,
    },
  ],
  allocation_by_sector: [{ sector: 'Technology', value: 1_850 }],
  allocation_by_asset_class: [{ asset_class: 'Equity', value: 1_850 }],
}

test('responsive layout: 4-viewport matrix — overflow, max-width, column proportion, no header overlap', async ({ page }) => {
  await page.route('**/api/portfolio/refresh', (route) => {
    if (route.request().method() === 'GET') {
      return route.fulfill({ status: 200, json: { available: false, reason: 'not configured' } })
    }
    return route.fulfill({ status: 200, json: { job_id: 'refresh-1' } })
  })
  await page.route('**/api/portfolio/subcategories', (route) =>
    route.fulfill({ status: 200, json: { subcategories: [] } }),
  )
  await page.route('**/api/portfolio/closed-positions', (route) =>
    route.fulfill({ status: 200, json: { positions: [], unmatched_count: 0 } }),
  )
  await page.route('**/api/portfolio', (route) =>
    route.fulfill({ status: 200, json: PORTFOLIO_DATA }),
  )
  await page.route('**/api/config/defaults', (route) =>
    route.fulfill({ status: 200, json: { provider: 'openai', model: 'gpt-4' } }),
  )
  await page.route('**/api/config/models', (route) =>
    route.fulfill({ status: 200, json: { providers: [] } }),
  )

  for (const { width, height } of VIEWPORTS) {
    await page.setViewportSize({ width, height })
    await page.goto('/')
    await expect(page.getByTestId('portfolio-page')).toBeVisible()
    await expect(page.getByText('Apple Inc.')).toBeVisible({ timeout: 10_000 })

    // (a) No horizontal overflow
    const scrollW = await page.evaluate(() => document.documentElement.scrollWidth)
    const clientW = await page.evaluate(() => document.documentElement.clientWidth)
    expect(scrollW).toBeLessThanOrEqual(clientW)

    // (b) Max-width cap at wide viewports (1920+)
    if (width >= 1920) {
      const capW = await page.evaluate(() => {
        const el = document.querySelector('.mx-auto[style*="max-width"]')
        return el ? el.getBoundingClientRect().width : 0
      })
      expect(capW).toBeGreaterThan(0)
      expect(capW).toBeLessThanOrEqual(1110)
    }

    // (c) ClosedPositions table instrument column ≈ 28% of table width (±2pp)
    await page.getByTestId('tab-closed').click()
    await page.waitForTimeout(500)
    const result = await page.evaluate(() => {
      const table = document.querySelector('table')
      if (!table) return null
      const tableW = table.getBoundingClientRect().width
      const firstTh = table.querySelector('th')
      if (!firstTh || tableW === 0) return null
      return (firstTh.getBoundingClientRect().width / tableW) * 100
    })
    if (result !== null) {
      expect(result).toBeGreaterThanOrEqual(26)
      expect(result).toBeLessThanOrEqual(30)
    }

    // (d) No sticky-header text overlap
    const hasOverlap = await page.evaluate(() => {
      const headers = Array.from(document.querySelectorAll('thead th'))
      for (let i = 0; i < headers.length - 1; i++) {
        const a = headers[i].getBoundingClientRect()
        const b = headers[i + 1].getBoundingClientRect()
        if (a.right > b.left + 2) return true
      }
      return false
    })
    expect(hasOverlap).toBe(false)
  }
})
