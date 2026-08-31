/// <reference types="@testing-library/jest-dom" />
import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { Route, Routes, useLocation } from 'react-router-dom'
import { renderWithProviders } from '../../test/renderWithProviders'
import { __resetPortfolioDataCache } from '../../hooks/usePortfolioData'
import PortfolioAnalyticsPage from '../PortfolioAnalyticsPage'

vi.mock('../../components/common/EChart', async () => import('../../test/EChartMock'))

const payload = {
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
    from_date: '2025-01-01',
    to_date: '2026-08-28',
    opening_nav: 1_000_000,
    ending_nav: 1_200_000,
    net_external_contributions: 100_000,
    net_investment_result: 100_000,
    twr: 0.1,
    xirr: 0.09,
    annualized_volatility: 0.12,
    downside_volatility: 0.08,
    max_drawdown: -0.06,
    series: [
      { date: '2025-01-01', nav: 1_000_000 },
      { date: '2026-08-28', nav: 1_200_000 },
    ],
    daily_returns: [
      { date: '2026-08-27', return: -0.01, nav: 1_190_000, external_flow: 0 },
      { date: '2026-08-28', return: 0.0084, nav: 1_200_000, external_flow: 0 },
    ],
    drawdowns: [
      { date: '2025-01-01', drawdown: 0 },
      { date: '2026-08-28', drawdown: -0.01 },
    ],
  },
  attribution: [{ label: 'Dividends', value: 20_000 }],
  risk: {
    top_positions: [{ symbol: 'FLOW', value: 120_000, weight: 0.1 }],
    top_5_weight: 0.4,
    hhi: 0.08,
    currency_proxy: [{ currency: 'EUR', value: 800_000, weight: 0.7 }],
    currency_methodology: 'Instrument currency proxy.',
    return_statistics: {},
  },
  mandate: {
    mandate_id: 'mandate-2026-08-29-v1',
    version_label: 'M-2026-08-29-v1',
    status: 'active',
    effective_from: '2026-08-29',
    objective: 'Long-term real capital growth.',
    base_currency: 'EUR',
    benchmark: 'Custom policy benchmark.',
    time_horizon: 'Multi-year',
    liquidity_needs: 'Keep policy cash.',
    drawdown_tolerance: 'Review material breaches.',
    exclusions: ['Structural leverage'],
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
    mapping_coverage: 0.95,
    rules: [{
      rule_key: 'cash',
      label: 'Cash / liquidity',
      actual_percent: 11,
      minimum_percent: 10,
      target_percent: 11,
      maximum_percent: 12,
      review_above_percent: null,
      approval_above_percent: null,
      status: 'within',
      detail: null,
    }],
  },
  backcast: {
    available: false,
    horizon_years: 3,
    methodology: 'Requires adjusted prices and FX.',
    reason: 'Coverage incomplete.',
  },
  data_quality: {
    latest_nav_date: '2026-08-28',
    nav_observations: 435,
    cash_flow_rows: 321,
    official_period_rows: 2,
    issues: [{ code: 'currency-proxy', severity: 'info', message: 'Instrument currency only.' }],
    recent_pulls: [],
  },
}

