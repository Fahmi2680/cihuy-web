import { expect, test } from '@playwright/test'
import { evidence, login } from './bb-helpers'

test.describe('BB-14 backup dan recovery', () => {
  test('BB-14-001 buat backup dan verifikasi', async ({ page }) => {
    await login(page, 'owner')
    await page.goto('/owner/backup')
    await expect(page.getByRole('heading', { name: 'Backup & Recovery' })).toBeVisible()
    await evidence(page, 'BB-14-001', ['BEFORE'])

    await page.getByRole('button', { name: 'Buat backup' }).click()
    await expect(page.getByText('Backup dibuat dan diverifikasi.')).toBeVisible({ timeout: 20_000 })
    await page.getByRole('button', { name: 'Perbarui daftar' }).click()
    await page.getByRole('button', { name: 'Verifikasi' }).first().click()
    await expect(page.getByText('Backup berhasil diverifikasi.')).toBeVisible({ timeout: 20_000 })
    await evidence(page, 'BB-14-001', ['AFTER'])
  })
})