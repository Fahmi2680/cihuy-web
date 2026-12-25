import { expect, test } from '@playwright/test'
import { evidence, login, shot, testPassword } from './bb-helpers'

test.describe('BB-01 autentikasi dan logout', () => {
  test('BB-01-001 owner masuk dan melihat dashboard', async ({ page }) => {
    await evidence(page, 'BB-01-001', ['BEFORE'])
    await page.goto('/login')
    await page.getByLabel(/username/i).fill('owner')
    await page.getByRole('textbox', { name: 'Kata Sandi' }).fill(testPassword())
    await shot(page, 'BB-01-001', 'PROCESS')
    await page.getByRole('button', { name: /^masuk$/i }).click()
    await page.waitForURL((url) => url.pathname === '/owner/dashboard')
    await expect(page.getByRole('heading', { name: /Selamat datang/ })).toBeVisible()
    await expect(page.getByTestId('report-charts')).toHaveCount(0)
    await evidence(page, 'BB-01-001', ['AFTER'])
  })

  test('BB-01-002 kredensial salah menampilkan pesan validasi', async ({ page }) => {
    await page.goto('/login')
    await evidence(page, 'BB-01-002', ['BEFORE'])
    await page.getByLabel(/username/i).fill('owner')
    await page.getByRole('textbox', { name: 'Kata Sandi' }).fill('salah')
    await shot(page, 'BB-01-002', 'PROCESS')
    await page.getByRole('button', { name: /^masuk$/i }).click()
    await expect(page.getByText(/Username atau kata sandi tidak sesuai/)).toBeVisible()
    await evidence(page, 'BB-01-002', ['AFTER'])
  })

  test('BB-01-003 kasir tidak dapat mengakses halaman owner', async ({ page }) => {
    await login(page, 'kasir')
    await page.goto('/owner/dashboard')
    await expect(page).toHaveURL((url) => url.pathname === '/dashboard')
    await evidence(page, 'BB-01-003', ['BEFORE', 'AFTER'])
  })

  test('BB-01-004 logout kembali ke halaman login', async ({ page }) => {
    await login(page, 'owner')
    await evidence(page, 'BB-01-004', ['BEFORE'])
    await page.getByRole('button', { name: /^keluar$|^logout$/i }).first().click()
    await expect(page.getByTestId('confirm-logout-dialog')).toBeVisible()
    await shot(page, 'BB-01-004', 'PROCESS')
    await page.getByTestId('confirm-logout-dialog')
      .getByRole('button', { name: /keluar|logout/i })
      .click()
    await page.waitForURL((url) => url.pathname === '/login')
    await evidence(page, 'BB-01-004', ['AFTER'])
  })
})