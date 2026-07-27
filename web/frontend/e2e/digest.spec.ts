import { test, expect, type Page } from '@playwright/test'

const NVDA_VIDEO = {
  video_id: 'vid-nvda',
  title: 'NVDA AI Supercycle',
  channel_id: 'BeatTheDenominator',
  published_at: '2026-07-16T10:00:00Z',
  report: {
    summary: 'Structural bull case on data-center demand.',
    bullets_json: {
      status: 'ok',
      partial: false,
      bullets: ['Data-center demand accelerating', 'Gross margins expanding'],
    },
    overall_stance: 'bullish',
  },
  tickers: [
    {
      ticker: 'NVDA',
      stance: 'bullish',
      held: true,
      matched_symbol: 'NVDA',
      ticker_unverified: false,
      cross_ref_status: 'ok',
    },
    {
      ticker: 'AMD',
      stance: 'neutral',
      held: false,
      matched_symbol: null,
      ticker_unverified: false,
      cross_ref_status: null,
    },
  ],
  wallet_relevant: true,
  freshness: 'fresh',
}

const TSLA_VIDEO = {
  video_id: 'vid-tsla',
  title: 'Macro Rates Outlook',
  channel_id: 'BenFelix',
  published_at: '2026-07-15T10:00:00Z',
  report: {
    summary: 'Cautious on rate-sensitive names.',
    bullets_json: { status: 'ok', partial: false, bullets: ['Rate cuts already priced in'] },
    overall_stance: 'bearish',
  },
  tickers: [
    {
      ticker: 'TSLA',
      stance: 'bearish',
      held: false,
      matched_symbol: null,
      ticker_unverified: false,
      cross_ref_status: null,
    },
  ],
  wallet_relevant: false,
  freshness: 'fresh',
}

const VIDEOS_FULL = {
  items: [NVDA_VIDEO, TSLA_VIDEO],
  total: 2,
  limit: 50,
  offset: 0,
  generated_at: '2026-07-17T10:30:00Z',
}

const VIDEOS_WALLET_ONLY = {
  items: [NVDA_VIDEO],
  total: 1,
  limit: 50,
  offset: 0,
  generated_at: '2026-07-17T10:30:00Z',
}

const ANALYSTS = {
  items: [
    {
      channel_id: 'BeatTheDenominator',
      rolling_summary: 'Persistent bull on AI infrastructure names.',
      window_n: 5,
      updated_at: '2026-07-14T09:00:00Z',
    },
  ],
  total: 1,
  generated_at: '2026-07-17T10:30:00Z',
}

const DATAROMA = {
  items: [
    {
      kind: 'most_bought',
      investor_code: '_AGG_',
      derived_summary: 'Superinvestors were net buyers of large-cap tech this quarter.',
      source_url: 'https://dataroma.com/m/home.php',
      as_of: '2026-03-31',
      last_checked_at: '2026-07-17T08:00:00Z',
      lag_note: '~45-135 day quarterly lag',
    },
  ],
  total: 1,
  as_of: '2026-03-31',
  lag_note: '~45-135 day quarterly lag',
  generated_at: '2026-07-17T10:30:00Z',
}

async function seedDigestRoutes(page: Page) {
  await page.route('**/api/digest/**', async (route) => {
    const req = route.request()
    const url = new URL(req.url())
    const path = url.pathname
    const method = req.method()

    if (path.endsWith('/api/digest/refresh') && method === 'POST') {
      return route.fulfill({ status: 200, json: { available: true, job_id: 'job-e2e', status: 'queued' } })
    }
    if (path.includes('/api/digest/refresh/')) {
      return route.fulfill({
        status: 200,
        json: { job_id: 'job-e2e', status: 'done', counts: { videos: 2, analysts: 1, dataroma: 1 } },
      })
    }
    if (path.endsWith('/api/digest/videos')) {
      const walletOnly = url.searchParams.get('wallet_relevant') === 'true'
      return route.fulfill({ status: 200, json: walletOnly ? VIDEOS_WALLET_ONLY : VIDEOS_FULL })
    }
    if (path.endsWith('/api/digest/analysts')) {
      return route.fulfill({ status: 200, json: ANALYSTS })
    }
    if (path.endsWith('/api/digest/dataroma')) {
      return route.fulfill({ status: 200, json: DATAROMA })
    }
    return route.fulfill({ status: 404, json: {} })
  })
}

