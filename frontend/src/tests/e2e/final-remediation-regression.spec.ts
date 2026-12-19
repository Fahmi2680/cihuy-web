// Targeted browser regression for DEFECT-01/DEFECT-02 fixes.
import { expect, login, test } from './support'

test.describe('FIX-01 koreksi/refund catalog ID 0', () => {
  test.use({ shift: 'kasir' })

  test('owner retur parsial VIS-042 catalog 0 dengan refund 5000 tersimpan', async ({ page, control }) => {
    await login(page, 'owner')
    await page.goto('/owner/corrections')
    await expect(page.getByRole('heading', { name: 'Koreksi, Retur & Refund' })).toBeVisible()
    await page.getByLabel(/ID transaksi penjualan/i).fill('VIS-042')
    const reason = 'Retur pelanggan: ' + 'x'.repeat(180) + ' selesai'
    await page.getByLabel(/Alasan \(wajib\)/i).fill(reason)
    const row = page.locator('form tbody tr').first()
    await row.locator('input').nth(0).fill('0')
    await row.locator('input').nth(1).fill('1')
    await row.locator('select').nth(0).selectOption('Tunai')
    await row.locator('input').nth(2).fill('5000')
    await page.getByLabel(/operation_id/i).fill(`op-cat0-ui-${Date.now()}`)
    await page.getByRole('button', { name: 'Simpan koreksi', exact: true }).click()
    await expect(page.getByText(/Koreksi berhasil disimpan/)).toBeVisible({ timeout: 15_000 })
    const correctionRow = page.getByRole('row', { name: /Sale #VIS-042/ })
    await expect(correctionRow).toHaveCount(1)
    await expect(correctionRow).toContainText('Campuran · 5000')

    const rows = (await control('db-query', {
      sql: "select refund_method,refund_amount from correction where reference_id='VIS-042' order by id desc limit 1",
    })) as unknown[][]
    expect(rows[0]?.[0]).toBe('Campuran')
    expect(Number(rows[0]?.[1])).toBe(5000)
    const refundRows = (await control('db-query', {
      sql: "select count(*) from correction_item ci join correction c on c.id=ci.correction_id where c.reference_id='VIS-042' and ci.refund_method='Tunai' and ci.refund_amount=5000",
    })) as unknown[][]
    expect(Number(refundRows[0]?.[0])).toBe(1)
  })

  test('owner correction UI rejects empty/whitespace, negative, decimal and nonnumeric catalog id', async ({ page }) => {
    await login(page, 'owner')
    await page.goto('/owner/corrections')
    await expect(page.getByRole('heading', { name: 'Koreksi, Retur & Refund' })).toBeVisible()
    await page.getByLabel(/ID transaksi penjualan/i).fill('VIS-042')
    await page.getByLabel(/Alasan \(wajib\)/i).fill('Uji validasi ID produk')
    const row = page.locator('form tbody tr').first()
    await row.locator('input').nth(1).fill('1')
    await row.locator('select').nth(0).selectOption('Tunai')
    await page.getByLabel(/operation_id/i).fill(`op-invalid-ui-${Date.now()}`)

    let correctionPosts = 0
    page.on('request', (request) => {
      if (request.method() !== 'POST') return
      if (new URL(request.url()).pathname !== '/api/correction') return
      try {
        const body = JSON.parse(request.postData() ?? '{}') as { action?: string }
        if (body.action === 'add') correctionPosts += 1
      } catch {
        // Abaikan body non-JSON.
      }
    })

    for (const bad of ['', '   ', '-1', '1.5', 'abc']) {
      await row.locator('input').nth(0).fill(bad)
      await page.getByRole('button', { name: 'Simpan koreksi', exact: true }).click()
      if (bad.trim() === '') {
        // Input required boleh diblokir native; yang penting tidak dikonversi menjadi ID 0.
        await expect(page.getByText('Koreksi berhasil disimpan')).toHaveCount(0)
      } else {
        await expect(page.getByText('ID produk harus bilangan bulat tidak negatif.')).toBeVisible()
      }
    }
    expect(correctionPosts).toBe(0)
    expect(await page.locator('tbody tr', { hasText: 'Sale #VIS-042' }).count()).toBe(0)
  })
})

test.describe('FIX-02 notifikasi foto produk', () => {
  test.use({ shift: 'owner' })

  test('upload, replace, delete foto katalog ID 0 menampilkan notifikasi sukses dan state terbaru', async ({ page }) => {
    await login(page, 'owner')
    await page.goto('/owner/catalog')
    const catalogRow = page.locator('tbody tr', { hasText: 'Dimsum Mentai' }).first()
    await expect(catalogRow).toBeVisible()
    await catalogRow.getByRole('button', { name: 'Foto', exact: true }).click()
    const dialog = page.getByTestId('catalog-photo-dialog')
    await expect(dialog).toBeVisible()

    const makePng = async (color: string, label: string) => {
      const base64 = await page.evaluate(({ color, label }) => {
        const canvas = document.createElement('canvas')
        canvas.width = 200
        canvas.height = 150
        const ctx = canvas.getContext('2d')!
        ctx.fillStyle = color
        ctx.fillRect(0, 0, 200, 150)
        ctx.fillStyle = '#fff'
        ctx.font = 'bold 24px sans-serif'
        ctx.fillText(label, 24, 84)
        return canvas.toDataURL('image/png').split(',')[1]
      }, { color, label })
      return Buffer.from(base64, 'base64')
    }

    const input = dialog.getByTestId('catalog-photo-input')
    await input.setInputFiles({ name: 'zero-1.png', mimeType: 'image/png', buffer: await makePng('#c0000a', 'ZERO 1') })
    await expect(dialog.getByText('Foto produk berhasil disimpan.')).toBeVisible({ timeout: 15_000 })
    await expect(dialog.getByText('Foto produk tersimpan.')).toBeVisible()
    const img = dialog.locator('[data-testid="product-photo"]').first()
    await expect(img).toBeVisible()
    const firstSrc = await img.getAttribute('src')
    expect(firstSrc).toMatch(/\/api\/catalog-photo\/product_photos\//)
    await expect(dialog.getByText('Foto produk berhasil disimpan.')).toHaveCount(1)

    // Dismiss success alert before replace so the second notice is asserted independently.
    await dialog.getByRole('button', { name: 'Tutup peringatan' }).click()
    await expect(dialog.getByText('Foto produk berhasil disimpan.')).toHaveCount(0)
    await input.setInputFiles({ name: 'zero-2.png', mimeType: 'image/png', buffer: await makePng('#1d4ed8', 'ZERO 2') })
    await expect(dialog.getByText('Foto produk berhasil disimpan.')).toBeVisible({ timeout: 15_000 })
    await expect.poll(async () => await img.getAttribute('src'), { timeout: 15_000 }).not.toBe(firstSrc)
    await expect(dialog.getByText('Foto produk berhasil disimpan.')).toHaveCount(1)

    await dialog.getByTestId('catalog-photo-delete').click()
    await expect(dialog.getByText('Foto produk dihapus.')).toBeVisible({ timeout: 15_000 })
    await expect(dialog.getByText('Belum ada foto; placeholder akan ditampilkan.')).toBeVisible()
    await expect(dialog.getByTestId('product-photo-placeholder').first()).toBeVisible()
    await expect(dialog.getByText('Foto produk dihapus.')).toHaveCount(1)

    // Mobile dialog tetap rapi dan tanpa horizontal overflow.
    await page.setViewportSize({ width: 390, height: 844 })
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
    expect(overflow).toBeLessThanOrEqual(1)
    await expect(dialog).toBeVisible()
  })
})
