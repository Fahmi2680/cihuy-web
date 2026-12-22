import { expect, test } from '@playwright/test'
import { evidence, login, testPassword } from './bb-helpers'

test.describe('BB-02 manajemen akun kasir', () => {
  test('BB-02-001 tambah, nonaktifkan dan aktifkan akun kasir', async ({ page }) => {
    await login(page, 'owner')
    await page.goto('/owner/accounts')
    await expect(page.getByRole('heading', { name: 'Manajemen Akun Owner/Kasir' })).toBeVisible()
    await evidence(page, 'BB-02-001', ['BEFORE'])

    const row = page.getByRole('row', { name: 'bb.kasir' })
    if ((await row.count()) === 0) {
      await page.getByLabel('Nama akun').fill('bb.kasir')
      await page.getByLabel('Kata sandi (minimal 8)').fill(testPassword())
      await page.getByLabel('Peran').selectOption('kasir')
      await page.getByRole('button', { name: 'Tambah akun' }).click()
      await expect(page.getByText(/Akun bb\.kasir \(kasir\) dibuat/)).toBeVisible({ timeout: 10_000 })
    }

    const target = page.getByRole('row', { name: 'bb.kasir' })
    await expect(target).toBeVisible()
    await expect(target.getByText('Kasir', { exact: true })).toBeVisible()
    await expect(target.getByText('Aktif', { exact: true })).toBeVisible()

    await target.getByRole('button', { name: 'Nonaktifkan' }).click()
    await expect(target.getByText('Nonaktif', { exact: true })).toBeVisible()
    await expect(target.getByRole('button', { name: 'Aktifkan' })).toBeVisible()
    await target.getByRole('button', { name: 'Aktifkan' }).click()
    await expect(target.getByText('Aktif', { exact: true })).toBeVisible()
    await evidence(page, 'BB-02-001', ['AFTER'])
  })
})