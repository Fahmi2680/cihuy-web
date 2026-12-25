import { expect, test } from '@playwright/test'
import { evidence, login, shot } from './bb-helpers'

const rows = (page: import('@playwright/test').Page) =>
  page
    .locator('table')
    .filter({ has: page.locator('th', { hasText: 'Transaksi' }) })
    .locator('tbody tr')
const ids = async (page: import('@playwright/test').Page) =>
  rows(page).evaluateAll((trs) =>
    trs.map((tr) => tr.getAttribute('data-correction-id') ?? ''),
  )
const actions = async (page: import('@playwright/test').Page) =>
  rows(page).evaluateAll((trs) =>
    trs.map((tr) => tr.querySelectorAll('td')[1]?.innerText.trim() ?? ''),
  )
const summary = (page: import('@playwright/test').Page) =>
  page.getByText(/Total \d+ data/).first()

test.describe('BB-11 koreksi, retur, refund dan pembatalan', () => {
  test('BB-11-001 51 data limit 20 tetap memakai tiga halaman', async ({ page }) => {
    await login(page, 'owner')
    await page.goto('/owner/corrections')
    await expect(summary(page)).toContainText('Total 51 data')
    await expect(page.getByText('Riwayat (Segera)')).toHaveCount(0)
    await expect(rows(page)).toHaveCount(20)
    expect((await ids(page))[0]).toBe('51')
    await evidence(page, 'BB-11-001', ['BEFORE'])

    await page.getByRole('button', { name: 'Berikutnya' }).click()
    await expect(summary(page)).toContainText('Halaman 2 dari 3')
    await expect(rows(page)).toHaveCount(20)
    expect((await ids(page))[0]).toBe('31')
    await shot(page, 'BB-11-001', 'PROCESS')

    await page.getByRole('button', { name: 'Berikutnya' }).click()
    await expect(summary(page)).toContainText('Halaman 3 dari 3')
    await expect(rows(page)).toHaveCount(11)
    expect((await ids(page))[0]).toBe('11')
    await evidence(page, 'BB-11-001', ['AFTER'])
  })

  test('BB-11-002 pagination mengubah isi tabel tanpa duplikat', async ({ page }) => {
    await login(page, 'owner')
    await page.goto('/owner/corrections')
    await expect(summary(page)).toContainText('Total 51 data')

    const page1 = await ids(page)
    await page.getByRole('button', { name: 'Berikutnya' }).click()
    await expect(summary(page)).toContainText('Halaman 2 dari 3')
    const page2 = await ids(page)
    await page.getByRole('button', { name: 'Berikutnya' }).click()
    await expect(summary(page)).toContainText('Halaman 3 dari 3')
    const page3 = await ids(page)

    expect(page1[0]).toBe('51')
    expect(page2[0]).toBe('31')
    expect(page3[0]).toBe('11')
    expect(page1).toHaveLength(20)
    expect(page2).toHaveLength(20)
    expect(page3).toHaveLength(11)
    expect(new Set([...page1, ...page2, ...page3]).size).toBe(51)
    await evidence(page, 'BB-11-002', ['BEFORE', 'AFTER'])
  })

  test('BB-11-003 filter Batal tidak menampilkan Retur', async ({ page }) => {
    await login(page, 'owner')
    await page.goto('/owner/corrections')
    await expect(summary(page)).toContainText('Total 51 data')
    await evidence(page, 'BB-11-003', ['BEFORE'])

    await page.getByRole('combobox', { name: 'Filter aksi koreksi' }).selectOption('batal')
    await expect(summary(page)).toContainText('Total 17 data')
    await expect(rows(page)).toHaveCount(17)
    expect(new Set(await actions(page))).toEqual(new Set(['Batal transaksi']))
    await shot(page, 'BB-11-003', 'PROCESS')
    await evidence(page, 'BB-11-003', ['AFTER'])
  })

  test('BB-11-004 filter Retur tidak menampilkan Batal', async ({ page }) => {
    await login(page, 'owner')
    await page.goto('/owner/corrections')
    await expect(summary(page)).toContainText('Total 51 data')
    await evidence(page, 'BB-11-004', ['BEFORE'])

    await page.getByRole('combobox', { name: 'Filter aksi koreksi' }).selectOption('retur')
    await expect(summary(page)).toContainText('Total 34 data')
    await expect(rows(page)).toHaveCount(20)
    expect(new Set(await actions(page))).toEqual(new Set(['Retur parsial']))

    await page.getByRole('button', { name: 'Berikutnya' }).click()
    await expect(summary(page)).toContainText('Halaman 2 dari 2')
    await expect(rows(page)).toHaveCount(14)
    expect(new Set(await actions(page))).toEqual(new Set(['Retur parsial']))
    await evidence(page, 'BB-11-004', ['AFTER'])
  })

  test('BB-11-005 fungsi pencarian koreksi', async ({ page }) => {
    await login(page, 'owner')
    await page.goto('/owner/corrections')
    await expect(summary(page)).toContainText('Total 51 data')
    await evidence(page, 'BB-11-005', ['BEFORE'])

    const search = page.getByRole('textbox', { name: 'Cari koreksi' })
    await search.fill('TEST-CORR-004')
    await expect(summary(page)).toContainText('Total 10 data')
    expect((await ids(page)).sort()).toEqual(['40', '41', '42', '43', '44', '45', '46', '47', '48', '49'])
    expect(new Set(await actions(page))).toEqual(new Set(['Batal transaksi', 'Retur parsial']))
    await shot(page, 'BB-11-005', 'PROCESS')

    await search.fill('TEST-CORR-0048')
    await expect(summary(page)).toContainText('Total 1 data')
    expect((await ids(page))[0]).toBe('48')
    expect((await actions(page))[0]).toBe('Retur parsial')
    await evidence(page, 'BB-11-005', ['AFTER'])

    await search.fill('ZZZ-NO-TERDAPAT')
    await expect(summary(page)).toContainText('Total 0 data')
    const resultsTable = page.getByTestId('corrections-table')
    await expect(resultsTable).toHaveCount(0)
    await expect(page.getByText('Belum ada koreksi')).toBeVisible()
  })

  test('BB-11-006 detail menampilkan nama produk, nomor operasi/mutasi, dan pemisahan refund/penyesuaian', async ({ page }) => {
    await login(page, 'owner')
    await page.goto('/owner/corrections')
    await expect(summary(page)).toContainText('Total 51 data')

    const search = page.getByRole('textbox', { name: 'Cari koreksi' })
    await search.fill('TEST-CORR-0048')
    await expect(summary(page)).toContainText('Total 1 data')
    await expect(rows(page)).toHaveCount(1)
    await page.getByRole('button', { name: 'Detail' }).first().click()

    const dialog = page.getByTestId('correction-detail-modal')
    await expect(dialog).toBeVisible()
    await expect(dialog.getByText('Nomor operasi')).toBeVisible()
    await expect(dialog.getByText('TEST-CORR-0048')).toBeVisible()
    await expect(dialog.getByRole('columnheader', { name: 'Nomor mutasi' })).toBeVisible()

    const refundTable = dialog.getByTestId('correction-detail-refund')
    await expect(refundTable).toBeVisible()
    const productCell = refundTable.locator('tbody tr').first().locator('td').nth(0)
    const productName = (await productCell.innerText()).trim()
    expect(productName).not.toBe('')
    expect(productName).not.toContain('Produk #')
    await expect(refundTable.getByText(productName).first()).toBeVisible()

    await expect(dialog.getByText(/Tidak ada penyesuaian stok/)).toBeVisible()
    await shot(page, 'BB-11-006', 'PROCESS')

    await dialog.getByRole('button', { name: 'Tutup modal' }).click()
    await expect(page.getByTestId('correction-detail-modal')).toHaveCount(0)
  })

  test('BB-11-007 tabel dan modal responsif di 390 dan 320 px', async ({ page }) => {
    await login(page, 'owner')

    for (const width of [390, 320]) {
      await page.setViewportSize({ width, height: 844 })
      await page.goto('/owner/corrections')
      await expect(summary(page)).toContainText('Total 51 data')

      const scroll = page.getByTestId('corrections-table-scroll')
      await expect(scroll).toBeVisible()
      const tableOverflow = await scroll.evaluate((element) => element.scrollWidth - element.clientWidth)
      expect(tableOverflow).toBeGreaterThan(0)
      const pageOverflow = await page.evaluate(
        () => document.documentElement.scrollWidth - window.innerWidth,
      )
      expect(pageOverflow).toBeLessThanOrEqual(1)

      await page.getByRole('button', { name: 'Detail' }).first().click()
      const dialog = page.getByTestId('correction-detail-modal')
      await expect(dialog).toBeVisible()
      const modalOverflow = await dialog.evaluate((element) => element.scrollWidth - element.clientWidth)
      expect(modalOverflow).toBeLessThanOrEqual(1)
      await shot(page, width === 390 ? 'BB-11-007-390' : 'BB-11-007-320', 'PROCESS')
      await dialog.getByRole('button', { name: 'Tutup modal' }).click()
      await expect(page.getByTestId('correction-detail-modal')).toHaveCount(0)
    }
  })
})