// FIX-01/FIX-02: recovery delivery HTTP 409 — pending tetap, status asli
// diperiksa, recorded cocok selesai, not_recorded mengulang payload asli,
// mismatch/unverifiable tidak membuka kunci dan menampilkan eskalasi.
import type { Page, Route } from '@playwright/test'
import { expect, login, test } from './support'

function bodyOf(route: Route): Record<string, unknown> {
  const raw = route.request().postData()
  if (!raw) return {}
  try {
    const parsed = JSON.parse(raw) as unknown
    return parsed && typeof parsed === 'object' && !Array.isArray(parsed) ? parsed as Record<string, unknown> : {}
  } catch {
    return {}
  }
}

async function fillDelivery(page: Page) {
  await page.getByTestId('delivery-catalog-0').selectOption('5')
  await page.getByTestId('delivery-qty-0').fill('40')
  await page.getByTestId('delivery-source').fill('E2E 409')
  await page.getByTestId('delivery-note').fill('uji recovery 409')
}

async function checkRecordedAndComplete(page: Page, receiveBodies: Record<string, unknown>[]) {
  await expect(page.getByText('Hasil kiriman belum pasti')).toBeVisible()
  await expect(page.getByTestId('delivery-ref')).toBeDisabled()
  await expect(page.getByTestId('delivery-qty-0')).toHaveValue('40')
  await expect(page.getByTestId('delivery-source')).toHaveValue('E2E 409')
  await expect(page.getByTestId('delivery-note')).toHaveValue('uji recovery 409')

  await page.getByRole('button', { name: 'Periksa status kiriman asli' }).click()
  await expect(page.getByText(/cocok persis dengan payload yang dikunci/)).toBeVisible()
  await expect(page.getByRole('button', { name: 'Selesai — kiriman asli tercatat' })).toBeDisabled()

  await page.getByLabel('Sudah tercatat di server').check()
  await page.getByLabel(/Saya sudah memeriksa bukti/).check()
  await expect(page.getByRole('button', { name: 'Selesai — kiriman asli tercatat' })).toBeEnabled()
  await page.getByRole('button', { name: 'Selesai — kiriman asli tercatat' }).click()

  await expect(page.getByText(/Kiriman asli terkonfirmasi tercatat/)).toBeVisible()
  await expect(page.getByTestId('delivery-ref')).not.toHaveValue(receiveBodies[0].ref as string)
  await expect(page.getByTestId('delivery-qty-0')).toHaveValue('')
  await expect(page.getByRole('button', { name: 'Terima Kiriman', exact: true })).toBeEnabled()
}

