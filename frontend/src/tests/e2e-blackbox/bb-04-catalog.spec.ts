import { expect, test } from '@playwright/test'
import { evidence, login, shot } from './bb-helpers'

test.describe('BB-04 katalog dan foto produk', () => {
  test('BB-04-001 tambah produk, unggah foto, edit dan aktifkan/nonaktifkan', async ({ page }) => {
    await login(page, 'owner')
    await page.goto('/owner/catalog')
    await expect(page.getByRole('heading', { name: 'Manajemen Katalog' })).toBeVisible()
    await page.getByRole('tab', { name: /Semua/ }).click()
    await evidence(page, 'BB-04-001', ['BEFORE'])

    const name = 'BB Test Produk'
    const row = page.getByRole('row', { name: new RegExp(name) })
    if ((await row.count()) === 0) {
      await page.getByTestId('catalog-name').fill(name)
      await page.getByTestId('catalog-price').fill('15000')
      await page.getByTestId('catalog-type').selectOption('eceran')
      await page.getByTestId('catalog-unit').fill('porsi')
      await page.getByTestId('catalog-stock-mode').selectOption('independent')
      await page.getByTestId('catalog-category').selectOption({ label: 'Dimsum' })
      await page.getByRole('button', { name: 'Tambah Produk' }).click()
      await expect(page.getByRole('row', { name: new RegExp(name) })).toBeVisible()
    }

    const target = page.getByRole('row', { name: new RegExp(name) })
    await expect(target).toBeVisible()

    const photoDialog = page.getByTestId('catalog-photo-dialog')
    await target.getByRole('button', { name: 'Foto' }).click()
    await expect(photoDialog).toBeVisible()
    const pngBase64 = await page.evaluate(() => {
      const canvas = document.createElement('canvas')
      canvas.width = 200
      canvas.height = 150
      const ctx = canvas.getContext('2d')!
      ctx.fillStyle = '#c81e1e'
      ctx.fillRect(0, 0, 200, 150)
      ctx.fillStyle = '#fff'
      ctx.font = 'bold 24px sans-serif'
      ctx.fillText('BB', 70, 85)
      return canvas.toDataURL('image/png').split(',')[1]
    })
    await photoDialog.getByTestId('catalog-photo-input').setInputFiles({
      name: 'bb-test-produk.png',
      mimeType: 'image/png',
      buffer: Buffer.from(pngBase64, 'base64'),
    })
    await expect(photoDialog.getByText(/Foto produk berhasil disimpan|foto produk tersimpan/i)).toBeVisible({ timeout: 10_000 })
    await photoDialog.getByRole('button', { name: 'Tutup', exact: true }).click()
    await expect(photoDialog).toBeHidden()
    await shot(page, 'BB-04-001', 'PROCESS')

    const editModal = page.getByTestId('catalog-edit-modal')
    await target.getByRole('button', { name: 'Edit' }).click()
    await expect(editModal).toBeVisible()
    await editModal.getByLabel('Harga').fill('16000')
    await editModal.getByTestId('catalog-edit-save').click()
    await expect(page.getByText(/perubahan berhasil|produk diperbarui/i)).toBeVisible({ timeout: 10_000 })
    await expect(page.getByRole('row', { name: new RegExp(name) })).toContainText('Rp16.000')
    await shot(page, 'BB-04-001', 'AFTER')

    const statusDialog = page.getByTestId('catalog-status-dialog')
    const freshRow = page.getByRole('row', { name: new RegExp(name) })
    if (await freshRow.getByRole('button', { name: 'Nonaktifkan' }).count() === 0) {
      await freshRow.getByRole('button', { name: 'Aktifkan' }).click()
      await expect(statusDialog).toBeVisible()
      await statusDialog.getByRole('button', { name: 'Aktifkan Kembali' }).click()
    }
    await freshRow.getByRole('button', { name: 'Nonaktifkan' }).click()
    await expect(statusDialog).toBeVisible()
    await statusDialog.getByRole('button', { name: 'Nonaktifkan' }).click()
    await page.getByRole('tab', { name: /Nonaktif/ }).click()
    const inactiveRow = page.getByRole('row', { name: new RegExp(name) })
    await expect(inactiveRow.getByText('Nonaktif', { exact: true })).toBeVisible()
    await inactiveRow.getByRole('button', { name: 'Aktifkan' }).click()
    await expect(statusDialog).toBeVisible()
    await statusDialog.getByRole('button', { name: 'Aktifkan Kembali' }).click()
    await page.getByRole('tab', { name: /Aktif/ }).first().click()
    await expect(page.getByRole('row', { name: new RegExp(name) }).getByText('Aktif', { exact: true })).toBeVisible()
  })
})