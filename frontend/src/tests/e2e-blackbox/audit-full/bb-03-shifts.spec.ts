import { expect, test } from '@playwright/test'
import { evidence, login, openKasirShift, closeKasirShift } from './bb-helpers'

test.describe('BB-03 pembukaan dan penutupan shift', () => {
  test('BB-03-001 kasir membuka shift dengan hitung fisik', async ({ page }) => {
    await login(page, 'kasir')
    await page.goto('/inventory/open')
    await evidence(page, 'BB-03-001', ['BEFORE'])
    await openKasirShift(page)
    await expect(page.getByText(/Shift berhasil dibuka|Masih ada shift aktif/).first()).toBeVisible()
    await evidence(page, 'BB-03-001', ['AFTER'])
  })

  test('BB-03-002 menutup shift bersih lalu membuka ulang', async ({ page }) => {
    await openKasirShift(page)
    await evidence(page, 'BB-03-002', ['BEFORE'])
    await closeKasirShift(page)
    await expect(page.getByText(/Shift ditutup/)).toBeVisible()
    await evidence(page, 'BB-03-002', ['AFTER'])
    await openKasirShift(page)
    await expect(page.getByText(/Shift berhasil dibuka|Masih ada shift aktif/).first()).toBeVisible()
  })
})