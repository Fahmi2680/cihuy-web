import { expect, test } from '@playwright/test'
import { evidence, login } from './bb-helpers'

test.describe('BB-09 rekonsiliasi QRIS', () => {
  test('BB-09-001 bandingkan POS, merchant dan audit trail', async ({ page }) => {
    await login(page, 'owner')
    await page.goto('/owner/qris-reconciliation')
    await expect(page.getByRole('heading', { name: 'Rekonsiliasi QRIS' })).toBeVisible()
    const table = page.locator('table').filter({ has: page.locator('th', { hasText: 'Periode' }) })
    await expect(table.locator('tbody tr').first()).toBeVisible()
    const first = (await table.locator('tbody tr').first().innerText()).trim()
    expect(first).toContain('2026-12')
    expect(first).toContain('Perlu peninjauan')
    await evidence(page, 'BB-09-001', ['BEFORE'])

    await expect(page.getByText(/Audit trail/)).toBeVisible()
    await expect(page.getByText(/Update — owner/).first()).toBeVisible()
    await evidence(page, 'BB-09-001', ['AFTER'])
    console.log(`BB-09 first=${first.slice(0, 250)}`)
  })
})