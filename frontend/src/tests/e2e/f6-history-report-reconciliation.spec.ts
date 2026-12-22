// F6 end-to-end: kasir membuka riwayat/detail dan mengunggah bukti QRIS,
// owner memuat laporan, rekonsiliasi QRIS, dan backup. Semua data berasal dari
// fixture backend yang terpisah, bukan database operasional.
import { expect, login, openLogout, test } from './support'

const jpeg = Buffer.from([0xff, 0xd8, 0xff, 0xe0, 0x00, 0x10, 0x00, 0x00, 0x01, 0x03, 0x01, 0x22, 0x00, 0x01, 0x01, 0x00, 0xff, 0xd9])

test.use({ shift: 'kasir' })

test('F6 riwayat, bukti QRIS, laporan, rekonsiliasi dan backup', async ({ page }) => {
  await login(page, 'kasir')
  await page.goto('/history')
  const row = page.getByRole('row', { name: /VIS-042/ })
  await expect(row).toBeVisible()
  await expect(row).toContainText('Kombinasi')
  await row.getByRole('button', { name: 'Detail', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Detail Transaksi' })).toBeVisible()
  await expect(page.getByText('VIS-042').first()).toBeVisible()

  const input = page.locator('input[type="file"]')
  await input.setInputFiles({ name: 'bukti-qris.jpg', mimeType: 'image/jpeg', buffer: jpeg })
  await page.getByRole('button', { name: 'Upload', exact: true }).click()
  await expect(page.getByTestId('qris-evidence-card')).toBeVisible()
  await expect(page.getByText('Bukti pembayaran sudah diunggah.')).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Upload bukti QRIS' })).toHaveCount(0)
  await expect(page.getByText(/menunggu/i).first()).toBeVisible()

  await page.goto('/shift-history')
  const shiftRow = page.getByRole('row', { name: /#42/ })
  await expect(shiftRow).toBeVisible()
  await expect(shiftRow).toContainText('e2e.kasir')

  const confirm = await openLogout(page)
  await confirm.click()
  await login(page, 'owner')

  await page.goto('/transactions/VIS-042')
  await expect(page.getByRole('heading', { name: 'Detail Transaksi' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Bukti QRIS', exact: true })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Lihat bukti' })).toBeVisible()

  await page.goto('/owner/reports')
  await expect(page.getByRole('heading', { name: 'Laporan Keuangan', exact: true })).toBeVisible()
  await expect(page.getByText(/Rp40\.000/).first()).toBeVisible()
  await expect(page.getByText('Penjualan bruto')).toBeVisible()

  await page.goto('/owner/qris-reconciliation')
  await page.getByLabel(/Nominal merchant QRIS/).fill('25000')
  await page.getByRole('button', { name: /Simpan & hitung selisih/ }).click()
  await expect(page.getByText(/selisih Rp0/)).toBeVisible()
  await expect(page.getByText('Sesuai').first()).toBeVisible()

  await page.goto('/owner/backup')
  await page.getByRole('button', { name: 'Buat backup', exact: true }).click()
  await expect(page.getByText('Backup dibuat dan diverifikasi.')).toBeVisible()
  await expect(page.getByText('Valid').first()).toBeVisible()
  await expect(page.getByText(/foto:/).first()).toBeVisible()
})

test('F6 upload PDF bukti QRIS menyembunyikan form dan bertahan setelah refresh', async ({ page }) => {
  const pdf = Buffer.from('%PDF-1.7\n%f6-proof\n%%EOF\n')
  await login(page, 'owner')
  await page.goto('/transactions/VIS-042')
  await expect(page.getByRole('heading', { name: 'Detail Transaksi' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Upload bukti QRIS' })).toBeVisible()
  await page.locator('input[type="file"]').setInputFiles({ name: 'bukti.pdf', mimeType: 'application/pdf', buffer: pdf })
  await page.getByRole('button', { name: 'Upload', exact: true }).click()
  await expect(page.getByTestId('qris-evidence-card')).toBeVisible()
  await expect(page.getByText('Bukti pembayaran sudah diunggah.')).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Upload bukti QRIS' })).toHaveCount(0)
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Detail Transaksi' })).toBeVisible()
  await expect(page.getByTestId('qris-evidence-card')).toBeVisible()
  await expect(page.getByText('Bukti pembayaran sudah diunggah.')).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Upload bukti QRIS' })).toHaveCount(0)
})