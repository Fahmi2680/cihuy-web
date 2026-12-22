// F3-R audit E2E: dashboard entry actions (AUD-08), shared mobile nav (AUD-09),
// fail-closed active-shift state (AUD-10). Runs only on the isolated harness.
import { test, expect, login } from './support'
import path from 'node:path'
import { mkdirSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

const DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../../../.local/playwright/screenshots/f3-audit')
mkdirSync(DIR, { recursive: true })

async function snap(page: import('@playwright/test').Page, name: string) {
  await page.screenshot({ path: path.join(DIR, `${name}.png`), fullPage: true })
}

test.describe('AUD-08 dashboard entry actions', () => {
  test.use({ shift: 'none' })
  test('kasir without shift opens Buka Shift from dashboard button', async ({ page }) => {
    await login(page, 'kasir')
    await page.getByRole('button', { name: /Buka Shift/ }).click()
    await expect(page).toHaveURL(/\/inventory\/open$/)
    await expect(page.getByRole('heading', { name: 'Buka Shift' })).toBeVisible()
    await snap(page, 'kasir-open-from-dashboard')
  })
})

test.describe('AUD-08 own-shift entry actions', () => {
  test.use({ shift: 'kasir' })
  test('kasir reaches delivery and close from dashboard buttons', async ({ page }) => {
    await login(page, 'kasir')
    await page.getByRole('button', { name: /Terima Kiriman Stok/ }).first().click()
    await expect(page).toHaveURL(/\/inventory\/delivery$/)
    await expect(page.getByRole('heading', { name: 'Terima Kiriman Stok' })).toBeVisible()
    await snap(page, 'kasir-delivery-from-dashboard')
    await page.goto('/dashboard')
    await page.getByRole('button', { name: /Tutup Shift/ }).first().click()
    await expect(page).toHaveURL(/\/inventory\/close$/)
    await expect(page.getByRole('heading', { name: 'Tutup Shift' })).toBeVisible()
    await snap(page, 'kasir-close-from-dashboard')
  })
})

test.describe('AUD-08 owner own-shift entry actions', () => {
  test.use({ shift: 'owner' })
  test('owner reaches delivery and close from dashboard buttons', async ({ page }) => {
    await login(page, 'owner')
    await page.getByRole('button', { name: /Terima Kiriman Stok/ }).first().click()
    await expect(page).toHaveURL(/\/inventory\/delivery$/)
    await page.goto('/owner/dashboard')
    await page.getByRole('button', { name: /Tutup Shift/ }).first().click()
    await expect(page).toHaveURL(/\/inventory\/close$/)
    await expect(page.getByRole('heading', { name: 'Tutup Shift' })).toBeVisible()
  })
})

test.describe('AUD-09 mobile drawer on F3 pages', () => {
  test.use({ shift: 'kasir' })
  test('hamburger and drawer work on delivery page at 390px', async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 })
    await login(page, 'kasir')
    await page.goto('/inventory/delivery')
    const menu = page.getByRole('button', { name: /buka menu navigasi/i }).first()
    await expect(menu).toBeVisible()
    await menu.click()
    const drawer = page.getByRole('dialog', { name: /menu navigasi/i })
    await expect(drawer).toBeVisible()
    await expect(drawer.getByRole('link', { name: /Dashboard/ })).toBeVisible()
    await snap(page, 'mobile-drawer-delivery-390')
    await drawer.getByRole('link', { name: /Dashboard/ }).click()
    await expect(page).toHaveURL(/\/dashboard$/)
  })

  test('hamburger works on close page at 320px', async ({ page }) => {
    await page.setViewportSize({ width: 320, height: 700 })
    await login(page, 'kasir')
    await page.goto('/inventory/close')
    const menu = page.getByRole('button', { name: /buka menu navigasi/i }).first()
    await expect(menu).toBeVisible()
    await menu.click()
    await expect(page.getByRole('dialog', { name: /menu navigasi/i })).toBeVisible()
    await snap(page, 'mobile-drawer-close-320')
  })
})

test.describe('AUD-10 unavailable state fails closed', () => {
  test.use({ shift: 'none' })
  test('open form is hidden when state request fails', async ({ page }) => {
    await login(page, 'kasir')
    await page.route('**/api/state', async (route) => { await route.abort('failed') })
    await page.goto('/inventory/open')
    await expect(page.getByText('Status shift tidak dapat dimuat')).toBeVisible()
    await expect(page.getByTestId('open-incoming')).toHaveCount(0)
    await page.unrouteAll({ behavior: 'ignoreErrors' })
  })
})
