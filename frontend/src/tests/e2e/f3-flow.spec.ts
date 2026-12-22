// F3 browser flow: open shift, delivery, close (with discrepancy), owner catalog/inventory.
// Runs against the isolated support.ts harness (own backend+DB+Vite), never 5173/8780.
import { test, expect, login } from './support'
import path from 'node:path'

import { fileURLToPath } from 'node:url'
const SCREENS = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../../../.local/playwright/screenshots/f3/screens')
import { mkdirSync } from 'node:fs'
mkdirSync(SCREENS, { recursive: true })

async function shot(page, name: string) {
  await page.screenshot({ path: path.join(SCREENS, `${name}.png`), fullPage: true })
}

test.describe('F3 shift & inventory flow', () => {
  test.use({ shift: 'none' })

  test('kasir opens a shift (physical 0/incoming accepted)', async ({ page }) => {
    await login(page, 'kasir')
    await page.goto('/inventory/open')
    await expect(page.getByRole('heading', { name: 'Buka Shift' })).toBeVisible()
    await page.getByTestId('open-incoming').fill('0')
    await page.getByTestId('open-physical').fill('100')
    await page.getByTestId('open-float').fill('50000')
    await page.getByRole('button', { name: 'Buka Shift' }).click()
    await expect(page.getByText(/Shift berhasil dibuka/)).toBeVisible()
    await expect(page.getByText(/136 pcs/)).toBeVisible()
    await shot(page, '01-open-shift')
  })
})

test.describe('F3 delivery', () => {
  test.use({ shift: 'kasir' })

  test('kasir receives delivery and stock increases once', async ({ page }) => {
    await login(page, 'kasir')
    await page.goto('/inventory/delivery')
    await expect(page.getByRole('heading', { name: 'Terima Kiriman Stok' })).toBeVisible()
    await expect(page.getByTestId('delivery-ref')).toHaveValue(/^KRM-\d{8}-\d{2,}$/)
    await expect(page.getByText('Nomor kiriman dibuat otomatis oleh sistem.')).toBeVisible()
    await page.getByTestId('delivery-catalog-0').selectOption('5'); await page.getByTestId('delivery-qty-0').fill('40')
    await page.getByRole('button', { name: 'Terima Kiriman' }).click()
    await expect(page.getByText(/Kiriman diterima/)).toBeVisible()
    await expect(page.getByText(/176 pcs/)).toBeVisible() // 136 + 40
    // Next delivery obtains the next automatic reference (manual refs are closed).
    await expect(page.getByTestId('delivery-ref')).toHaveValue(/^KRM-\d{8}-\d{2,}$/)
    await page.getByTestId('delivery-catalog-0').selectOption('5'); await page.getByTestId('delivery-qty-0').fill('40')
    await page.getByRole('button', { name: 'Terima Kiriman' }).click()
    await expect(page.getByText(/Kiriman diterima/)).toBeVisible()
    await expect(page.getByText(/216 pcs/)).toBeVisible()
    await shot(page, '02-delivery')
  })
})

