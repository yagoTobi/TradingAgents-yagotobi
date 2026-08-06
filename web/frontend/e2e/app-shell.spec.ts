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
  // Regression: the visible scrollbar bug lived on an ANCESTOR wrapper
  // (Astryx's internal layout-panel), not the <nav> element itself — the
  // <nav>'s own scrollWidth/clientHeight were always equal even while a real
  // 3px horizontal overflow (from the SideNav `resizable` edge-handle) was
  // visible one level up. Checking only the <nav> node let that bug ship
  // silently green. Walk every ancestor up to <body> so this can never
  // happen again regardless of which wrapper introduces the overflow.
  const overflowingAncestors = await sidenav.evaluate((navEl) => {
    const offenders: Array<{ tag: string; cls: string; scrollWidth: number; clientWidth: number; scrollHeight: number; clientHeight: number }> = []
    let el: HTMLElement | null = navEl as HTMLElement
    while (el && el !== document.body) {
      if (el.scrollWidth > el.clientWidth || el.scrollHeight > el.clientHeight) {
        offenders.push({
          tag: el.tagName,
          cls: String(el.className).slice(0, 80),
          scrollWidth: el.scrollWidth,
          clientWidth: el.clientWidth,
          scrollHeight: el.scrollHeight,
          clientHeight: el.clientHeight,
        })
      }
      el = el.parentElement
    }
    return offenders
  })
  expect(overflowingAncestors, `sidenav or an ancestor wrapper has overflow: ${JSON.stringify(overflowingAncestors)}`).toEqual([])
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

test('theme toggle and collapse control sit on the same footer row when expanded', async ({ page }) => {
  // Collapsed is deliberately NOT asserted same-row here: the collapsed rail
  // is 48px wide, and two 32px icon-only buttons cannot fit side by side in
  // that width -- they wrap onto separate rows by physical necessity, not by
  // a layout bug. The original reported bug (and this assertion) is about
  // the EXPANDED footer, which has room for both on one row.
  await page.setViewportSize({ width: 1280, height: 720 })
  await page.goto('/')

  const toggleBtn = page.getByRole('button', { name: 'Toggle theme' })
  const collapseBtn = page.getByRole('button', { name: 'Collapse sidebar' })
  await expect(toggleBtn).toBeVisible()
  await expect(collapseBtn).toBeVisible()

  const [toggleBox, collapseBox] = await Promise.all([toggleBtn.boundingBox(), collapseBtn.boundingBox()])
  expect(toggleBox, 'toggle button must have a bounding box').not.toBeNull()
  expect(collapseBox, 'collapse button must have a bounding box').not.toBeNull()
  expect(
    Math.abs(toggleBox!.y - collapseBox!.y),
    `theme toggle (y=${toggleBox!.y}) and collapse control (y=${collapseBox!.y}) must sit on the same row`,
  ).toBeLessThan(5)

  await collapseBtn.click()
  await page.waitForTimeout(300)
  await assertSideNavNoOverflow(page)
  await page.getByRole('button', { name: 'Expand sidebar' }).click()
  await page.waitForTimeout(300)
})
