// F6/F7 report charts: responsive rendering and PDF download with charts.
import fs from 'node:fs'
import path from 'node:path'
import { expect, login, test } from './support'

test.use({ shift: 'kasir' })

test('grafik laporan tampil responsive dan PDF berisi grafik dapat diunduh', async ({ page }) => {
  await login(page, 'owner')
  await page.goto('/owner/reports')
  await expect(page.getByRole('heading', { name: 'Laporan Keuangan', exact: true })).toBeVisible()
  await expect(page.getByTestId('report-charts')).toBeVisible()
  await expect(page.getByTestId('report-chart-card')).toHaveCount(5)
  await expect(page.getByRole('img', { name: /Tren penjualan per jam/i })).toBeVisible()
  await expect(page.getByRole('img', { name: /Komposisi pembayaran tunai dan QRIS/i })).toBeVisible()
  await expect(page.getByRole('img', { name: /Produk terlaris/i })).toBeVisible()
  await expect(page.locator('svg text', { hasText: 'Dimsum Mentai' }).first()).toBeVisible()

  for (const viewport of [
    { width: 1280, height: 900 },
    { width: 1440, height: 900 },
    { width: 390, height: 844 },
    { width: 320, height: 640 },
  ]) {
    await page.setViewportSize(viewport)
    await expect(page.getByTestId('report-charts')).toBeVisible()
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
    expect(overflow, `horizontal overflow at ${viewport.width}px`).toBeLessThanOrEqual(1)
  }

  await page.setViewportSize({ width: 1440, height: 900 })
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    page.getByTestId('report-export-pdf').click(),
  ])
  const outDir = path.resolve(process.cwd(), '../.local/demo/evidence')
  fs.mkdirSync(outDir, { recursive: true })
  const target = path.join(outDir, 'report-charts-playwright.pdf')
  await download.saveAs(target)
  const bytes = fs.readFileSync(target)
  expect(bytes.subarray(0, 4).toString()).toBe('%PDF')
  expect(bytes.length).toBeGreaterThan(1500)
})
