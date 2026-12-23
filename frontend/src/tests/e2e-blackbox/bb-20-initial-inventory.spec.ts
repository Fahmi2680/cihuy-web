import { expect, test } from '@playwright/test'
import { evidence, login } from './bb-helpers'

test.describe('BB-20 saldo awal production', () => {
  test('BB-20-001 database legacy atau aktif tidak menampilkan atau menerima saldo awal', async ({ page }) => {
    await login(page, 'owner')
    await page.goto('/owner/inventory')
    await expect(page.getByRole('heading', { name: 'Inventori & Mutasi Stok' })).toBeVisible()
    await expect(page.getByRole('button', { name: 'Catat Saldo Awal' })).toHaveCount(0)
    await evidence(page, 'BB-20-001', ['BEFORE'])

    const result = await page.evaluate(async () => {
      const csrf = await (await fetch('/api/csrf-token', { credentials: 'include' })).json()
      const response = await fetch('/api/initial-inventory', {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf.csrf_token },
        body: JSON.stringify({
          action: 'record',
          operation_id: 'bb-20-legacy-reject',
          items: [{ catalog_id: 5, quantity: 100 }],
        }),
      })
      return { status: response.status, body: await response.json() }
    })
    expect(result.status).toBe(409)
    expect(result.body.code).toBe('NOT_PRODUCTION_ORIGIN')
    await page.reload()
    await expect(page.getByRole('button', { name: 'Catat Saldo Awal' })).toHaveCount(0)
    await evidence(page, 'BB-20-001', ['AFTER'])
  })
})
