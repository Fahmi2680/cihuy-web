import { expect, test } from '@playwright/test'
import { evidence, login } from './bb-helpers'

test.describe('BB-08 mutasi stok', () => {
  test('BB-08-001 riwayat mutasi stok menampilkan entri', async ({ page }) => {
    await login(page, 'owner')
    await page.goto('/owner/inventory')
    await expect(page.getByRole('heading', { name: 'Inventori & Mutasi Stok' })).toBeVisible()
    await page.getByRole('tab', { name: /Riwayat Mutasi/ }).click()
    await expect(page.getByRole('heading', { name: 'Riwayat Mutasi Stok' })).toBeVisible()
    const table = page.locator('table').filter({ has: page.locator('th', { hasText: 'Tipe' }) }).first()
    await expect(table.locator('tbody tr').first()).toBeVisible()
    const count = await table.locator('tbody tr').count()
    expect(count).toBeGreaterThan(0)
    const text = (await table.locator('tbody tr').first().innerText()).trim()
    expect(text.length).toBeGreaterThan(10)
    await evidence(page, 'BB-08-001', ['BEFORE', 'AFTER'])
    console.log(`BB-08 rows=${count} first=${text.slice(0, 200)}`)
  })
})