test.describe('FIX-01 delivery HTTP 409', () => {
  test.use({ shift: 'kasir' })

  test('409 setelah commit: pending tetap, recorded cocok selesai, tanpa duplikat', async ({ page }) => {
    await login(page, 'kasir')
    await page.goto('/inventory/delivery')
    const receiveBodies: Record<string, unknown>[] = []
    const statusBodies: Record<string, unknown>[] = []
    let firstReceive = true
    await page.route('**/api/delivery', async (route) => {
      const body = bodyOf(route)
      if (body.action === 'status') {
        statusBodies.push(body)
        await route.continue()
        return
      }
      receiveBodies.push(body)
      if (firstReceive) {
        firstReceive = false
        await route.fetch()
        await route.fulfill({
          status: 409,
          contentType: 'application/json',
          body: JSON.stringify({ ok: false, error: 'Konflik simulasi setelah commit' }),
        })
        return
      }
      await route.continue()
    })

    await expect(page.getByTestId('delivery-ref')).toHaveValue(/^KRM-\d{8}-\d{2,}$/)
    await fillDelivery(page)
    await page.getByRole('button', { name: 'Terima Kiriman', exact: true }).click()

    await expect(page.getByText('Hasil kiriman belum pasti')).toBeVisible()
    await expect(page.getByText(new RegExp(`#5×40`))).toBeVisible()
    await expect(page.getByRole('button', { name: 'Terima Kiriman', exact: true })).toBeDisabled()
    expect(receiveBodies).toHaveLength(1)
    expect(statusBodies).toHaveLength(0)

    await checkRecordedAndComplete(page, receiveBodies)

    expect(receiveBodies).toHaveLength(1)
    expect(statusBodies).toHaveLength(1)
    expect(statusBodies[0]).toEqual({
      action: 'status',
      shift: receiveBodies[0].shift,
      ref: receiveBodies[0].ref,
      operation_id: receiveBodies[0].operation_id,
    })
    await expect(page.getByText(new RegExp(`40 pcs · e2e\\.kasir · ref ${receiveBodies[0].ref}`))).toHaveCount(1)
  })

  test('409 belum commit + not_recorded: kirim ulang tuple asli, tidak ada duplikat', async ({ page }) => {
    await login(page, 'kasir')
    await page.goto('/inventory/delivery')
    const receiveBodies: Record<string, unknown>[] = []
    const statusBodies: Record<string, unknown>[] = []
    let firstReceive = true
    await page.route('**/api/delivery', async (route) => {
      const body = bodyOf(route)
      if (body.action === 'status') {
        statusBodies.push(body)
        await route.continue()
        return
      }
      receiveBodies.push(body)
      if (firstReceive) {
        firstReceive = false
        await route.fulfill({
          status: 409,
          contentType: 'application/json',
          body: JSON.stringify({ ok: false, error: 'Konflik simulasi sebelum commit' }),
        })
        return
      }
      await route.continue()
    })

    await expect(page.getByTestId('delivery-ref')).toHaveValue(/^KRM-\d{8}-\d{2,}$/)
    await fillDelivery(page)
    await page.getByRole('button', { name: 'Terima Kiriman', exact: true }).click()
    await expect(page.getByText('Hasil kiriman belum pasti')).toBeVisible()

    await page.getByRole('button', { name: 'Periksa status kiriman asli' }).click()
    await expect(page.getByText(/Belum tercatat menurut status server/)).toBeVisible()
    await expect(page.getByRole('button', { name: 'Selesai — kirim ulang tuple asli' })).toBeDisabled()

    await page.getByLabel('Belum tercatat di server').check()
    await page.getByLabel(/Saya sudah memeriksa bukti/).check()
    await expect(page.getByRole('button', { name: 'Selesai — kirim ulang tuple asli' })).toBeEnabled()
    await page.getByRole('button', { name: 'Selesai — kirim ulang tuple asli' }).click()

    await expect(page.getByText(/terkirim ulang tepat satu kali/)).toBeVisible()
    await expect(page.getByTestId('delivery-ref')).not.toHaveValue(receiveBodies[0].ref as string)
    expect(receiveBodies).toHaveLength(2)
    expect(receiveBodies[1]).toEqual(receiveBodies[0])
    expect(statusBodies[0]).toEqual({
      action: 'status',
      shift: receiveBodies[0].shift,
      ref: receiveBodies[0].ref,
      operation_id: receiveBodies[0].operation_id,
    })
    await expect(page.getByText(new RegExp(`40 pcs · e2e\\.kasir · ref ${receiveBodies[0].ref}`))).toHaveCount(1)
  })

  test('mismatch/unverifiable tidak dianggap sukses dan menampilkan eskalasi', async ({ page }) => {
    await login(page, 'kasir')
    await page.goto('/inventory/delivery')
    const receiveBodies: Record<string, unknown>[] = []
    let mode: 'mismatch' | 'unverifiable' = 'mismatch'
    await page.route('**/api/delivery', async (route) => {
      const body = bodyOf(route)
      if (body.action === 'status') {
        if (mode === 'mismatch') {
          await route.fulfill({
            status: 200,
            contentType: 'application/json',
            body: JSON.stringify({
              ok: true,
              action: 'status',
              state: 'recorded',
              ref: body.ref,
              fingerprint: 'fingerprint-salah',
              items: [{ catalog_id: 5, quantity: 40 }],
            }),
          })
        } else {
          await route.fulfill({
            status: 200,
            contentType: 'application/json',
            body: JSON.stringify({
              ok: true,
              action: 'status',
              state: 'unverifiable',
              ref: body.ref,
              fingerprint: null,
              items: [],
            }),
          })
        }
        return
      }
      receiveBodies.push(body)
      if (receiveBodies.length === 1) {
        await route.fulfill({
          status: 409,
          contentType: 'application/json',
          body: JSON.stringify({ ok: false, error: 'Konflik simulasi' }),
        })
        return
      }
      await route.continue()
    })

    await expect(page.getByTestId('delivery-ref')).toHaveValue(/^KRM-\d{8}-\d{2,}$/)
    await fillDelivery(page)
    await page.getByRole('button', { name: 'Terima Kiriman', exact: true }).click()
    await expect(page.getByText('Hasil kiriman belum pasti')).toBeVisible()

    await page.getByRole('button', { name: 'Periksa status kiriman asli' }).click()
    await expect(page.getByText(/tidak cocok dengan payload asli/)).toBeVisible()
    await expect(page.getByRole('button', { name: /Selesai/ })).toBeDisabled()
    await expect(page.getByText(/Eskalasi ke Owner/)).toBeVisible()
    await expect(page.getByText(/Operation ID:/)).toBeVisible()
    expect(receiveBodies).toHaveLength(1)

    mode = 'unverifiable'
    await page.getByRole('button', { name: 'Periksa status kiriman asli' }).click()
    await expect(page.getByText(/tidak dapat dibuktikan server/)).toBeVisible()
    await expect(page.getByRole('button', { name: /Selesai/ })).toBeDisabled()
    await expect(page.getByText(/Eskalasi ke Owner/)).toBeVisible()
    expect(receiveBodies).toHaveLength(1)
  })
})