import { expect, test, type Page } from '@playwright/test'

type ShellRoute = {
  readonly name: string
  readonly path: string
  readonly activeLabel: string
  readonly finalUrlPattern?: RegExp
}

const SHELL_ROUTES = [
  { name: 'portfolio', path: '/', activeLabel: 'Portfolio' },
  { name: 'setup', path: '/tradingagents', activeLabel: 'TradingAgents' },
  { name: 'dashboard detail', path: '/tradingagents/dashboard/task22-job', activeLabel: 'TradingAgents' },
  { name: 'report detail', path: '/tradingagents/report/AAPL/2024-01-01', activeLabel: 'TradingAgents' },
  { name: 'digest', path: '/digest', activeLabel: 'Analyst Digest' },
  { name: 'instrument detail', path: '/portfolio/instrument/TEST-INSTRUMENT', activeLabel: 'Portfolio' },
  {
    name: 'legacy dashboard redirect',
    path: '/dashboard/task22-job',
    activeLabel: 'TradingAgents',
    finalUrlPattern: /\/tradingagents\/dashboard\/task22-job$/,
  },
  {
    name: 'legacy report redirect',
    path: '/report/AAPL/2024-01-01',
    activeLabel: 'TradingAgents',
    finalUrlPattern: /\/tradingagents\/report\/AAPL\/2024-01-01$/,
  },
] as const satisfies readonly ShellRoute[]

async function expectRouteInsideShell(page: Page, route: ShellRoute) {
  await page.goto(route.path)

  await expect(page.getByRole('navigation', { name: 'Side navigation' })).toBeVisible()
  const primaryNavigation = page.getByRole('group', { name: 'Primary navigation' })
  await expect(page.getByRole('main')).toBeVisible()
  await expect(primaryNavigation.getByRole('link', { name: 'Portfolio' })).toBeVisible()
  await expect(primaryNavigation.getByRole('link', { name: 'TradingAgents' })).toBeVisible()
  await expect(primaryNavigation.getByRole('link', { name: 'Analyst Digest' })).toBeVisible()
  await expect(primaryNavigation.getByRole('link', { name: route.activeLabel })).toHaveAttribute('aria-current', 'page')
  if (route.finalUrlPattern) await expect(page).toHaveURL(route.finalUrlPattern)
}

test('renders all frozen app routes and legacy redirects inside the shell', async ({ page }) => {
  for (const route of SHELL_ROUTES) {
    await test.step(route.name, async () => {
      await expectRouteInsideShell(page, route)
    })
  }
})

async function assertSideNavNoOverflow(page: Page) {
  const sidenav = page.getByRole('navigation', { name: 'Side navigation' })
  await expect(sidenav).toBeVisible()
  const { scrollHeight, clientHeight, scrollWidth, clientWidth } = await sidenav.evaluate((el) => ({
    scrollHeight: el.scrollHeight,
    clientHeight: el.clientHeight,
    scrollWidth: el.scrollWidth,
    clientWidth: el.clientWidth,
  }))
  expect(scrollHeight, `scrollHeight (${scrollHeight}) must not exceed clientHeight (${clientHeight})`).toBeLessThanOrEqual(clientHeight)
  expect(scrollWidth, `scrollWidth (${scrollWidth}) must not exceed clientWidth (${clientWidth})`).toBeLessThanOrEqual(clientWidth)
}

test('sidenav footer has no overflow — 700px and 900px viewport, expanded and collapsed', async ({ page }) => {
  for (const height of [700, 900] as const) {
    await test.step(`viewport height ${height}px`, async () => {
      await page.setViewportSize({ width: 1280, height })
      await page.goto('/')
      await expect(page.getByRole('navigation', { name: 'Side navigation' })).toBeVisible()

      await test.step('expanded', () => assertSideNavNoOverflow(page))

      await test.step('collapsed', async () => {
        await page.getByRole('button', { name: 'Collapse sidebar' }).click()
        await page.waitForTimeout(300)
        await assertSideNavNoOverflow(page)
        await page.getByRole('button', { name: 'Expand sidebar' }).click()
        await page.waitForTimeout(300)
      })
    })
  }
})
