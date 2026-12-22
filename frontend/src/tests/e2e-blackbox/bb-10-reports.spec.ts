import { expect, test } from '@playwright/test'
import fs from 'node:fs'
import path from 'node:path'
import { RUN_ROOT, evidence, login } from './bb-helpers'

test.describe('BB-10 laporan keuangan', () => {
  test('BB-10-001 muat laporan, ringkasan dan unduh PDF', async ({ page }) => {
    await login(page, 'owner')
    await page.goto('/owner/reports')
    await expect(page.getByRole('heading', { name: 'Laporan Keuangan' })).toBeVisible()
    await page.getByRole('button', { name: 'Muat laporan' }).click()
    await expect(page.getByText(/Penjualan bruto/)).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Jumlah transaksi' })).toBeVisible()
    // The summary card is above the table; use the table with Produk/Qty/Subtotal headers.
    const detail = page.locator('table').filter({ has: page.locator('th', { hasText: 'Subtotal' }) }).first()
    await expect(detail.locator('tbody tr').first()).toBeVisible()
    await evidence(page, 'BB-10-001', ['BEFORE'])

    const downloadPromise = page.waitForEvent('download', { timeout: 15_000 })
    await page.getByRole('button', { name: 'Unduh PDF' }).click()
    const download = await downloadPromise
    fs.mkdirSync(RUN_ROOT, { recursive: true })
    const target = path.join(RUN_ROOT, 'laporan-keuangan.pdf')
    await download.saveAs(target)
    expect(fs.existsSync(target)).toBe(true)
    expect(fs.statSync(target).size).toBeGreaterThan(0)
    await evidence(page, 'BB-10-001', ['AFTER'])
    console.log(`BB-10 pdf=${target} bytes=${fs.statSync(target).size}`)
  })
})