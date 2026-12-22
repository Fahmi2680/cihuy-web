import { expect, test } from '@playwright/test'
import { addProduct, evidence, openKasirShift, payCash, payQris, payCombination } from './bb-helpers'

test.describe('BB-07 kasir dan pembayaran', () => {
  test('BB-07-001 kasir memindahkan produk dan membayar tunai', async ({ page }) => {
    await openKasirShift(page)
    await page.goto('/pos')
    await expect(page.getByRole('heading', { name: /POS/i })).toBeVisible()
    await evidence(page, 'BB-07-001', ['BEFORE'])
    await addProduct(page, 'Dimsum Mentai')
    await payCash(page, 30000)
    await evidence(page, 'BB-07-001', ['AFTER'])
  })

  test('BB-07-002 kasir memindahkan produk dan membayar QRIS', async ({ page }) => {
    await openKasirShift(page)
    await page.goto('/pos')
    await expect(page.getByRole('heading', { name: /POS/i })).toBeVisible()
    await evidence(page, 'BB-07-002', ['BEFORE'])
    await addProduct(page, 'Dimsum Mentai Keju')
    await payQris(page)
    await evidence(page, 'BB-07-002', ['AFTER'])
  })

  test('BB-07-003 kombinasi QRIS dan tunai', async ({ page }) => {
    await openKasirShift(page)
    await page.goto('/pos')
    await expect(page.getByRole('heading', { name: /POS/i })).toBeVisible()
    await evidence(page, 'BB-07-003', ['BEFORE'])
    await addProduct(page, 'Dimsum Mentai')
    await addProduct(page, 'Dimsum Mix')
    await payCombination(page, 20000, 35000)
    await evidence(page, 'BB-07-003', ['AFTER'])
  })
})