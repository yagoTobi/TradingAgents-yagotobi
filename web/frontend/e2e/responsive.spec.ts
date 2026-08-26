import { test, expect, type Page } from '@playwright/test'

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

const WATCHLIST_ENTRY = {
  watchlist_id: 1,
  instrument_key: 'AAPL-STK-USD',
  symbol: 'AAPL',
  isin: null,
  subcategory_id: 0,
  thesis_note: 'Regression test entry',
  trigger_price: null,
  trigger_direction: null,
  created_at: 1_700_000_000,
  updated_at: 1_700_000_000,
  archived_at: null,
}

/** Stub all portfolio and config API routes used across tests. */
async function stubRoutes(page: Page) {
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
  await page.route('**/api/portfolio/watchlist', (route) =>
    route.fulfill({ status: 200, json: { entries: [] } }),
  )
  await page.route('**/api/portfolio/returns**', (route) =>
    route.fulfill({ status: 200, json: { latest_close: null, windows: {} } }),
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
}

test('responsive layout: 4-viewport matrix — overflow, full-width content, column proportion, no header overlap', async ({ page }) => {
  await stubRoutes(page)

  for (const { width, height } of VIEWPORTS) {
    await page.setViewportSize({ width, height })
    await page.goto('/')
    await expect(page.getByTestId('portfolio-page')).toBeVisible()
    await expect(page.getByText('Apple Inc.')).toBeVisible({ timeout: 10_000 })

    // (a) No horizontal overflow
    const scrollW = await page.evaluate(() => document.documentElement.scrollWidth)
    const clientW = await page.evaluate(() => document.documentElement.clientWidth)
    expect(scrollW).toBeLessThanOrEqual(clientW)

    // (b) Portfolio content keeps using the available width at wide viewports.
    if (width >= 1920) {
      const contentWidth = await page.getByTestId('portfolio-content').evaluate((element) => {
        return element.getBoundingClientRect().width
      })
      expect(contentWidth).toBeGreaterThan(1110)
      expect(contentWidth).toBeLessThanOrEqual(width)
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

test('action columns: Holdings and Watchlist buttons fit without clipping at 1280×800', async ({ page }) => {
  await stubRoutes(page)
  // Override watchlist stub to return one entry so the table renders buttons.
  await page.route('**/api/portfolio/watchlist', (route) =>
    route.fulfill({ status: 200, json: { entries: [WATCHLIST_ENTRY] } }),
  )
  await page.route('**/api/portfolio/returns**', (route) =>
    route.fulfill({ status: 200, json: { latest_close: 150.0, windows: {} } }),
  )

  await page.setViewportSize({ width: 1280, height: 800 })
  await page.goto('/')
  await expect(page.getByTestId('portfolio-page')).toBeVisible()
  await expect(page.getByText('Apple Inc.')).toBeVisible({ timeout: 10_000 })

  // Holdings: "Analyse →" button must not overflow its <td>.
  const holdingsResult = await page.evaluate(() => {
    const btn = document.querySelector(
      'table[aria-label="Portfolio holdings"] button[aria-label^="Analyse"]',
    ) as HTMLElement | null
    if (!btn) return null
    const td = btn.closest('td') as HTMLElement | null
    if (!td) return null
    return {
      btnWidth: btn.getBoundingClientRect().width,
      tdWidth: td.getBoundingClientRect().width,
    }
  })
  expect(holdingsResult).not.toBeNull()
  expect(holdingsResult!.btnWidth).toBeLessThanOrEqual(holdingsResult!.tdWidth)

  // Watchlist: all 5 action buttons' combined content must fit inside their <td>.
  await page.getByTestId('tab-watchlist').click()
  await page.waitForTimeout(400)

  const watchlistResult = await page.evaluate(() => {
    const table = document.querySelector('table[aria-label="Watchlist"]') as HTMLElement | null
    if (!table) return null
    const tds = Array.from(table.querySelectorAll('tbody td')) as HTMLElement[]
    const actionsTd = tds.find((td) => td.querySelectorAll('button').length >= 4) ?? null
    if (!actionsTd) return null
    return {
      scrollWidth: actionsTd.scrollWidth,
      tdWidth: Math.round(actionsTd.getBoundingClientRect().width),
    }
  })
  expect(watchlistResult).not.toBeNull()
  expect(watchlistResult!.scrollWidth).toBeLessThanOrEqual(watchlistResult!.tdWidth + 1)
})
