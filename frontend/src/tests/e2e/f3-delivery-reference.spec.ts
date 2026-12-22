// F3-ENH-01: nomor kiriman otomatis dari server (backend-owned test server).
import { mkdir } from 'node:fs/promises'
import path from 'node:path'
import { expect, frontend, login, test } from './support'

const KRM = /^KRM-\d{8}-\d{2,}$/

/** Bukti ENH-01 masuk direktori khusus baru; tidak pernah menimpa bukti historis. */
async function captureEnh01(page: import('@playwright/test').Page, name: string) {
  const target = path.join(frontend, '../.local/playwright/screenshots/f3-enh01', `${name}.png`)
  await mkdir(path.dirname(target), { recursive: true })
  await page.evaluate(() => document.fonts.ready.then(() => true))
  await page.screenshot({ path: target, animations: 'disabled' })
}

test.describe('F3-ENH-01 automatic delivery reference', () => {
  test.use({ shift: 'kasir' })

  test('reference is server-generated, read-only, and next delivery gets the next sequence', async ({ page }) => {
    await login(page, 'kasir')
    await page.goto('/inventory/delivery')
    const refInput = page.getByTestId('delivery-ref')
    await expect(refInput).toHaveValue(KRM)
    await expect(page.getByText('Nomor kiriman dibuat otomatis oleh sistem.')).toBeVisible()
    expect(await refInput.evaluate((el) => (el as HTMLInputElement).readOnly)).toBe(true)
    await captureEnh01(page, '01-delivery-reference-readonly')
    const firstRef = await refInput.inputValue()
    const firstSeq = Number(firstRef.slice(firstRef.lastIndexOf('-') + 1))

    await page.getByTestId('delivery-catalog-0').selectOption('5'); await page.getByTestId('delivery-qty-0').fill('10')
    await page.getByRole('button', { name: 'Terima Kiriman', exact: true }).click()
    await expect(page.getByText(/Kiriman diterima/)).toBeVisible()

    await expect(refInput).toHaveValue(KRM)
    const secondRef = await refInput.inputValue()
    expect(secondRef).not.toBe(firstRef)
    const secondSeq = Number(secondRef.slice(secondRef.lastIndexOf('-') + 1))
    expect(secondSeq).toBe(firstSeq + 1)
    expect(secondRef.slice(0, secondRef.lastIndexOf('-'))).toBe(firstRef.slice(0, firstRef.lastIndexOf('-')))
  })

  test('allocation failure blocks delivery submission', async ({ page }) => {
    await login(page, 'kasir')
    await page.route('**/api/delivery-reference', async (route) => { await route.abort('failed') })
    await page.goto('/inventory/delivery')
    await expect(page.getByText(/Nomor kiriman gagal dibuat|Nomor kiriman belum tersedia/)).toBeVisible()
    await expect(page.getByRole('button', { name: 'Terima Kiriman', exact: true })).toBeDisabled()
    await captureEnh01(page, '02-delivery-allocation-blocked')
  })
})
