import { expect, test } from '@playwright/test'
import { evidence, login } from './bb-helpers'

test.describe('BB-06 inventori dan tindakan selisih', () => {
  test('BB-06-001 hitung ulang, setujui dan tolak temuan selisih', async ({ page }) => {
    await login(page, 'owner')
    await page.goto('/owner/inventory')
    await expect(page.getByRole('heading', { name: 'Inventori & Mutasi Stok' })).toBeVisible()
    await page.getByRole('tab', { name: /Selisih Stok/ }).click()
    await page.getByRole('combobox', { name: 'Filter status selisih' }).selectOption('pending')
    await page.getByRole('button', { name: 'Terapkan filter' }).click()
    await evidence(page, 'BB-06-001', ['BEFORE'])

    const approveRow = page.locator('tr', { hasText: 'Es Teh Manis' }).filter({ hasText: 'Menunggu' })
    await expect(approveRow).toHaveCount(1)
    await approveRow.getByRole('button', { name: 'Approve' }).click()
    let dialog = page.getByRole('dialog', { name: 'Detail selisih stok' })
    await expect(dialog).toBeVisible()
    await dialog.locator('textarea').fill('Disetujui BB-06')
    await dialog.getByRole('button', { name: 'Setujui & sesuaikan stok' }).click()
    await expect(page.getByText(/Selisih disetujui/)).toBeVisible()

    const rejectRow = page.locator('tr', { hasText: 'Stok Gabungan Dimsum' }).filter({ hasText: 'Menunggu' })
    await expect(rejectRow).toHaveCount(1)
    await rejectRow.getByRole('button', { name: 'Reject' }).click()
    dialog = page.getByRole('dialog', { name: 'Detail selisih stok' })
    await expect(dialog).toBeVisible()
    await dialog.locator('textarea').fill('Rusak, perlu hitung ulang')
    await dialog.getByRole('button', { name: 'Tolak & minta recount' }).click()
    await expect(page.getByText(/ditolak; status berubah menjadi recount_required/)).toBeVisible()

    await page.getByRole('combobox', { name: 'Filter status selisih' }).selectOption('recount_required')
    await page.getByRole('button', { name: 'Terapkan filter' }).click()
    const recountRow = page.locator('tr', { hasText: 'Stok Gabungan Dimsum' }).filter({ hasText: 'Perlu hitung ulang' })
    await expect(recountRow).toHaveCount(1)
    await recountRow.getByRole('button', { name: 'Recount' }).click()
    dialog = page.getByRole('dialog', { name: 'Detail selisih stok' })
    await expect(dialog).toBeVisible()
    await dialog.locator('input[type=number]').fill('1235')
    await dialog.getByRole('button', { name: 'Simpan hitung ulang' }).click()
    await expect(page.getByText(/Recount disimpan/)).toBeVisible()

    await page.getByRole('combobox', { name: 'Filter status selisih' }).selectOption('')
    await page.getByRole('button', { name: 'Terapkan filter' }).click()
    const approvedRows = page.locator('tr', { hasText: 'Es Teh Manis' }).filter({ hasText: 'Disetujui' })
    const reconciledRows = page.locator('tr', { hasText: 'Stok Gabungan Dimsum' }).filter({ hasText: 'Reconciled tanpa penyesuaian' })
    await expect(approvedRows).not.toHaveCount(0)
    await expect(reconciledRows).not.toHaveCount(0)

    await evidence(page, 'BB-06-001', ['AFTER'])
  })
})