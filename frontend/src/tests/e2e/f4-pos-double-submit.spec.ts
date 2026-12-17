// F4 FIX-01 regression: the synchronous useRef guard must stop double-submits
// before the first request, and retry must reuse the original key/payload.
// Each test also checks the disposable fixture database, not only the UI.
import { expect, login, test, type Page } from './support'

test.use({ shift: 'kasir' })

async function addCashSale(page: Page) {
  await page.getByRole('button', { name: /Dimsum Mentai Keju/ }).click()
  await page.getByLabel('Uang diterima').fill('100000')
  await expect(page.getByText(/Rp25\.000 × 1/)).toBeVisible()
  await expect(page.getByLabel('Uang diterima')).toHaveValue('100.000')
}

async function countsFor(control: (op: string, arg?: unknown) => Promise<unknown>, key: string) {
  const rows = (await control('db-query', {
    sql: 'select (select count(*) from sale where id=?), (select count(*) from sale_item where sale_id=?), (select count(*) from stock_movement where reference_id=?)',
    args: [key, key, key],
  })) as unknown as number[][]
  return rows[0]
}

test('double-click Bayar creates exactly one sale, receipt and stock movement', async ({ page, control }) => {
  await login(page, 'kasir')
  await page.goto('/pos')
  await expect(page.getByText('POS • Shift Pagi')).toBeVisible()

  const requests: Array<{ key: string; action?: string }> = []
  await page.route('**/api/sale', async (route) => {
    const body = route.request().postDataJSON() as { key: string; action?: string }
    if (body.action !== 'status') {
      requests.push(body)
      await new Promise((resolve) => setTimeout(resolve, 800))
    }
    await route.continue()
  })

  await addCashSale(page)
  await page.getByRole('button', { name: /Bayar & simpan/ }).dblclick()

  await expect(page.getByRole('heading', { name: 'Struk Digital' })).toBeVisible()
  await expect.poll(() => requests.length).toBe(1)
  await expect(page.getByRole('heading', { name: 'Struk Digital' })).toHaveCount(1)

  const key = requests[0].key
  expect(await countsFor(control, key)).toEqual([1, 1, 1])
})

test('rapid repeated clicks still submit once', async ({ page, control }) => {
  await login(page, 'kasir')
  await page.goto('/pos')
  await expect(page.getByText('POS • Shift Pagi')).toBeVisible()

  const requests: Array<{ key: string; action?: string }> = []
  await page.route('**/api/sale', async (route) => {
    const body = route.request().postDataJSON() as { key: string; action?: string }
    if (body.action !== 'status') {
      requests.push(body)
      await new Promise((resolve) => setTimeout(resolve, 1200))
    }
    await route.continue()
  })

  await addCashSale(page)
  // Five clicks in one task: the first sets the synchronous ref guard, the
  // rest are rejected before any request is created.
  await page.evaluate(() => {
    const button = Array.from(document.querySelectorAll('button')).find((candidate) =>
      candidate.textContent?.includes('Bayar & simpan'),
    ) as HTMLButtonElement | undefined
    if (!button) throw new Error('Tombol Bayar tidak ditemukan')
    for (let index = 0; index < 5; index += 1) button.click()
  })

  await expect(page.getByRole('heading', { name: 'Struk Digital' })).toBeVisible()
  await expect.poll(() => requests.length).toBe(1)
  expect(await countsFor(control, requests[0].key)).toEqual([1, 1, 1])
})

test('double-click retry reuses the original key and creates one sale', async ({ page, control }) => {
  await login(page, 'kasir')
  await page.goto('/pos')
  await expect(page.getByText('POS • Shift Pagi')).toBeVisible()

  const requests: Array<{ key: string; action?: string }> = []
  let attempt = 0
  await page.route('**/api/sale', async (route) => {
    const body = route.request().postDataJSON() as { key: string; action?: string }
    if (body.action === 'status') return route.continue()
    attempt += 1
    requests.push(body)
    if (attempt === 1) {
      // Ambiguous pre-commit failure: the journal is saved, but the server never
      // sees this request, so status is not_recorded and retry must reuse the key.
      await route.fulfill({
        status: 503,
        contentType: 'application/json',
        body: JSON.stringify({
          ok: false,
          error: 'Database sementara tidak tersedia. Coba kembali.',
          code: 'DB_UNAVAILABLE',
          retryable: true,
        }),
      })
      return
    }
    await route.continue()
  })

  await addCashSale(page)
  await page.getByRole('button', { name: /Bayar & simpan/ }).click()
  await expect(page.getByRole('heading', { name: 'Transaksi belum pasti' })).toBeVisible()

  await page.getByRole('button', { name: /Periksa status/ }).click()
  const retry = page.getByRole('button', { name: /Kirim ulang/ })
  await expect(retry).toBeEnabled({ timeout: 10_000 })
  await retry.dblclick()

  await expect(page.getByRole('heading', { name: 'Struk Digital' })).toBeVisible()
  await expect.poll(() => requests.length).toBe(2)
  expect(requests[1].key).toBe(requests[0].key)
  expect(await countsFor(control, requests[0].key)).toEqual([1, 1, 1])
})

test('slow request survives a double-click with one sale', async ({ page, control }) => {
  await login(page, 'kasir')
  await page.goto('/pos')
  await expect(page.getByText('POS • Shift Pagi')).toBeVisible()

  const requests: Array<{ key: string; action?: string }> = []
  await page.route('**/api/sale', async (route) => {
    const body = route.request().postDataJSON() as { key: string; action?: string }
    if (body.action !== 'status') {
      requests.push(body)
      await new Promise((resolve) => setTimeout(resolve, 2500))
    }
    await route.continue()
  })

  await addCashSale(page)
  await page.getByRole('button', { name: /Bayar & simpan/ }).dblclick()

  await expect(page.getByRole('heading', { name: 'Struk Digital' })).toBeVisible()
  await expect.poll(() => requests.length).toBe(1)
  expect(await countsFor(control, requests[0].key)).toEqual([1, 1, 1])
})

test('timeout after commit keeps the pending and does not retry', async ({ page, control }) => {
  test.setTimeout(90_000)
  await login(page, 'kasir')
  await page.goto('/pos')
  await expect(page.getByText('POS • Shift Pagi')).toBeVisible()

  const requests: Array<{ key: string; action?: string }> = []
  await page.route('**/api/sale', async (route) => {
    const body = route.request().postDataJSON() as { key: string; action?: string }
    if (body.action === 'status') return route.continue()
    requests.push(body)
    // Let the server commit, then hold the response past the client's 10s timeout.
    const response = await route.fetch()
    await new Promise((resolve) => setTimeout(resolve, 11000))
    await route.fulfill({ response }).catch(() => {})
  })

  await addCashSale(page)
  await page.getByRole('button', { name: /Bayar & simpan/ }).click()
  await expect(page.getByRole('heading', { name: 'Transaksi belum pasti' })).toBeVisible({ timeout: 30_000 })

  const key = requests[0].key
  await expect.poll(async () => {
    const rows = (await control('db-query', {
      sql: 'select count(*) from sale where id=?',
      args: [key],
    })) as unknown as number[][]
    return rows[0][0]
  }).toBe(1)

  await page.getByRole('button', { name: /Periksa status/ }).click()
  await expect(page.getByRole('heading', { name: 'Struk Digital' })).toBeVisible()
  await expect.poll(() => requests.length).toBe(1)
  expect(await countsFor(control, key)).toEqual([1, 1, 1])
})