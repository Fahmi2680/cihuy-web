// F-01: UI riwayat kiriman — owner melihat dan membuka detail multi-item;
// kasir tidak melihat kiriman milik owner (scoping role di server + UI).
import { expect, login, openLogout, test } from './support'

test.describe('F-01 riwayat kiriman UI', () => {
  test.use({ shift: 'owner' })

  test('owner membuka daftar, detail multi-item, dan kasir tidak melihatnya', async ({ page }) => {
    await login(page, 'owner')
    await page.goto('/owner/catalog')
    await page.getByTestId('catalog-name').fill('Bahan Riwayat E2E')
    await page.getByTestId('catalog-price').fill('1000')
    await page.getByTestId('catalog-unit').fill('pcs')
    await page.getByTestId('catalog-stock-mode').selectOption('independent')
    await page.getByTestId('catalog-category').selectOption({ label: 'Dimsum' })
    await page.getByRole('button', { name: 'Tambah Produk', exact: true }).click()
    await expect(page.getByText(/ditambahkan/)).toBeVisible()

    await page.goto('/inventory/delivery')
    await expect(page.getByTestId('delivery-ref')).toHaveValue(/^KRM-\d{8}-\d{2,}$/)
    const ref = (await page.getByTestId('delivery-ref').inputValue()) as string
    const firstSelect = page.getByTestId('delivery-catalog-0')
    await page.getByRole('button', { name: /Tambah baris produk/ }).click()
    await firstSelect.selectOption({ label: 'Bahan Riwayat E2E (pcs)' })
    await page.getByTestId('delivery-qty-0').fill('24')
    await page.getByTestId('delivery-catalog-1').selectOption('5')
    await page.getByTestId('delivery-qty-1').fill('100')
    await page.getByTestId('delivery-source').fill('Riwayat E2E')
    await page.getByTestId('delivery-note').fill('uji UI history')
    await page.getByRole('button', { name: 'Terima Kiriman', exact: true }).click()
    await expect(page.getByText(/Kiriman diterima/)).toBeVisible()

    await page.goto('/inventory/history')
    await expect(page.getByRole('heading', { name: 'Riwayat Kiriman', exact: true })).toBeVisible()
    const row = page.getByRole('row', { name: new RegExp(ref.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')) })
    await expect(row).toBeVisible()
    await expect(row).toContainText('Riwayat E2E')
    await row.getByRole('button', { name: 'Detail', exact: true }).click()
    await expect(page.getByText(new RegExp(`Detail ${ref}`))).toBeVisible()
    await expect(page.getByText(/Bahan Riwayat E2E/)).toBeVisible()
    await expect(page.getByText('24', { exact: true })).toBeVisible()
    await expect(page.getByText('100', { exact: true })).toBeVisible()

    await page.goto('/owner/inventory')
    await expect(page.getByRole('heading', { name: 'Saldo & Ketersediaan Stok', exact: true })).toBeVisible()
    const stockRow = page.getByRole('row', { name: /Stok Gabungan Dimsum/ })
    await expect(stockRow).toBeVisible()
    await expect(stockRow).toContainText('independent')
    await expect(stockRow).toContainText('Tidak')

    const confirm = await openLogout(page)
    await confirm.click()
    await login(page, 'kasir')
    await page.goto('/inventory/history')
    await expect(page.getByRole('heading', { name: 'Riwayat Kiriman', exact: true })).toBeVisible()
    await expect(page.getByText(ref)).toHaveCount(0)
  })
})