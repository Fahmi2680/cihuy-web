import { expect, fixturePassword, login, test } from './support'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { seedInventoryFixture } from './p2-inventory-fixtures'

// Fase default adalah "after" untuk regresi. "before" hanya untuk capture
// bukti baseline lama dan secara sadar me-skip test fitur baru.
const PHASE = process.env.P2_C_PHASE === 'before' ? 'before' : 'after'
const HERE = path.dirname(fileURLToPath(import.meta.url))
const OUT = path.resolve(HERE, '../../../../docs/evidence/UX_P2_C', PHASE)
fs.mkdirSync(OUT, { recursive: true })

const VIEWPORTS = [
  { width: 1920, height: 1080 },
  { width: 1440, height: 900 },
  { width: 1366, height: 768 },
  { width: 768, height: 1024 },
  { width: 390, height: 844 },
  { width: 320, height: 700 },
]

const discrepancyTable = (page: import('@playwright/test').Page) =>
  page
    .locator('table')
    .filter({ has: page.locator('th', { hasText: 'Pending delta' }) })
    .first()

const mutationTable = (page: import('@playwright/test').Page) =>
  page
    .locator('table')
    .filter({ has: page.locator('th', { hasText: 'Tipe' }) })
    .first()

test.describe(`P2-C inventory ${PHASE}`, () => {
  for (const viewport of VIEWPORTS) {
    test(`selisih 12 kolom ${viewport.width}x${viewport.height}`, async ({ page, control }) => {
      await seedInventoryFixture(control)
      await login(page, 'owner')
      await page.setViewportSize(viewport)
      await page.goto('/owner/inventory')
      await page.getByRole('tab', { name: /Selisih Stok/ }).click()
      const table = discrepancyTable(page)
      await expect(table).toBeVisible()
      await expect(table.getByRole('row')).toHaveCount(4)

      const data = await table.evaluate((el) => {
        const tableEl = el as HTMLTableElement
        const headers = Array.from(tableEl.querySelectorAll('thead th')).map((th) => {
          const r = th.getBoundingClientRect()
          return {
            text: (th.textContent ?? '').trim(),
            width: Math.round(r.width * 10) / 10,
            height: Math.round(r.height * 10) / 10,
          }
        })
        const rows = Array.from(tableEl.querySelectorAll('tbody tr')).map((tr) => {
          const r = tr.getBoundingClientRect()
          return {
            text: (tr.textContent ?? '').replace(/\s+/g, ' ').trim().slice(0, 240),
            width: Math.round(r.width * 10) / 10,
            height: Math.round(r.height * 10) / 10,
          }
        })
        const wrapper = tableEl.closest('.overflow-x-auto') as HTMLElement | null
        return {
          url: location.href,
          title: document.title,
          viewport: { width: window.innerWidth, height: window.innerHeight },
          document: {
            scrollWidth: document.documentElement.scrollWidth,
            clientWidth: document.documentElement.clientWidth,
            scrollHeight: document.documentElement.scrollHeight,
          },
          table: {
            width: Math.round(tableEl.getBoundingClientRect().width * 10) / 10,
            height: Math.round(tableEl.getBoundingClientRect().height * 10) / 10,
            scrollWidth: tableEl.scrollWidth,
            clientWidth: tableEl.clientWidth,
            minWidth: getComputedStyle(tableEl).minWidth,
            headers,
            rows,
            rowCount: rows.length,
          },
          wrapper: wrapper
            ? {
                width: Math.round(wrapper.getBoundingClientRect().width * 10) / 10,
                scrollWidth: wrapper.scrollWidth,
                clientWidth: wrapper.clientWidth,
              }
            : null,
        }
      })
      fs.writeFileSync(
        path.join(OUT, `selisih-${viewport.width}x${viewport.height}-dom.json`),
        `${JSON.stringify(data, null, 2)}\n`,
      )
      await page.screenshot({
        path: path.join(OUT, `selisih-${viewport.width}x${viewport.height}.png`),
        fullPage: true,
      })

      await expect(table.getByRole('columnheader')).toHaveCount(12)
      await expect(table.locator('tbody tr')).toHaveCount(3)
      if (PHASE === 'after') {
        expect(data.document.scrollWidth).toBeLessThanOrEqual(data.viewport.width)
        expect(data.table.scrollWidth).toBeGreaterThanOrEqual(data.table.clientWidth)
        expect(data.table.headers).toHaveLength(12)
      }
    })
  }

  test('mutasi 61: halaman pertama 50, muat lebih banyak 11, tanpa duplikat', async ({
    page,
    control,
  }) => {
    test.skip(PHASE === 'before', 'baseline belum punya tombol Muat Lebih Banyak')
    await seedInventoryFixture(control)
    await login(page, 'owner')
    await page.setViewportSize({ width: 1920, height: 1080 })
    await page.goto('/owner/inventory')
    await page.getByRole('tab', { name: /Riwayat Mutasi/ }).click()
    const table = mutationTable(page)
    await expect(table).toBeVisible()
    await expect(table.locator('tbody tr')).toHaveCount(50)
    await expect(page.getByRole('button', { name: /Muat Lebih Banyak/i })).toBeVisible()

    const before = await table.locator('tbody tr td:first-child').allTextContents()
    expect(before).toHaveLength(50)

    await page.getByRole('button', { name: /Muat Lebih Banyak/i }).click()
    await expect(table.locator('tbody tr')).toHaveCount(61)
    const ids = (await table.locator('tbody tr td:first-child').allTextContents()).map(Number)
    expect(new Set(ids).size).toBe(61)
    expect(ids).toContain(51)
    expect(ids).toContain(61)
    expect(ids).toEqual(Array.from({ length: 61 }, (_, index) => 61 - index))
    fs.writeFileSync(
      path.join(OUT, 'mutasi-61-ids.json'),
      `${JSON.stringify(
        {
          firstPageIds: before.map(Number),
          allIds: ids,
          uniqueIds: new Set(ids).size,
          contains51: ids.includes(51),
          contains61: ids.includes(61),
        },
        null,
        2,
      )}\n`,
    )
    await expect(page.getByText(/Tidak ada mutasi tambahan/i)).toBeVisible()
    await page.screenshot({
      path: path.join(OUT, 'mutasi-61-1920.png'),
      fullPage: true,
    })
  })

  test('mutasi: refresh dan ganti tab tidak membuat duplikat', async ({ page, control }) => {
    test.skip(PHASE === 'before', 'baseline belum punya pagination')
    await seedInventoryFixture(control)
    await login(page, 'owner')
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto('/owner/inventory')
    await page.getByRole('tab', { name: /Riwayat Mutasi/ }).click()
    const table = mutationTable(page)
    await expect(table.locator('tbody tr')).toHaveCount(50)
    await page.getByRole('button', { name: /Muat Lebih Banyak/i }).click()
    await expect(table.locator('tbody tr')).toHaveCount(61)

    await page.reload()
    await page.getByRole('tab', { name: /Riwayat Mutasi/ }).click()
    await expect(table.locator('tbody tr')).toHaveCount(50)
    await page.getByRole('button', { name: /Muat Lebih Banyak/i }).click()
    await expect(table.locator('tbody tr')).toHaveCount(61)

    await page.getByRole('tab', { name: /Selisih Stok/ }).click()
    await page.getByRole('tab', { name: /Riwayat Mutasi/ }).click()
    await expect(table.locator('tbody tr')).toHaveCount(50)
    await page.getByRole('button', { name: /Muat Lebih Banyak/i }).click()
    await expect(table.locator('tbody tr')).toHaveCount(61)
    const ids = (await table.locator('tbody tr td:first-child').allTextContents()).map(Number)
    expect(new Set(ids).size).toBe(61)
  })

  test('mutasi: perubahan filter dan ganti tab reset pagination', async ({ page, control }) => {
    test.skip(PHASE === 'before', 'baseline belum punya pagination')
    await seedInventoryFixture(control)
    await login(page, 'owner')
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto('/owner/inventory')
    await page.getByRole('tab', { name: /Riwayat Mutasi/ }).click()
    const table = mutationTable(page)
    await expect(table.locator('tbody tr')).toHaveCount(50)
    await page.getByRole('button', { name: /Muat Lebih Banyak/i }).click()
    await expect(table.locator('tbody tr')).toHaveCount(61)

    await page.getByRole('tab', { name: /Selisih Stok/ }).click()
    await page.getByLabel(/Filter status selisih/).selectOption('pending')
    await page.getByRole('button', { name: /Terapkan filter/ }).click()
    await page.getByRole('tab', { name: /Riwayat Mutasi/ }).click()
    await expect(table.locator('tbody tr')).toHaveCount(50)
    await page.getByRole('button', { name: /Muat Lebih Banyak/i }).click()
    await expect(table.locator('tbody tr')).toHaveCount(61)
    const ids = (await table.locator('tbody tr td:first-child').allTextContents()).map(Number)
    expect(new Set(ids).size).toBe(61)
  })

  test('mutasi: error halaman berikutnya dan retry', async ({ page, control }) => {
    test.skip(PHASE === 'before', 'baseline belum punya pagination')
    await seedInventoryFixture(control)
    await login(page, 'owner')
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto('/owner/inventory')
    await page.getByRole('tab', { name: /Riwayat Mutasi/ }).click()
    const table = mutationTable(page)
    await expect(table.locator('tbody tr')).toHaveCount(50)

    await page.route('**/api/stock-movement', async (route) => {
      let body: { offset?: number } = {}
      try {
        body = JSON.parse(route.request().postData() ?? '{}') as { offset?: number }
      } catch {
        body = {}
      }
      if (body.offset === 50) {
        await route.fulfill({
          status: 500,
          contentType: 'application/json',
          body: JSON.stringify({ ok: false, error: 'Gagal memuat mutasi' }),
        })
        return
      }
      await route.continue()
    })

    await page.getByRole('button', { name: /Muat Lebih Banyak/i }).click()
    await expect(page.getByText(/Gagal memuat mutasi/i)).toBeVisible()
    await expect(table.locator('tbody tr')).toHaveCount(50)

    await page.unroute('**/api/stock-movement')
    await page.getByRole('button', { name: /Coba lagi/i }).click()
    await expect(table.locator('tbody tr')).toHaveCount(61)
    const ids = (await table.locator('tbody tr td:first-child').allTextContents()).map(Number)
    expect(new Set(ids).size).toBe(61)
  })

  test('mutasi: loading lebih banyak dan kondisi akhir', async ({ page, control }) => {
    test.skip(PHASE === 'before', 'baseline belum punya pagination')
    await seedInventoryFixture(control)
    await login(page, 'owner')
    await page.setViewportSize({ width: 390, height: 844 })
    await page.goto('/owner/inventory')
    await page.getByRole('tab', { name: /Riwayat Mutasi/ }).click()
    const table = mutationTable(page)
    await expect(table.locator('tbody tr')).toHaveCount(50)

    await page.route('**/api/stock-movement', async (route) => {
      let body: { offset?: number } = {}
      try {
        body = JSON.parse(route.request().postData() ?? '{}') as { offset?: number }
      } catch {
        body = {}
      }
      if (body.offset === 50) {
        await new Promise((resolve) => setTimeout(resolve, 900))
        await route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify({ ok: true, stock_movement: [] }),
        })
        return
      }
      await route.continue()
    })

    await page.getByRole('button', { name: /Muat Lebih Banyak/i }).click()
    await expect(page.getByText(/Memuat mutasi tambahan/i)).toBeVisible()
    await expect(table.locator('tbody tr')).toHaveCount(50)
  })

  test('mutasi: kondisi kosong', async ({ page, control }) => {
    test.skip(PHASE === 'before', 'baseline tidak menguji state kosong pagination')
    await control('initial-fixture')
    await control('db-query', { sql: 'delete from stock_movement' })
    await login(page, 'owner')
    await page.setViewportSize({ width: 320, height: 700 })
    await page.goto('/owner/inventory')
    await page.getByRole('tab', { name: /Riwayat Mutasi/ }).click()
    await expect(page.getByRole('heading', { name: 'Belum ada mutasi' })).toBeVisible()
    await expect(page.getByRole('button', { name: /Muat Lebih Banyak/i })).toHaveCount(0)
  })

  test('kasir tidak mendapatkan akses halaman owner inventory', async ({ page }) => {
    test.skip(PHASE === 'before', 'audit peran diuji pada fase after')
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto('/login')
    await page.getByLabel(/username/i).fill('e2e.kasir')
    await page.getByLabel(/^kata sandi/i).fill(fixturePassword('kasir'))
    await page.getByRole('button', { name: /^masuk$/i }).click()
    await page.waitForURL((url) => url.pathname === '/dashboard')
    await page.goto('/owner/inventory')
    await expect(page).toHaveURL((url) => url.pathname === '/dashboard')
    await expect(page.getByRole('heading', { name: 'Inventori & Mutasi Stok' })).toHaveCount(0)
  })

  test('mutasi: error halaman lama tidak muncul di sesi baru', async ({ page, control }) => {
    test.skip(PHASE === 'before', 'baseline belum punya guard request')
    await seedInventoryFixture(control)
    await login(page, 'owner')
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto('/owner/inventory')
    await page.getByRole('tab', { name: /Riwayat Mutasi/ }).click()
    const table = mutationTable(page)
    await expect(table.locator('tbody tr')).toHaveCount(50)

    let releaseOldPage = () => {}
    const oldGate = new Promise<void>((resolve) => {
      releaseOldPage = resolve
    })
    let resolveOldRequestStarted = () => {}
    const oldRequestStarted = new Promise<void>((resolve) => {
      resolveOldRequestStarted = resolve
    })
    let gated = false
    await page.route('**/api/stock-movement', async (route) => {
      let body: { offset?: number } = {}
      try {
        body = JSON.parse(route.request().postData() ?? '{}') as { offset?: number }
      } catch {
        body = {}
      }
      if (body.offset === 50 && !gated) {
        gated = true
        resolveOldRequestStarted()
        await oldGate
        await route.fulfill({
          status: 500,
          contentType: 'application/json',
          body: JSON.stringify({ ok: false, error: 'Gagal memuat mutasi lama' }),
        })
        return
      }
      await route.continue()
    })

    await page.getByRole('button', { name: /Muat Lebih Banyak/i }).click()
    await oldRequestStarted
    await expect(page.getByText(/Memuat mutasi tambahan/i)).toBeVisible()

    const newFirstPage = page.waitForResponse((res) =>
      res.request().method() === 'POST' &&
      new URL(res.url()).pathname === '/api/stock-movement' &&
      JSON.parse(res.request().postData() ?? '{}').offset === 0 &&
      res.ok(),
    )

    await page.getByRole('tab', { name: /Selisih Stok/ }).click()
    await page.getByRole('tab', { name: /Riwayat Mutasi/ }).click()
    await newFirstPage
    await expect(table.locator('tbody tr')).toHaveCount(50)
    await expect(table.locator('tbody tr td:first-child').first()).toHaveText('61')

    releaseOldPage()
    const oldError = page.waitForResponse((res) =>
      res.request().method() === 'POST' &&
      new URL(res.url()).pathname === '/api/stock-movement' &&
      JSON.parse(res.request().postData() ?? '{}').offset === 50 &&
      res.status() === 500,
    )
    await oldError
    await expect(table.locator('tbody tr')).toHaveCount(50)
    await expect(page.getByText(/Gagal memuat mutasi tambahan/i)).toHaveCount(0)
    await expect(page.getByText(/Gagal memuat mutasi lama/i)).toHaveCount(0)
    await expect(page.getByRole('button', { name: /Muat Lebih Banyak/i })).toBeEnabled()
  })

  test('mutasi: mutasi baru selama request lama tidak membuat duplikat', async ({
    page,
    control,
  }) => {
    test.skip(PHASE === 'before', 'baseline belum punya guard request')
    await seedInventoryFixture(control)
    await login(page, 'owner')
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto('/owner/inventory')
    await page.getByRole('tab', { name: /Riwayat Mutasi/ }).click()
    const table = mutationTable(page)
    await expect(table.locator('tbody tr')).toHaveCount(50)

    let releaseOldPage = () => {}
    const oldGate = new Promise<void>((resolve) => {
      releaseOldPage = resolve
    })
    let resolveOldRequestStarted = () => {}
    const oldRequestStarted = new Promise<void>((resolve) => {
      resolveOldRequestStarted = resolve
    })
    let gated = false
    await page.route('**/api/stock-movement', async (route) => {
      let body: { offset?: number } = {}
      try {
        body = JSON.parse(route.request().postData() ?? '{}') as { offset?: number }
      } catch {
        body = {}
      }
      if (body.offset === 50 && !gated) {
        gated = true
        resolveOldRequestStarted()
        await oldGate
        await route.continue()
        return
      }
      await route.continue()
    })

    await page.getByRole('button', { name: /Muat Lebih Banyak/i }).click()
    await oldRequestStarted
    await expect(page.getByText(/Memuat mutasi tambahan/i)).toBeVisible()

    await control('db-query', {
      sql: `
        INSERT INTO stock_movement(
          id, branch_id, catalog_id, type, quantity, time, actor, reference_id, reason
        )
        VALUES (
          62, 'PLAJU', 5, 'masuk', 3,
          strftime('%Y-%m-%d %H:%M:%S', '2026-12-20 00:00:00', '+61 hours'),
          'fixture', 'P2C-062', 'Uji pagination mutasi 62'
        )
      `,
    })

    const newFirstPage = page.waitForResponse((res) =>
      res.request().method() === 'POST' &&
      new URL(res.url()).pathname === '/api/stock-movement' &&
      JSON.parse(res.request().postData() ?? '{}').offset === 0 &&
      res.ok(),
    )

    await page.getByRole('tab', { name: /Selisih Stok/ }).click()
    await page.getByRole('tab', { name: /Riwayat Mutasi/ }).click()
    await newFirstPage
    await expect(table.locator('tbody tr')).toHaveCount(50)
    await expect(table.locator('tbody tr td:first-child').first()).toHaveText('62')
    const firstIds = (await table.locator('tbody tr td:first-child').allTextContents()).map(Number)
    expect(firstIds).toEqual(Array.from({ length: 50 }, (_, index) => 62 - index))

    releaseOldPage()
    const oldResponse = page.waitForResponse((res) =>
      res.request().method() === 'POST' &&
      new URL(res.url()).pathname === '/api/stock-movement' &&
      JSON.parse(res.request().postData() ?? '{}').offset === 50 &&
      res.ok(),
    )
    await oldResponse
    await expect(table.locator('tbody tr')).toHaveCount(50)
    await expect(page.getByRole('button', { name: /Muat Lebih Banyak/i })).toBeEnabled()

    await page.getByRole('button', { name: /Muat Lebih Banyak/i }).click()
    await expect(table.locator('tbody tr')).toHaveCount(62)
    const ids = (await table.locator('tbody tr td:first-child').allTextContents()).map(Number)
    expect(new Set(ids).size).toBe(62)
    expect(ids).toEqual(Array.from({ length: 62 }, (_, index) => 62 - index))
    expect(ids).toContain(1)
    expect(ids).toContain(62)
    await expect(page.getByRole('button', { name: /Muat Lebih Banyak/i })).toHaveCount(0)
  })
})