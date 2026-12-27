import { expect, test } from '@playwright/test'
import { evidence, login } from './bb-helpers'

test.describe('BB-12 riwayat transaksi', () => {
  test('BB-12-001 filter tunai dan paginasi riwayat transaksi', async ({ page }) => {
    await login(page, 'owner')
    await page.goto('/history')
    await expect(page.getByRole('heading', { name: 'Riwayat Transaksi' })).toBeVisible()
    const table = page.locator('table').filter({ has: page.locator('th', { hasText: /ID|Referensi|Transaksi/ }) }).first()
    await expect(table.locator('tbody tr').first()).toBeVisible()

    await page.getByRole('combobox').first().selectOption('Tunai')
    const filterResponse = page.waitForResponse((response) => {
      if (response.request().method() !== 'POST') return false
      if (!response.url().endsWith('/history')) return false
      return /"payment_method"\s*:\s*"tunai"/i.test(response.request().postData() ?? '')
    })
    await page.getByRole('button', { name: 'Terapkan filter' }).click()
    const response = await filterResponse
    expect(response.ok()).toBeTruthy()
    await expect(table.locator('tbody tr').first()).toBeVisible()
    await expect(table.locator('tbody tr').first()).toContainText('Tunai')
    const rows = table.locator('tbody tr')
    const count = await rows.count()
    expect(count).toBeGreaterThan(0)
    for (let index = 0; index < Math.min(count, 5); index += 1) {
      expect((await rows.nth(index).innerText()).toLowerCase()).toContain('tunai')
    }
    const first = (await rows.first().innerText()).trim()
    const nextPageResponse = page.waitForResponse((response) => {
      if (response.request().method() !== 'POST') return false
      if (!response.url().endsWith('/history')) return false
      return /"offset"\s*:\s*20([,}])?/i.test(response.request().postData() ?? '')
    })
    await page.getByRole('button', { name: 'Berikutnya' }).click()
    await nextPageResponse
    await expect(page.getByText(/Halaman 2 dari \d+/)).toBeVisible()
    const tableAfter = page.locator('table').filter({ has: page.locator('th', { hasText: /ID|Referensi|Transaksi/ }) }).first()
    const rowsAfter = tableAfter.locator('tbody tr')
    await expect(rowsAfter.first()).toBeVisible()
    const second = (await rowsAfter.first().innerText()).trim()
    expect(second).not.toBe(first)
    await evidence(page, 'BB-12-001', ['BEFORE', 'AFTER'])
    console.log(`BB-12 rows=${count} first=${first.slice(0, 200)}`)
  })
})