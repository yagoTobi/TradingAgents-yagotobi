import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'

const ANALYTICS = {
  account_id: 'U12126276',
  base_currency: 'EUR',
  generated_at: '2026-08-29T12:00:00+01:00',
  clocks: {
    account_history_start: '2025-01-01',
    active_program_start: '2025-09-30',
    mandate_effective_from: '2026-08-29',
  },
  performance: {
    available: true,
    from_date: '2024-12-31',
    to_date: '2026-08-28',
    opening_nav: 1_102_417.09,
    ending_nav: 10_599_330.12,
    net_external_contributions: 8_731_332.04,
    net_investment_result: 765_580.99,
    twr: 0.088938275,
    xirr: 0.10079833,
    annualized_volatility: 0.071,
    downside_volatility: 0.041,
    max_drawdown: -0.058,
    series: [
      { date: '2024-12-31', nav: 1_102_417.09 },
      { date: '2025-06-30', nav: 4_300_000 },
      { date: '2025-12-31', nav: 8_058_227.98 },
      { date: '2026-08-28', nav: 10_599_330.12 },
    ],
  },
  attribution: [
    { label: 'Market movement', value: 675_953.44 },
    { label: 'Dividends', value: 69_294.38 },
    { label: 'Interest', value: 38_300.58 },
    { label: 'Withholding tax', value: -8_062.19 },
    { label: 'Commissions', value: -14_167.44 },
  ],
  official_periods: [],
  risk: {
    top_positions: [
      { symbol: 'FLOW', value: 1_500_000, weight: 0.15 },
      { symbol: 'BRK B', value: 1_100_000, weight: 0.11 },
      { symbol: 'ACOMO', value: 900_000, weight: 0.09 },
    ],
    top_5_weight: 0.52,
    hhi: 0.074,
    currency_proxy: [
      { currency: 'EUR', value: 4_500_000, weight: 0.45 },
      { currency: 'USD', value: 3_700_000, weight: 0.37 },
      { currency: 'HKD', value: 1_800_000, weight: 0.18 },
    ],
    currency_methodology: 'Instrument currency proxy; underlying revenue exposure is not available from IBKR Flex.',
    return_statistics: {},
  },
  mandate: {
    mandate_id: 'mandate-2026-08-29-v1',
    version_label: 'M-2026-08-29-v1',
    status: 'active',
    effective_from: '2026-08-29',
    objective: 'Long-term real capital growth using a EUR-based core-satellite portfolio.',
    base_currency: 'EUR',
    benchmark: 'Custom policy benchmark; constituent weights pending.',
    time_horizon: 'Multi-year',
    liquidity_needs: 'No current distributions; retain the policy cash floor.',
    drawdown_tolerance: 'Review material breaches.',
    exclusions: ['Structural leverage', 'Short selling'],
    notes: '',
    rules: [{
      rule_id: 'cash',
      rule_key: 'cash',
      label: 'Cash / liquidity',
      rule_type: 'allocation',
      minimum_percent: 10,
      target_percent: 11,
      maximum_percent: 12,
      review_above_percent: null,
      approval_above_percent: null,
      mapped_subcategory_ids: [9],
      notes: '',
      sort_order: 10,
    }],
  },
  mandate_compliance: {
    available: true,
    as_of_date: '2026-08-28',
    mapping_coverage: 0.96,
    rules: [
      {
        rule_key: 'cash',
        label: 'Cash / liquidity',
        actual_percent: 10.8,
        minimum_percent: 10,
        target_percent: 11,
        maximum_percent: 12,
        review_above_percent: null,
        approval_above_percent: null,
        status: 'within',
        detail: null,
      },
      {
        rule_key: 'single-position',
        label: 'Individual position',
        actual_percent: 15,
        minimum_percent: 1,
        target_percent: 1.25,
        maximum_percent: 2.5,
        review_above_percent: 1.5,
        approval_above_percent: 2.5,
        status: 'above',
        detail: 'FLOW',
      },
    ],
  },
  backcast: {
    available: false,
    horizon_years: 3,
    methodology: 'Loaded on demand.',
    reason: 'Not loaded.',
  },
  data_quality: {
    latest_nav_date: '2026-08-28',
    nav_observations: 433,
    cash_flow_rows: 321,
    official_period_rows: 2,
    issues: [{
      code: 'currency-proxy',
      severity: 'info',
      message: 'Currency risk currently uses instrument currency, not underlying revenue exposure.',
    }],
    recent_pulls: [],
  },
}