const portfolioPayload = {
  reconciled: true,
  account_id: 'U12126276',
  as_of_date: '2026-08-28',
  holdings_basis: 'broker',
  nav_eur: 1_200_000,
  nav_basis: 'market',
  nav_degraded: false,
  cash: null,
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
      avg_cost_base: 1000,
      value: 600_000,
      value_basis: 'market',
      weight_pct: 50,
      realized_pnl_ytd_base: 0,
      unrealized_pnl_base: 10_000,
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
      avg_cost_base: 1000,
      value: 360_000,
      value_basis: 'market',
      weight_pct: 30,
      realized_pnl_ytd_base: 0,
      unrealized_pnl_base: 5_000,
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
      avg_cost_base: 1000,
      value: 240_000,
      value_basis: 'market',
      weight_pct: 20,
      realized_pnl_ytd_base: 0,
      unrealized_pnl_base: 2_000,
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
    { asset_class: 'STK', value: 1_200_000, weight_pct: 100 },
  ],
  allocation_by_sector: [
    { sector: 'Financial Services', value: 840_000, weight_pct: 70 },
    { sector: 'Consumer Defensive', value: 360_000, weight_pct: 30 },
  ],
  allocation_by_subcategory: [
    {
      id: 1,
      label: 'Global Core Equity',
      color_hex: '#3366cc',
      value: 960_000,
      weight_pct: 80,
    },
    {
      id: 2,
      label: 'Quality Compounders',
      color_hex: '#cc9933',
      value: 240_000,
      weight_pct: 20,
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

const backcastPayload = {
  available: true,
  coverage_grade: 'non-decision-grade',
  coverage_weight: 0.85,
  covered_weight: 0.74,
  excluded_weight: 0.13,
  cash_weight: 0.13,
  modelled_weight: 0.87,
  holdings_as_of: '2026-08-28',
  total_return: 0.64,
  annualized_return: 0.18,
  annualized_volatility: 0.11,
  downside_volatility: 0.07,
  max_drawdown: -0.11,
  recovery_days: 36,
  peak_date: '2026-02-18',
  trough_date: '2026-04-07',
  series: [
    { date: '2023-08-28', value: 100 },
    { date: '2026-08-28', value: 164 },
  ],
  benchmarks: [
    {
      mapping_key: 'BENCH:MSCI_WORLD_NET_TR',
      name: 'MSCI World Net Total Return',
      role: 'primary',
      ticker: '^WORLD',
      source: 'yahoo_finance_index',
      price_currency: 'USD',
      series: [
        { date: '2023-08-28', value: 100 },
        { date: '2026-08-28', value: 158 },
      ],
      total_return: 0.58,
      annualized_return: 0.165,
      annualized_volatility: 0.14,
      correlation: 0.62,
      beta: 0.47,
      excess_return: 0.015,
      tracking_error: 0.116,
      observations: 700,
      notes: '',
    },
    {
      mapping_key: 'BENCH:STOXX_EUROPE_600_TR',
      name: 'STOXX Europe 600 Total Return',
      role: 'diagnostic',
      ticker: 'EXSA.DE',
      source: 'yahoo_finance_adjusted_etf_proxy',
      price_currency: 'EUR',
      series: [
        { date: '2023-08-28', value: 100 },
        { date: '2026-08-28', value: 155 },
      ],
      total_return: 0.55,
      annualized_return: 0.158,
      annualized_volatility: 0.12,
      correlation: 0.73,
      beta: 0.62,
      excess_return: 0.022,
      tracking_error: 0.091,
      observations: 700,
      notes: '',
    },
  ],
  excluded: [],
  reason: null,
  methodology: 'Fixed current weights.',
  limitations: [],
  data_sources: [{
    mapping_key: 'BENCH:MSCI_WORLD_NET_TR',
    ticker: '^WORLD',
    provider: 'Yahoo Finance',
    series_type: 'Total-return index history',
    identifier_method: 'yahoo_finance_index',
    source: 'yahoo_finance_index',
    snapshot_version: 'sha256:test',
    from_date: '2023-08-28',
    to_date: '2026-08-28',
    row_count: 700,
    adjusted: true,
    status: 'ok',
  }],
}

afterEach(() => {
  vi.unstubAllGlobals()
  __resetPortfolioDataCache()
})

function renderPage(
  path = '/portfolio/analytics/overview',
  responsePayload: typeof payload | (Omit<typeof payload, 'attribution'> & { attribution: null }) = payload,
) {
  vi.stubGlobal('fetch', vi.fn().mockImplementation((input: RequestInfo | URL) => {
    const url = String(input)
    const body = url.includes('/api/portfolio/analytics/backcast?')
      ? backcastPayload
      : url.endsWith('/api/portfolio')
      ? portfolioPayload
      : url.endsWith('/api/portfolio/refresh')
        ? { available: false, reason: 'Unit test fixture' }
        : url.endsWith('/api/portfolio/subcategories')
          ? { subcategories: [] }
          : responsePayload
    return Promise.resolve(new Response(JSON.stringify(body), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    }))
  }))
  return renderWithProviders(
    <>
      <Routes>
        <Route path="/portfolio/analytics/*" element={<PortfolioAnalyticsPage />} />
      </Routes>
      <LocationProbe />
    </>,
    { initialEntries: [path] },
  )
}

function LocationProbe() {
  const location = useLocation()
  return <output data-testid="route-location">{location.pathname}</output>
}

test('renders overview metrics and NAV chart', async () => {
  renderPage()

  expect(await screen.findByText('Portfolio Analytics')).toBeInTheDocument()
  expect(screen.getByText('Investment result')).toBeInTheDocument()
  expect(screen.getByTestId('portfolio-nav-chart')).toBeInTheDocument()
})

test('renders without crashing when official attribution is unavailable', async () => {
  renderPage('/portfolio/analytics/overview', { ...payload, attribution: null })

  expect(await screen.findByText('Investment result')).toBeInTheDocument()
  expect(screen.getByText('No official attribution is available for this period.')).toBeInTheDocument()
})

test('tab navigation is URL backed', async () => {
  renderPage()
  await screen.findByText('Investment result')

  fireEvent.click(screen.getByRole('button', { name: 'Risk' }))

  expect(await screen.findByText('Concentration')).toBeInTheDocument()
  expect(screen.getByTestId('portfolio-drawdown-chart')).toBeInTheDocument()
  expect(screen.getByTestId('route-location')).toHaveTextContent('/portfolio/analytics/risk')
})

test('risk view reuses live Portfolio visuals, keeps exact detail secondary and supports click-through', async () => {
  renderPage('/portfolio/analytics/risk')

  expect(await screen.findByText('Trading-currency proxy')).toBeInTheDocument()
  expect(await screen.findByTestId('portfolio-concentration-echart')).toBeInTheDocument()
  expect(screen.getByTestId('portfolio-allocation-echart')).toBeInTheDocument()
  expect(screen.getByTestId('trading-currency-proxy-echart')).toBeInTheDocument()
  expect(screen.getByRole('button', {
    name: 'About trading-currency exposure',
  })).toBeInTheDocument()
  expect(screen.queryByText('Listing currency is not economic exposure')).not.toBeInTheDocument()

  const detailToggle = screen.getByRole('button', { name: /Exact position table/ })
  expect(detailToggle).toHaveAttribute('aria-expanded', 'false')

  fireEvent.click(detailToggle)
  expect(detailToggle).toHaveAttribute('aria-expanded', 'true')
  expect(screen.getByTestId('risk-position-table')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'FLOW' })).toHaveAttribute(
    'href',
    '/portfolio/instrument/NL0011279492',
  )
  const positionTable = within(screen.getByTestId('risk-position-table'))
  expect(positionTable.getByText('€600,000.00')).toBeInTheDocument()
  expect(positionTable.getByText('50.00%')).toBeInTheDocument()

  fireEvent.click(screen.getByRole('button', { name: 'Open chart item FLOW' }))
  expect(screen.getByTestId('route-location')).toHaveTextContent(
    '/portfolio/instrument/NL0011279492',
  )
})