test.describe('F3 close with discrepancy', () => {
  test.use({ shift: 'kasir' })

  test('kasir closes shift, records pending discrepancy without changing stock', async ({ page }) => {
    await login(page, 'kasir')
    await page.goto('/inventory/close')
    await expect(page.getByRole('heading', { name: 'Tutup Shift' })).toBeVisible()
    await expect(page.getByText(/Pratinjau Penutupan/)).toBeVisible()
    // expected = 150000 float + 15000 cash - 0 = 165000; physical 133 vs stock 136 -> -3
    await page.getByTestId('close-physical').fill('133')
    await page.getByTestId('close-expenses').fill('0')
    await page.getByRole('button', { name: 'Perbarui Pratinjau' }).click()
    await page.getByTestId('close-deposit').fill('165000')
    await page.getByTestId('close-reason').fill('Selisih stok uji E2E')
    await page.getByRole('button', { name: 'Tutup Shift' }).click()
    await expect(page.getByTestId('confirm-close-dialog')).toBeVisible()
    await page.getByRole('button', { name: 'Confirm', exact: true }).click()
    await expect(page.getByText(/Shift ditutup/)).toBeVisible()
    await expect(page.getByText(/Selisih stok:.*#5.*-3/)).toBeVisible()
    await expect(page.getByText(/discrepancy pending/)).toBeVisible()
    await expect(page.getByText(/stok sistem tidak diubah/)).toBeVisible()
    await shot(page, '03-close-discrepancy')
  })
})

test.describe('F3 close without discrepancy', () => {
  test.use({ shift: 'kasir' })

  test('kasir closes without diff and reason field is conditional', async ({ page }) => {
    await login(page, 'kasir')
    await page.goto('/inventory/close')
    await expect(page.getByRole('heading', { name: 'Tutup Shift' })).toBeVisible()
    await expect(page.getByText(/Pratinjau Penutupan/)).toBeVisible()
    // expected = 150000 float + 15000 cash - 0 = 165000; physical 136 == stock 136.
    await page.getByTestId('close-physical').fill('136')
    await page.getByTestId('close-expenses').fill('0')
    await page.getByRole('button', { name: 'Perbarui Pratinjau' }).click()
    await page.getByTestId('close-deposit').fill('165000')
    await expect(page.getByTestId('close-reason')).toHaveCount(0)
    await page.getByRole('button', { name: 'Tutup Shift' }).click()
    await expect(page.getByTestId('confirm-close-dialog')).toBeVisible()
    await page.getByRole('button', { name: 'Confirm', exact: true }).click()
    await expect(page.getByText(/Shift ditutup/)).toBeVisible()
    await expect(page.getByText(/selisih kas Rp0/)).toBeVisible()
    await expect(page.getByText(/Selisih stok 0/)).toBeVisible()
  })
})

test.describe('F3 close reason policy UI', () => {
  test.use({ shift: 'kasir' })

  test('unknown reason option is available when stock differs', async ({ page }) => {
    await login(page, 'kasir')
    await page.goto('/inventory/close')
    await expect(page.getByRole('heading', { name: 'Tutup Shift' })).toBeVisible()
    await page.getByTestId('close-physical').fill('133')
    await page.getByTestId('close-expenses').fill('0')
    await page.getByRole('button', { name: 'Perbarui Pratinjau' }).click()
    await page.getByTestId('close-deposit').fill('165000')
    await expect(page.getByTestId('close-reason')).toBeVisible()
    await page.getByTestId('close-reason-unknown').click()
    await expect(page.getByTestId('close-reason')).toHaveValue('Penyebab belum diketahui; perlu pemeriksaan Owner')
  })
})

test.describe('F3 owner catalog & inventory', () => {
  test.use({ shift: 'owner' })

  test('owner adds a product and it appears in catalog', async ({ page }) => {
    await login(page, 'owner')
    await page.goto('/owner/catalog')
    await expect(page.getByRole('heading', { name: 'Manajemen Katalog' })).toBeVisible()
    await page.getByTestId('catalog-name').fill('Es Campur Uji')
    await page.getByTestId('catalog-price').fill('12000')
    await page.getByTestId('catalog-unit').fill('porsi')
    await page.getByTestId('catalog-stock-mode').selectOption('untracked')
    await page.getByTestId('catalog-category').selectOption({ label: 'Dimsum' })
    await page.getByRole('button', { name: 'Tambah Produk' }).click()
    await expect(page.getByText(/ditambahkan/)).toBeVisible()
    const addedRow = page.getByRole('row', { name: /Es Campur Uji/ })
    await expect(addedRow.getByRole('cell', { name: 'Es Campur Uji', exact: true })).toBeVisible()
    await shot(page, '04-catalog')
  })

  test('owner inventory page renders movements and discrepancy section', async ({ page }) => {
    await login(page, 'owner')
    await page.goto('/owner/inventory')
        await expect(page.getByRole('heading', { name: 'Inventori & Mutasi Stok' })).toBeVisible()
        await page.getByRole('tab', { name: /Riwayat Mutasi/ }).click()
        await expect(page.getByRole('button', { name: 'Perbarui' })).toBeVisible()
    await shot(page, '05-inventory')
  })
})
