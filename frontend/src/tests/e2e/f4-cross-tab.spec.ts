// F4 cross-tab gate: two tabs with the same user/shift must not share a new
// checkout key, but a pending sale must be recoverable through the shared
// IndexedDB journal using the original key. Independent checkouts are separate
// customer intents; item/total deduplication is intentionally not implemented.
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

test('two independent tabs create two distinct sales (operational limit)', async ({ page, context, control }) => {
  await login(page, 'kasir')
  await page.goto('/pos')
  await expect(page.getByText('POS • Shift Pagi')).toBeVisible()

  const second = await context.newPage()
  await second.goto('/pos')
  await expect(second.getByText('POS • Shift Pagi')).toBeVisible()

  const requests: Array<{ key: string; action?: string }> = []
  const capture = (target: Page) =>
    target.route('**/api/sale', async (route) => {
      const body = route.request().postDataJSON() as { key: string; action?: string }
      if (body.action !== 'status') requests.push(body)
      await route.continue()
    })
  await capture(page)
  await capture(second)

  await addCashSale(page)
  await addCashSale(second)
  await Promise.all([
    page.getByRole('button', { name: /Bayar & simpan/ }).click(),
    second.getByRole('button', { name: /Bayar & simpan/ }).click(),
  ])

  await expect(page.getByRole('heading', { name: 'Struk Digital' })).toBeVisible()
  await expect(second.getByRole('heading', { name: 'Struk Digital' })).toBeVisible()
  await expect.poll(() => requests.length).toBe(2)

  const keys = requests.map((request) => request.key)
  expect(new Set(keys).size).toBe(2)
  for (const key of keys) expect(await countsFor(control, key)).toEqual([1, 1, 1])

  const rows = (await control('db-query', {
    sql: 'select count(*) from sale where id in (?,?)',
    args: keys,
  })) as unknown as number[][]
  expect(rows[0][0]).toBe(2)
})

test('cross-tab retry reuses the same pending key and creates one sale', async ({ page, context, control }) => {
  await login(page, 'kasir')
  await page.goto('/pos')
  await expect(page.getByText('POS • Shift Pagi')).toBeVisible()

  const second = await context.newPage()
  await second.goto('/pos')
  await expect(second.getByText('POS • Shift Pagi')).toBeVisible()

  let firstKey = ''
  await page.route('**/api/sale', async (route) => {
    const body = route.request().postDataJSON() as { key: string; action?: string }
    if (body.action === 'status') return route.continue()
    firstKey = body.key
    // Ambiguous pre-commit failure: the journal is saved, but the server never
    // sees this request. The other tab must retry with the same key.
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
  })

  await addCashSale(page)
  await page.getByRole('button', { name: /Bayar & simpan/ }).click()
  await expect(page.getByRole('heading', { name: 'Transaksi belum pasti' })).toBeVisible()
  expect(firstKey).toBeTruthy()

  // The second tab was already open before the pending journal existed; reload
  // it so its mount reads the shared IndexedDB pending record.
  await second.reload()
  await expect(second.getByText('POS • Shift Pagi')).toBeVisible()

  // The second tab shares the origin IndexedDB and sees the pending journal.
  await expect(second.getByRole('heading', { name: 'Transaksi belum pasti' })).toBeVisible({ timeout: 15_000 })
  await expect(second.getByRole('button', { name: /Kirim ulang/ })).toBeEnabled({ timeout: 15_000 })
  await second.getByRole('button', { name: /Kirim ulang/ }).click()

  await expect(second.getByRole('heading', { name: 'Struk Digital' })).toBeVisible()
  expect(await countsFor(control, firstKey)).toEqual([1, 1, 1])
})