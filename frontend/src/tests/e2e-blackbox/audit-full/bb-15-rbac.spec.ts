import { expect, test } from '@playwright/test'
import { evidence, login, logout } from './bb-helpers'

test.describe('BB-15 pengendalian peran', () => {
  test('BB-15-001 kasir ditolak halaman owner, owner dapat akses', async ({ page }) => {
    await login(page, 'kasir')
    for (const path of ['/owner/reports', '/owner/corrections', '/owner/backup']) {
      await page.goto(path)
      await page.waitForTimeout(700)
      expect(new URL(page.url()).pathname).not.toBe(path)
      expect(await page.getByText(/Laporan Keuangan|Riwayat koreksi|Backup & Recovery/).first().isVisible().catch(() => false)).toBe(false)
    }
    await logout(page)
    await login(page, 'owner')
    await page.goto('/owner/reports')
    await expect(page.getByRole('heading', { name: 'Laporan Keuangan' })).toBeVisible()
    await page.goto('/owner/corrections')
    await expect(page.getByRole('heading', { name: 'Riwayat koreksi' })).toBeVisible()
    await evidence(page, 'BB-15-001', ['AFTER'])
  })
})