test('backcast defaults to portfolio plus primary benchmark and toggles diagnostics', async () => {
  renderPage('/portfolio/analytics/backcast')

  expect(await screen.findByText('Benchmark diagnostics')).toBeInTheDocument()
  const chart = screen.getByTestId('portfolio-backcast-chart')
  expect(chart).toHaveAttribute('data-series-count', '2')
  expect(screen.getByText('Current holdings', { selector: 'td' })).toBeInTheDocument()
  expect(screen.getByText('One provider, several series types')).toBeInTheDocument()
  expect(screen.getByText('PORT')).toBeInTheDocument()
  expect(screen.getByText('MSCI W')).toBeInTheDocument()
  expect(screen.getByText('STOXX 600')).toBeInTheDocument()

  const stoxxToggle = screen.getByRole('checkbox', {
    name: /STOXX Europe 600 Total Return/,
  })
  expect(stoxxToggle).not.toBeChecked()
  fireEvent.click(stoxxToggle)
  expect(chart).toHaveAttribute('data-series-count', '3')
})

test('mandate editor creates a versioned draft', async () => {
  const fetchMock = vi.fn()
    .mockResolvedValueOnce(new Response(JSON.stringify(payload), { status: 200 }))
    .mockResolvedValueOnce(new Response(JSON.stringify({ mandate_id: 'draft-2' }), { status: 201 }))
  vi.stubGlobal('fetch', fetchMock)
  renderWithProviders(
    <Routes>
      <Route path="/portfolio/analytics/*" element={<PortfolioAnalyticsPage />} />
    </Routes>,
    { initialEntries: ['/portfolio/analytics/mandate'] },
  )
  await screen.findByText('Policy versus current portfolio')

  fireEvent.click(screen.getByRole('button', { name: 'Edit mandate' }))
  fireEvent.change(screen.getByLabelText('Mandate objective'), {
    target: { value: 'Updated objective' },
  })
  fireEvent.click(screen.getByRole('button', { name: 'Save mandate draft' }))

  expect(await screen.findByText('Draft saved')).toBeInTheDocument()
  await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2))
  const [, init] = fetchMock.mock.calls[1]
  expect(init.headers).toEqual({ 'Content-Type': 'application/json' })
  expect(JSON.parse(init.body).objective).toBe('Updated objective')
})
