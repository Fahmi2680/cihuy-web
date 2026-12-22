import { expect, test } from '@playwright/test'
import { evidence, login, openKasirShift } from './bb-helpers'

test.describe('BB-05 penerimaan dan riwayat kiriman', () => {
  test('BB-05-001 kasir menerima kiriman stok', async ({ page }) => {
    await openKasirShift(page)
    await page.goto('/inventory/delivery')
    await expect(page.getByRole('heading', { name: 'Terima Kiriman Stok' })).toBeVisible()
    await evidence(page, 'BB-05-001', ['BEFORE'])

    await page.getByTestId('delivery-catalog-0').selectOption({ label: 'Es Teh Manis (gelas)' })
    await page.getByTestId('delivery-qty-0').fill('10')
    await page.getByTestId('delivery-source').fill('Supplier BB-05')
    await page.getByTestId('delivery-note').fill('Uji penerimaan kiriman')
    await page.getByRole('button', { name: 'Terima Kiriman' }).click()
    await expect(page.getByText(/Kiriman diterima|Kiriman sudah tercatat/i)).toBeVisible({ timeout: 10_000 })
    await evidence(page, 'BB-05-001', ['AFTER'])
  })

  test('BB-05-002 riwayat kiriman berpindah halaman', async ({ page }) => {
    await login(page, 'kasir')
    await page.goto('/inventory/history')
    await expect(page.getByRole('heading', { name: 'Riwayat Kiriman' })).toBeVisible()
    await evidence(page, 'BB-05-002', ['BEFORE'])

    const first = page.locator('table').first().locator('tbody tr').first()
    const firstRef = (await first.locator('td').first().innerText()).trim()
    await page.getByRole('button', { name: 'Berikutnya' }).click()
    await expect(page.getByText(/Halaman 2 dari/)).toBeVisible({ timeout: 10_000 })
    const secondFirst = (await page.locator('table').first().locator('tbody tr').first().locator('td').first().innerText()).trim()
    expect(secondFirst).not.toBe(firstRef)
    await evidence(page, 'BB-05-002', ['AFTER'])
  })
})