const PORTFOLIO = {
  reconciled: true,
  account_id: 'U12126276',
  as_of_date: '2026-08-28',
  holdings_basis: 'broker',
  nav_eur: 10_599_330.12,
  nav_basis: 'market',
  nav_degraded: false,
  cash: {
    by_currency: [{ currency: 'EUR', amount: 1_899_330.12 }],
    base_currency: 'EUR',
    total_base: 1_899_330.12,
    basis: 'confident',
    degraded_currencies: [],
  },
  positions: [
    {
      symbol: 'FLOW',
      name: 'Flow Traders',
      instrument_key: 'NL0011279492',
      isin: 'NL0011279492',
      analyst_ticker: 'FLOW.AS',
      ticker_unverified: false,
      asset_class: 'STK',
      sector: 'Financial Services',
      currency: 'EUR',
      listing_exchange: 'AEB',
      quantity: 100,
      avg_cost_base: 20_000,
      value: 3_000_000,
      value_basis: 'market',
      weight_pct: 34.4828,
      realized_pnl_ytd_base: 0,
      unrealized_pnl_base: 120_000,
      first_bought: '2025-01-01',
      lots: [],
      subcategory: {
        id: 1,
        label: 'Global Core Equity',
        color_hex: '#3366cc',
      },
    },
    {
      symbol: 'ACOMO',
      name: 'Amsterdam Commodities',
      instrument_key: 'NL0000313286',
      isin: 'NL0000313286',
      analyst_ticker: 'ACOMO.AS',
      ticker_unverified: false,
      asset_class: 'STK',
      sector: 'Consumer Defensive',
      currency: 'EUR',
      listing_exchange: 'AEB',
      quantity: 100,
      avg_cost_base: 18_000,
      value: 2_000_000,
      value_basis: 'market',
      weight_pct: 22.9885,
      realized_pnl_ytd_base: 0,
      unrealized_pnl_base: 90_000,
      first_bought: '2025-01-01',
      lots: [],
      subcategory: {
        id: 1,
        label: 'Global Core Equity',
        color_hex: '#3366cc',
      },
    },
    {
      symbol: 'BRK B',
      name: 'Berkshire Hathaway',
      instrument_key: 'US0846707026',
      isin: 'US0846707026',
      analyst_ticker: 'BRK-B',
      ticker_unverified: false,
      asset_class: 'STK',
      sector: 'Financial Services',
      currency: 'USD',
      listing_exchange: 'NYSE',
      quantity: 100,
      avg_cost_base: 15_000,
      value: 1_800_000,
      value_basis: 'market',
      weight_pct: 20.6897,
      realized_pnl_ytd_base: 0,
      unrealized_pnl_base: 75_000,
      first_bought: '2025-01-01',
      lots: [],
      subcategory: {
        id: 2,
        label: 'Quality Compounders',
        color_hex: '#cc9933',
      },
    },
    {
      symbol: 'CHL',
      name: 'China Mobile',
      instrument_key: 'HK0941009539',
      isin: 'HK0941009539',
      analyst_ticker: '0941.HK',
      ticker_unverified: false,
      asset_class: 'STK',
      sector: 'Communication Services',
      currency: 'HKD',
      listing_exchange: 'SEHK',
      quantity: 100,
      avg_cost_base: 12_000,
      value: 1_200_000,
      value_basis: 'market',
      weight_pct: 13.7931,
      realized_pnl_ytd_base: 0,
      unrealized_pnl_base: 60_000,
      first_bought: '2025-01-01',
      lots: [],
      subcategory: {
        id: 3,
        label: 'Emerging Markets',
        color_hex: '#7c3aed',
      },
    },
    {
      symbol: 'FISV',
      name: 'Fiserv',
      instrument_key: 'US3377381088',
      isin: 'US3377381088',
      analyst_ticker: 'FISV',
      ticker_unverified: false,
      asset_class: 'STK',
      sector: 'Technology',
      currency: 'USD',
      listing_exchange: 'NYSE',
      quantity: 100,
      avg_cost_base: 7_000,
      value: 700_000,
      value_basis: 'market',
      weight_pct: 8.046,
      realized_pnl_ytd_base: 0,
      unrealized_pnl_base: 20_000,
      first_bought: '2025-01-01',
      lots: [],
      subcategory: {
        id: 2,
        label: 'Quality Compounders',
        color_hex: '#cc9933',
      },
    },
  ],
  allocation_by_asset_class: [
    { asset_class: 'STK', value: 8_700_000, weight_pct: 100 },
  ],
  allocation_by_sector: [
    { sector: 'Financial Services', value: 4_800_000, weight_pct: 55.1724 },
    { sector: 'Consumer Defensive', value: 2_000_000, weight_pct: 22.9885 },
    { sector: 'Communication Services', value: 1_200_000, weight_pct: 13.7931 },
    { sector: 'Technology', value: 700_000, weight_pct: 8.046 },
  ],
  allocation_by_subcategory: [
    {
      id: 1,
      label: 'Global Core Equity',
      color_hex: '#3366cc',
      value: 5_000_000,
      weight_pct: 57.4713,
    },
    {
      id: 2,
      label: 'Quality Compounders',
      color_hex: '#cc9933',
      value: 2_500_000,
      weight_pct: 28.7356,
    },
    {
      id: 3,
      label: 'Emerging Markets',
      color_hex: '#7c3aed',
      value: 1_200_000,
      weight_pct: 13.7931,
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

const BACKCAST = {
  available: true,
  account_id: 'U12126276',
  horizon_years: 3,
  from_date: '2023-08-29',
  to_date: '2026-08-28',
  total_return: 0.34,
  annualized_return: 0.102,
  max_drawdown: -0.16,
  coverage_weight: 0.94,
  reason: null,
  methodology: 'Hypothetical buy-and-hold backcast of today’s holdings and initial weights.',
  limitations: [
    'Survivorship bias: only today’s holdings are included.',
    'This is not the account’s actual historical performance.',
  ],
  excluded: [],
  series: [
    { date: '2023-08-29', value: 1 },
    { date: '2024-08-29', value: 1.08 },
    { date: '2025-08-29', value: 1.18 },
    { date: '2026-08-28', value: 1.34 },
  ],
}

async function stubAnalytics(page: Page) {
  await page.route('**/api/portfolio/refresh', (route) =>
    route.fulfill({
      status: 200,
      json: { available: false, reason: 'E2E fixture' },
    }),
  )
  await page.route('**/api/portfolio/subcategories', (route) =>
    route.fulfill({ status: 200, json: { subcategories: [] } }),
  )
  await page.route('**/api/portfolio', (route) =>
    route.fulfill({ status: 200, json: PORTFOLIO }),
  )
  await page.route('**/api/portfolio/analytics', (route) =>
    route.fulfill({ status: 200, json: ANALYTICS }),
  )
  await page.route('**/api/portfolio/analytics/backcast?years=3', (route) =>
    route.fulfill({ status: 200, json: BACKCAST }),
  )
}

test('portfolio analytics routes are responsive, charted and accessible', async ({ page }, testInfo) => {
  await stubAnalytics(page)
  await page.setViewportSize({ width: 1440, height: 1000 })
  await page.goto('/portfolio/analytics/overview')

  await expect(page.getByRole('heading', { name: 'Portfolio Analytics' })).toBeVisible()
  await expect(page.getByTestId('portfolio-nav-chart')).toHaveAttribute('data-chart-engine', 'echarts')
  await expect(page.getByText('€765,581')).toBeVisible()

  for (const [label, path, visibleText] of [
    ['Mandate', 'mandate', 'Policy versus current portfolio'],
    ['Risk', 'risk', 'Trading-currency proxy'],
    ['Backcast', 'backcast', 'Methodology and limits'],
    ['Data Quality', 'data-quality', 'Daily NAV rows'],
  ] as const) {
    await page.getByRole('button', { name: label }).click()
    await expect(page).toHaveURL(new RegExp(`/portfolio/analytics/${path}$`))
    await expect(page.getByText(visibleText)).toBeVisible()
  }

  const overflow = await page.evaluate(() => ({
    scroll: document.documentElement.scrollWidth,
    client: document.documentElement.clientWidth,
  }))
  expect(overflow.scroll).toBeLessThanOrEqual(overflow.client)

  await page.goto('/portfolio/analytics/overview')
  await expect(page.getByTestId('portfolio-analytics-page')).toBeVisible()
  await expect(page.getByText('€765,581')).toBeVisible()
  await expect(page.getByTestId('portfolio-nav-chart')).toBeVisible()
  await page.waitForTimeout(250)
  await page.getByTestId('portfolio-analytics-page').screenshot({
    path: testInfo.outputPath('portfolio-analytics-overview-loaded.png'),
  })
  const accessibility = await new AxeBuilder({ page })
    .exclude('[data-testid="portfolio-nav-chart"]')
    .analyze()
  expect(accessibility.violations.filter((violation) =>
    ['critical', 'serious'].includes(violation.impact ?? ''),
  )).toEqual([])
})

for (const theme of ['light', 'dark'] as const) {
  test(`risk concentration and currency visuals remain legible in ${theme} mode`, async ({
    page,
    context,
  }, testInfo) => {
    await context.addInitScript(
      (selectedTheme) => localStorage.setItem('theme', selectedTheme),
      theme,
    )
    await stubAnalytics(page)
    await page.setViewportSize({ width: 1440, height: 1100 })
    await page.goto('/portfolio/analytics/risk')

    const treemap = page.getByTestId('portfolio-concentration-echart')
    const allocation = page.getByTestId('portfolio-allocation-echart')
    const currency = page.getByTestId('trading-currency-proxy-echart')
    await expect(treemap).toHaveAttribute('data-chart-engine', 'echarts')
    await expect(allocation).toHaveAttribute('data-chart-engine', 'echarts')
    await expect(currency).toHaveAttribute('data-chart-engine', 'echarts')
    const currencyMethodology = page.getByRole('button', {
      name: 'About trading-currency exposure',
    })
    await expect(currencyMethodology).toBeVisible()
    await currencyMethodology.hover()
    await expect(page.getByRole('tooltip')).toContainText(
      'Listing currency is only a proxy',
    )
    await expect(page.getByRole('button', { name: /Exact position table/ }))
      .toHaveAttribute('aria-expanded', 'false')
    await expect(treemap).toHaveAttribute(
      'aria-describedby',
      'portfolio-concentration-details',
    )
    await expect(page.getByRole('link', {
      name: /FLOW, Flow Traders, 34\.48%, €3,000,000, Global Core Equity, STK, EUR/,
    })).toBeAttached()

    const flowLabel = treemap.locator('svg text').filter({ hasText: /FLOW/ }).last()
    await expect(flowLabel).toBeVisible()
    const labelFill = await flowLabel.evaluate((element) =>
      getComputedStyle(element).fill,
    )
    expect(labelFill).not.toBe('none')
    expect(labelFill).not.toBe('rgba(0, 0, 0, 0)')

    const overflow = await page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      client: document.documentElement.clientWidth,
    }))
    expect(overflow.scroll).toBeLessThanOrEqual(overflow.client)

    await page.getByTestId('portfolio-analytics-page').screenshot({
      path: testInfo.outputPath(`portfolio-analytics-risk-${theme}.png`),
      animations: 'disabled',
    })
    await page.getByTestId('risk-concentration-card').screenshot({
      path: testInfo.outputPath(`portfolio-risk-concentration-${theme}.png`),
      animations: 'disabled',
    })
    await page.getByTestId('trading-currency-card').scrollIntoViewIfNeeded()
    await page.getByTestId('trading-currency-card').screenshot({
      path: testInfo.outputPath(`portfolio-trading-currency-${theme}.png`),
      animations: 'disabled',
    })

    const accessibility = await new AxeBuilder({ page }).analyze()
    expect(accessibility.violations.filter((violation) =>
      ['critical', 'serious'].includes(violation.impact ?? ''),
    )).toEqual([])
  })
}

test('risk treemap tile opens the corresponding instrument page', async ({ page }) => {
  await stubAnalytics(page)
  await page.goto('/portfolio/analytics/risk')

  const flowLabel = page.getByTestId('portfolio-concentration-echart')
    .locator('svg text')
    .filter({ hasText: /FLOW/ })
    .last()
  await expect(flowLabel).toBeVisible()
  await flowLabel.click()

  await expect(page).toHaveURL(/\/portfolio\/instrument\/NL0011279492$/)
})
