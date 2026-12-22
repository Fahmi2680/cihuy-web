import { expect, test } from '@playwright/test'
import { evidence, login, logout } from './bb-helpers'

test.describe('BB-18 smoke akhir', () => {
  test('BB-18-001 alur inti owner dan kasir tetap dapat diakses', async ({ page }) => {
    await login(page, 'owner')
    const ownerPages = ['/owner/dashboard', '/owner/inventory', '/owner/corrections', '/owner/reports', '/owner/qris-reconciliation', '/owner/backup']
    for (const p of ownerPages) {
      await page.goto(p)
      await expect(page.locator('main')).toBeVisible()
      await expect(page.getByText(/Belum Ada Shift Aktif|Riwayat koreksi|Laporan Keuangan|Rekonsiliasi QRIS|Backup & Recovery|Inventori & Mutasi Stok|Total \d+ data/).first()).toBeVisible()
    }
    await evidence(page, 'BB-18-001', ['BEFORE'])

    await logout(page)
    await login(page, 'kasir')
    const kasirPages = ['/dashboard', '/pos', '/history', '/shift-history', '/inventory/open', '/inventory/delivery', '/inventory/history']
    for (const p of kasirPages) {
      await page.goto(p)
      await expect(page.locator('main')).toBeVisible()
      await expect(page.getByText(/POS • Shift|Pencatatan Penjualan|Riwayat Transaksi|Riwayat Shift|Buka Shift|Terima Kiriman Stok|Riwayat Kiriman|Shift Aktif|Masih ada shift aktif/).first()).toBeVisible()
    }
    await evidence(page, 'BB-18-001', ['AFTER'])
  })
})