test.beforeEach(async ({ page }) => {
  await seedDigestRoutes(page)
  await page.goto('/digest')
  await expect(page.getByTestId('digest-page')).toBeVisible()
})

test('renders seeded digest data from mocked API', async ({ page }) => {
  await expect(page.getByTestId('video-card')).toHaveCount(2)
  await expect(page.getByText('NVDA AI Supercycle')).toBeVisible()

  const walletBadge = page.getByTestId('wallet-badge')
  await expect(walletBadge).toBeVisible()
  await expect(walletBadge).toContainText('NVDA')

  await expect(page.getByTestId('ticker-chip').first()).toBeVisible()
  await expect(page.getByTestId('bullets-list').first()).toBeVisible()
  await expect(page.getByText('Data-center demand accelerating')).toBeVisible()

  await expect(page.getByTestId('analyst-card')).toBeVisible()
  await expect(page.getByText('Persistent bull on AI infrastructure names.')).toBeVisible()

  await expect(page.getByTestId('dataroma-card')).toBeVisible()
  await expect(page.getByTestId('lag-note')).toContainText('quarterly lag')
  await expect(page.getByTestId('dataroma-citation')).toHaveAttribute(
    'href',
    'https://dataroma.com/m/home.php',
  )
})

test('Pull-now posts a refresh, polls to done, and shows counts', async ({ page }) => {
  const postPromise = page.waitForRequest(
    (r) => r.url().includes('/api/digest/refresh') && r.method() === 'POST',
  )
  const pollPromise = page.waitForRequest((r) => r.url().includes('/api/digest/refresh/'))

  await page.getByTestId('pull-now-button').click()

  const postReq = await postPromise
  expect(postReq.method()).toBe('POST')
  await pollPromise

  await expect(page.getByTestId('pull-counts')).toBeVisible()
  await expect(page.getByTestId('pull-counts')).toContainText('videos: 2')
})

test('wallet filter refetches with wallet_relevant=true and narrows the list', async ({ page }) => {
  await expect(page.getByTestId('video-card')).toHaveCount(2)

  const walletReqPromise = page.waitForRequest(
    (r) => r.url().includes('/api/digest/videos') && r.url().includes('wallet_relevant=true'),
  )
  await page.getByTestId('wallet-filter-toggle').click()
  await walletReqPromise

  await expect(page.getByTestId('video-card')).toHaveCount(1)
  await expect(page.getByText('NVDA AI Supercycle')).toBeVisible()
  await expect(page.getByText('Macro Rates Outlook')).toHaveCount(0)
})

test('theme toggle switches between light and dark', async ({ page }) => {
  const html = page.locator('html')
  const darkUtilitySelector = '[class*="dark:bg-neutral-800"]'
  const darkUtilityProbe = page.locator(darkUtilitySelector).first()
  await darkUtilityProbe.waitFor({ state: 'visible' })
  await expect(html).toHaveAttribute('data-theme', 'light')
  const lightBackground = await darkUtilityProbe.evaluate((element) => getComputedStyle(element).backgroundColor)

  const toggle = page.getByRole('button', { name: 'Toggle theme' })
  await toggle.click()
  await expect(html).toHaveAttribute('data-theme', 'dark')
  await page.waitForFunction(
    ({ selector, expectedDifferentFrom }) => {
      const element = document.querySelector(selector)
      return element !== null && getComputedStyle(element).backgroundColor !== expectedDifferentFrom
    },
    { selector: darkUtilitySelector, expectedDifferentFrom: lightBackground },
    { timeout: 5000 },
  )

  await toggle.click()
  await expect(html).toHaveAttribute('data-theme', 'light')
})
