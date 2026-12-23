import { expect, login, test } from './support'

test.use({ trace: 'off', screenshot: 'off', video: 'off' })

async function openInitial(page: import('./support').Page) {
  await expect(page.getByRole('button', { name: 'Catat Saldo Awal' })).toBeVisible()
  await page.getByRole('button', { name: 'Catat Saldo Awal' }).click()
  const dialog = page.getByRole('dialog', { name: 'Catat Saldo Awal' })
  await expect(dialog).toBeVisible()
  return dialog
}

test.describe('Saldo awal inventori production', () => {
  test('desktop 1440: validasi, ringkasan, batal, simpan 100 dan mutasi terlihat', async ({ page, control }) => {
    await control('initial-fixture')
    await page.setViewportSize({ width: 1440, height: 900 })
    await login(page, 'owner')
    await page.goto('/owner/inventory')
    let dialog = await openInitial(page)
    await expect(dialog.getByTestId('initial-qty-5')).toHaveValue('0')
    await expect(dialog.getByText(/nama produk|ID produk/i)).toHaveCount(0)
    await dialog.getByTestId('initial-qty-5').fill('100')
    await dialog.getByRole('button', { name: 'Simpan Saldo Awal' }).click()
    await expect(page.getByRole('heading', { name: 'Konfirmasi Saldo Awal' })).toBeVisible()
    const confirmDialog = page.getByRole('dialog', { name: 'Konfirmasi Saldo Awal' })
    await expect(confirmDialog.getByText('100 buah')).toBeVisible()
    await expect(confirmDialog.getByTestId('initial-total')).toHaveText('100')
    await confirmDialog.getByRole('button', { name: 'Batal' }).click()
    await expect(page.getByRole('dialog')).toHaveCount(0)
    expect(await control('db-query', { sql: 'select count(*) from initial_inventory_balance' })).toEqual([[0]])

    dialog = await openInitial(page)
    await dialog.getByTestId('initial-qty-5').fill('100')
    await dialog.getByRole('button', { name: 'Simpan Saldo Awal' }).click()
    const response = page.waitForResponse(r => r.url().endsWith('/api/initial-inventory') && r.request().method() === 'POST')
    await page.getByRole('dialog').getByRole('button', { name: 'Simpan Saldo Awal' }).click()
    expect((await response).status()).toBe(200)
    await expect(page.getByText('Saldo awal berhasil dicatat.')).toBeVisible()
    await expect(page.getByText('Saldo awal telah dicatat')).toBeVisible()
    await expect(page.getByRole('button', { name: 'Catat Saldo Awal' })).toHaveCount(0)
    expect(await control('db-query', { sql: 'select quantity,actor,type,reason from stock_movement where reference_id is not null' }))
      .toEqual([[100, 'e2e.owner', 'awal', 'Saldo awal inventori']])
    expect(await control('db-query', { sql: 'select total_quantity,item_count from initial_inventory_balance' })).toEqual([[100, 1]])

    await page.getByRole('tab', { name: 'Riwayat Mutasi' }).click()
    const row = page.locator('tr', { hasText: 'Saldo awal inventori' })
    await expect(row).toHaveCount(1)
    await expect(row).toContainText('e2e.owner')
    await expect(row).toContainText('100')
  })

  test('mobile 320: modal responsif, saldo nol diterima dan tombol hilang', async ({ page, control }) => {
    await control('initial-fixture')
    await page.setViewportSize({ width: 320, height: 640 })
    await login(page, 'owner')
    await page.goto('/owner/inventory')
    const dialog = await openInitial(page)
    expect(await dialog.evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1)
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(1)
    for (const controlEl of [
      dialog.getByTestId('initial-qty-5'),
      dialog.getByRole('button', { name: 'Batal' }),
      dialog.getByRole('button', { name: 'Simpan Saldo Awal' }),
    ]) {
      await controlEl.scrollIntoViewIfNeeded()
      await expect(controlEl).toBeInViewport({ ratio: 0.99 })
    }
    await dialog.getByTestId('initial-qty-5').fill('0')
    await dialog.getByRole('button', { name: 'Simpan Saldo Awal' }).click()
    await expect(page.getByRole('heading', { name: 'Konfirmasi Saldo Awal' })).toBeVisible()
    const response = page.waitForResponse(r => r.url().endsWith('/api/initial-inventory') && r.request().method() === 'POST')
    await page.getByRole('dialog').getByRole('button', { name: 'Simpan Saldo Awal' }).click()
    expect((await response).status()).toBe(200)
    await expect(page.getByText('Saldo awal telah dicatat')).toBeVisible()
    await expect(page.getByRole('button', { name: 'Catat Saldo Awal' })).toHaveCount(0)
    expect(await control('db-query', { sql: 'select total_quantity,item_count from initial_inventory_balance' })).toEqual([[0, 1]])
  })

  test('mobile 390: angka negatif dan pecahan ditolak, batal tidak menyimpan', async ({ page, control }) => {
    await control('initial-fixture')
    await page.setViewportSize({ width: 390, height: 844 })
    await login(page, 'owner')
    await page.goto('/owner/inventory')
    const dialog = await openInitial(page)
    expect(await dialog.evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1)
    const input = dialog.getByTestId('initial-qty-5')
    for (const bad of ['-1', '1.5']) {
      await input.fill(bad)
      await dialog.getByRole('button', { name: 'Simpan Saldo Awal' }).click()
      await expect(dialog.getByRole('alert')).toContainText('bilangan bulat 0–1000000')
      await expect(page.getByRole('heading', { name: 'Konfirmasi Saldo Awal' })).toHaveCount(0)
    }
    await dialog.getByRole('button', { name: 'Batal' }).click()
    await expect(page.getByRole('dialog')).toHaveCount(0)
    expect(await control('db-query', { sql: 'select count(*) from initial_inventory_balance' })).toEqual([[0]])
  })
})
