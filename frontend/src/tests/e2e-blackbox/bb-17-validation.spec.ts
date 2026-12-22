import { expect, test } from '@playwright/test'
import { evidence, login } from './bb-helpers'

test.describe('BB-17 validasi input katalog', () => {
  test('BB-17-001 duplikat dan field wajib ditolak', async ({ page }) => {
    await login(page, 'owner')
    await page.goto('/owner/catalog')
    await expect(page.getByRole('heading', { name: 'Manajemen Katalog' })).toBeVisible()
    await page.getByRole('button', { name: 'Tambah Produk' }).click()
    await expect(page.getByTestId('catalog-name')).toBeVisible()

    await page.getByTestId('catalog-name').fill('BB Test Produk')
    await page.getByTestId('catalog-price').fill('15000')
    await page.getByTestId('catalog-unit').fill('porsi')
    await page.getByTestId('catalog-stock-mode').selectOption('independent')
    await page.getByTestId('catalog-category').selectOption({ label: 'Dimsum' })
    await page.getByRole('button', { name: 'Tambah Produk' }).click()
    await expect(page.getByText('Nama produk sudah digunakan. Gunakan nama lain.')).toBeVisible({ timeout: 10_000 })
    await evidence(page, 'BB-17-001', ['PROCESS'])

    await page.reload()
    await page.getByRole('button', { name: 'Tambah Produk' }).click()
    await page.getByTestId('catalog-name').fill('')
    await page.getByTestId('catalog-price').fill('')
    await page.getByTestId('catalog-unit').fill('')
    await page.getByRole('button', { name: 'Tambah Produk' }).click()
    await expect(page.getByText(/Kolom ini wajib diisi\./)).toBeVisible({ timeout: 10_000 })
    await evidence(page, 'BB-17-001', ['AFTER'])
  })
})