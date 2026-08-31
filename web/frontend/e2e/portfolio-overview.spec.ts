import { expect, test, type Page } from '@playwright/test'

const WINDOWS = {
  '5d': null,
  '2w': null,
  '1m': null,
  '3m': null,
  '6m': null,
  ytd: null,
  '1y': null,
  '3y': null,
  '5y': null,
}

const PORTFOLIO = {
  reconciled: true,
  account_id: 'U-E2E',
  as_of_date: '2026-08-24',
  nav_eur: 10_000,
  nav_basis: 'market',
  nav_degraded: false,
  cash: {
    by_currency: [{ currency: 'EUR', amount: 1_000 }],
    base_currency: 'EUR',
    total_base: 1_000,
    basis: 'confident',
    degraded_currencies: [],
  },
  positions: [
    {
      symbol: 'MSFT',
      name: 'Microsoft Corp',
      instrument_key: 'US5949181045',
      isin: 'US5949181045',
      analyst_ticker: 'MSFT',
      ticker_unverified: false,
      asset_class: 'Equity',
      sector: 'Technology',
      currency: 'USD',
      listing_exchange: 'NASDAQ',
      quantity: 10,
      avg_cost_base: 500,
      value: 6_000,
      value_basis: 'market',
      weight_pct: 60,
      realized_pnl_ytd_base: 0,
      unrealized_pnl_base: 1_000,
      first_bought: '2025-08-24',
      lots: [],
      subcategory: {
        id: 1,
        label: 'Global Core Equity',
        color_hex: '#3366cc',
      },
    },
    {
      symbol: 'AAPL',
      name: 'Apple Inc',
      instrument_key: 'US0378331005',
      isin: 'US0378331005',
      analyst_ticker: 'AAPL',
      ticker_unverified: false,
      asset_class: 'Equity',
      sector: 'Technology',
      currency: 'USD',
      listing_exchange: 'NASDAQ',
      quantity: 10,
      avg_cost_base: 320,
      value: 3_000,
      value_basis: 'market',
      weight_pct: 30,
      realized_pnl_ytd_base: 0,
      unrealized_pnl_base: -200,
      first_bought: '2025-08-24',
      lots: [],
      subcategory: {
        id: 1,
        label: 'Global Core Equity',
        color_hex: '#3366cc',
      },
    },
  ],
  allocation_by_asset_class: [
    { asset_class: 'Equity', value: 9_000, weight_pct: 90 },
  ],
  allocation_by_sector: [
    { sector: 'Technology', value: 9_000, weight_pct: 90 },
  ],
  allocation_by_subcategory: [
    {
      id: 1,
      label: 'Global Core Equity',
      color_hex: '#3366cc',
      value: 9_000,
      weight_pct: 90,
    },
  ],
  closed_history: {
    matching_rule: 'FIFO',
    view: 'management',
    closed_positions: [],
    unmatched_count: 0,
    available: true,
    reason: null,
  },
}

async function stubPortfolio(page: Page) {
  await page.route('**/api/portfolio/refresh', (route) =>
    route.fulfill({
      status: 200,
      json: { available: false, reason: 'E2E fixture' },
    }),
  )
  await page.route('**/api/portfolio/subcategories', (route) =>
    route.fulfill({
      status: 200,
      json: {
        subcategories: [{
          id: 1,
          label: 'Global Core Equity',
          color_hex: '#3366cc',
          sort_order: 0,
          is_seed: 1,
          deletable: 0,
        }],
      },
    }),
  )
  await page.route('**/api/portfolio/returns/batch', (route) =>
    route.fulfill({
      status: 200,
      json: {
        items: [
          {
            key: 'US5949181045',
            ticker: 'MSFT',
            as_of: '2026-08-24',
            latest_close: 600,
            windows: {
              ...WINDOWS,
              '1m': { pct: 4.2, start_date: '2026-07-24', start_close: 575 },
            },
          },
          {
            key: 'US0378331005',
            ticker: 'AAPL',
            as_of: '2026-08-24',
            latest_close: 300,
            windows: {
              ...WINDOWS,
              '1m': { pct: -2.1, start_date: '2026-07-24', start_close: 306 },
            },
          },
        ],
      },
    }),
  )
  await page.route('**/api/portfolio', (route) =>
    route.fulfill({ status: 200, json: PORTFOLIO }),
  )
}

test('portfolio overview charts use ECharts, preserve sizing and support holding click-through', async ({ page }) => {
  await stubPortfolio(page)
  await page.setViewportSize({ width: 1600, height: 1000 })
  await page.goto('/')

  const holdingControl = page.getByText('Holding', { exact: true })
  await expect(holdingControl).toBeVisible()

  const allocationSurface = page.getByTestId('portfolio-allocation-echart')
  const heatmapSurface = page.getByTestId('portfolio-performance-echart')
  await expect(allocationSurface).toHaveAttribute('data-chart-engine', 'echarts')
  await expect(heatmapSurface).toHaveAttribute('data-chart-engine', 'echarts')

  const [allocationBox, heatmapBox] = await Promise.all([
    allocationSurface.boundingBox(),
    heatmapSurface.boundingBox(),
  ])
  expect(allocationBox).not.toBeNull()
  expect(heatmapBox).not.toBeNull()
  expect(Math.abs(allocationBox!.height - heatmapBox!.height)).toBeLessThanOrEqual(1)

  await expect(
    page.getByLabel('Allocation by subcategory')
      .getByText('Global Core Equity', { exact: true }),
  ).toBeVisible()
  const allocationLegend = page.getByLabel('Allocation by subcategory')
  await allocationLegend.getByRole('button', { name: 'Global Core Equity' }).click()
  await expect(page.getByTestId('portfolio-allocation-chart')).toHaveAttribute(
    'data-selected-slice',
    'Global Core Equity',
  )
  await expect(
    allocationSurface.locator('svg text').filter({ hasText: /^GCE$/ }).last(),
  ).toBeVisible()
  await expect(
    allocationSurface.locator('svg text').filter({ hasText: /^MSFT$/ }).last(),
  ).toBeVisible()
  await expect(
    allocationSurface.locator('svg text').filter({ hasText: /^AAPL$/ }).last(),
  ).toBeVisible()

  await holdingControl.click()
  await expect(heatmapSurface).toHaveAttribute(
    'aria-label',
    'Portfolio performance treemap for Holding',
  )

  const msftTileLabel = heatmapSurface
    .locator('svg text')
    .filter({ hasText: /^MSFT$/ })
    .last()
  await expect(msftTileLabel).toBeVisible()
  await msftTileLabel.click()
  await expect(page).toHaveURL(/\/portfolio\/instrument\/US5949181045$/)
})
