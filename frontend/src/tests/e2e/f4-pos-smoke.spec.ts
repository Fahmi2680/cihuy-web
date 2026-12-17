// F4 smoke: kasir membuka POS, menambah paket, membayar tunai, dan
// menerima struk digital dari server pada fixture backend yang sudah ada.
import { expect, login, test } from './support'

test.use({ shift: 'kasir' })

test('F4 POS: keranjang, pembayaran tunai, dan struk digital', async ({ page }) => {
  await login(page, 'kasir')
  await page.goto('/pos')
  await expect(page.getByText('POS • Shift Pagi')).toBeVisible()

  await page.getByRole('button', { name: /Dimsum Mentai Keju/ }).click()
  await expect(page.getByText('Subtotal (estimasi)')).toBeVisible()

  await page.getByLabel('Uang diterima').fill('100000')
  await page.getByRole('button', { name: /Bayar & simpan/ }).click()

  await expect(page.getByRole('heading', { name: 'Struk Digital' })).toBeVisible()
  await expect(page.getByText(/Rp25\.000/).first()).toBeVisible()
  await expect(page.getByText(/Rp75\.000/)).toBeVisible()
})