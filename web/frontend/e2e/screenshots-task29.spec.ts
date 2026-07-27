import { test, chromium } from '@playwright/test'
import { fileURLToPath } from 'url'
import * as path from 'path'
import * as fs from 'fs'

const __filename = fileURLToPath(import.meta.url)
const __dirname = path.dirname(__filename)

const EVIDENCE_DIR = path.resolve(
  __dirname,
  '../../../.omo/evidence/task-29-astryx-web-rebuild'
)

const ROUTES = [
  { name: 'portfolio', path: '/' },
  { name: 'setup', path: '/tradingagents' },
  { name: 'dashboard', path: '/tradingagents/dashboard/screenshot-stub' },
  { name: 'report-viewer', path: '/tradingagents/report/AAPL/2025-01-15' },
  { name: 'digest', path: '/digest' },
]

const BASE_URL = 'http://localhost:4173'

test('capture 10 screenshots for task-29 evidence', async () => {
  fs.mkdirSync(EVIDENCE_DIR, { recursive: true })

  const browser = await chromium.launch({ headless: true })

  for (const theme of ['light', 'dark'] as const) {
    const context = await browser.newContext({
      colorScheme: theme,
      viewport: { width: 1280, height: 900 },
    })

    for (const route of ROUTES) {
      const page = await context.newPage()

      await page.addInitScript((t) => {
        localStorage.setItem('theme', t)
      }, theme)

      await page.goto(`${BASE_URL}${route.path}`, {
        waitUntil: 'networkidle',
        timeout: 15_000,
      })

      await page.waitForTimeout(800)

      const filename = `${route.name}-${theme}.png`
      const filepath = path.join(EVIDENCE_DIR, filename)
      await page.screenshot({ path: filepath, fullPage: false })

      console.log(`Saved: ${filename}`)
      await page.close()
    }

    await context.close()
  }

  await browser.close()
})
