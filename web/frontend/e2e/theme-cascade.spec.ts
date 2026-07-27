import { test, expect, type Page } from '@playwright/test'

const BODY_BACKGROUND = {
  light: 'rgb(241, 241, 241)',
  dark: 'rgb(27, 27, 27)',
} as const

const OLD_SITE_BORDER = {
  light: 'rgb(229, 231, 235)',
  dark: 'rgb(31, 41, 55)',
} as const

type ThemeMode = keyof typeof BODY_BACKGROUND

async function openThemedApp(page: Page, mode: ThemeMode) {
  await page.addInitScript((theme) => {
    localStorage.setItem('theme', theme)
  }, mode)

  await page.goto('/tradingagents')
  await expect(page.locator('html')).toHaveAttribute('data-astryx-theme', 'neutral')

  if (mode === 'dark') {
    await expect(page.locator('html')).toHaveClass(/dark/)
  } else {
    await expect(page.locator('html')).not.toHaveClass(/dark/)
  }
}

async function readCascadeProof(page: Page) {
  return page.evaluate(() => {
    const colorProbe = document.createElement('div')
    colorProbe.style.color = 'var(--color-border)'

    const borderProbe = document.createElement('div')
    borderProbe.style.border = '1px solid var(--color-border)'

    document.body.append(colorProbe, borderProbe)

    const proof = {
      bodyBackground: getComputedStyle(document.body).backgroundColor,
      borderColor: getComputedStyle(borderProbe).borderTopColor,
      tokenColor: getComputedStyle(colorProbe).color,
      tokenSource: getComputedStyle(document.documentElement).getPropertyValue('--color-border').trim(),
    }

    colorProbe.remove()
    borderProbe.remove()

    return proof
  })
}

test('body background resolves from astryx and border token resolves from astryx in light mode', async ({ page }) => {
  await openThemedApp(page, 'light')

  const proof = await readCascadeProof(page)

  expect(proof.bodyBackground).toBe(BODY_BACKGROUND.light)
  expect(proof.tokenSource).toContain('light-dark(')
  expect(proof.borderColor).toBe(proof.tokenColor)
  expect(proof.borderColor).not.toBe(OLD_SITE_BORDER.light)
  expect(proof.borderColor).not.toBe(OLD_SITE_BORDER.dark)
})

test('body background resolves from astryx and border token resolves from astryx in dark mode', async ({ page }) => {
  await openThemedApp(page, 'dark')

  const proof = await readCascadeProof(page)

  expect(proof.bodyBackground).toBe(BODY_BACKGROUND.dark)
  expect(proof.tokenSource).toContain('light-dark(')
  expect(proof.borderColor).toBe(proof.tokenColor)
  expect(proof.borderColor).not.toBe(OLD_SITE_BORDER.light)
  expect(proof.borderColor).not.toBe(OLD_SITE_BORDER.dark)
})
