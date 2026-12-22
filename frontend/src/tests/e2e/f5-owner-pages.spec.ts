// F5 owner pages: smoke-render the three new/updated screens against the
// isolated fixture harness (own backend+DB+Vite), never 5173/8780.
import { test, expect, login } from './support'

test.describe('F5 owner pages', () => {
  test.use({ shift: 'owner' })

  test('owner inventory renders the F5 discrepancy section', async ({ page }) => {
    await login(page, 'owner')
    await page.goto('/owner/inventory')
    await expect(page.getByRole('heading', { name: 'Inventori & Mutasi Stok' })).toBeVisible()
    // Tab default adalah Saldo Stok; bagian F5 dibuka eksplisit.
    await page.getByRole('tab', { name: /Selisih Stok/ }).click()
    await expect(page.getByText('Temuan Selisih Stok (F5)')).toBeVisible()
  })

  test('owner corrections page loads and shows empty history', async ({ page }) => {
    await login(page, 'owner')
    await page.goto('/owner/corrections')
    await expect(page.getByRole('heading', { name: 'Koreksi, Retur & Refund' })).toBeVisible()
    await expect(page.getByText('Belum ada koreksi')).toBeVisible()
  })

  test('owner accounts page loads the cashier list', async ({ page }) => {
    await login(page, 'owner')
    await page.goto('/owner/accounts')
    await expect(page.getByRole('heading', { name: 'Manajemen Akun Owner/Kasir' })).toBeVisible()
    await expect(page.getByRole('cell', { name: 'e2e.owner' })).toBeVisible()
    await expect(page.getByRole('cell', { name: 'e2e.kasir' })).toBeVisible()
  })
})