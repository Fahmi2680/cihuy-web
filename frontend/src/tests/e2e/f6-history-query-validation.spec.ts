import { test, expect, login, type Page } from './support'

async function seedSales(
  control: (op: string, arg?: unknown) => Promise<unknown>,
  operator: string,
  start: number,
  count: number,
) {
  const rows = Array.from({ length: count }, (_, index) => {
    const number = String(start + index).padStart(3, '0')
    const id = `F6NAV-${operator}-${number}`
    return `('${id}',0,1,'Tunai',100000,42,'${operator}','Tunai',100000,0,'aktif','2026-12-20T00:00:00+07:00')`
  })
  await control('db-query', {
    sql: `insert into sale(id,menu,qty,method,received,duty_id,seller,payment_method,cash_amount,qr_amount,status,created) values ${rows.join(',')}`,
  })
}

async function preparePage2(page: Page, operator: string) {
  await page.goto('/history')
  await expect(
    page.getByRole('heading', { name: 'Riwayat Transaksi' }),
  ).toBeVisible()
  await page.getByLabel('Tanggal').fill('2026-12-20')
  await page.getByLabel('Operator').fill(operator)
  await page.getByLabel('Metode').selectOption('Tunai')
  await page.getByLabel('Status').selectOption('aktif')
  await page.getByRole('button', { name: 'Terapkan filter' }).click()
  await expect(page.getByText(/^25 transaksi$/)).toBeVisible()
  const firstRow = page.getByRole('row').filter({ hasText: 'F6NAV-' }).first()
  const firstOnPage1 = (await firstRow.innerText()).trim()
  await page.getByRole('button', { name: 'Berikutnya' }).click()
  await expect(firstRow).not.toHaveText(firstOnPage1)
  await expect(page.getByText(/Halaman 2 dari/)).toBeVisible()
}

async function expectHistoryPage2(page: Page, operator: string) {
  await expect(page.getByLabel('Tanggal')).toHaveValue('2026-12-20')
  await expect(page.getByLabel('Operator')).toHaveValue(operator)
  await expect(page.getByLabel('Metode')).toHaveValue('Tunai')
  await expect(page.getByLabel('Status')).toHaveValue('aktif')
  const url = new URL(page.url())
  expect(url.pathname).toBe('/history')
  expect(url.searchParams.get('date')).toBe('2026-12-20')
  expect(url.searchParams.get('operator')).toBe(operator)
  expect(url.searchParams.get('payment_method')).toBe('Tunai')
  expect(url.searchParams.get('status')).toBe('aktif')
  expect(url.searchParams.get('page')).toBe('2')
  await expect(page.getByText(/Halaman 2 dari/)).toBeVisible()
}

test.describe('F6 query parameter tidak valid', () => {
  test.use({ shift: 'owner' })

  test('Owner: parameter query tidak valid dinormalkan tanpa error', async ({
    page,
    control,
  }) => {
    await seedSales(control, 'e2e.owner', 1, 25)
    await login(page, 'owner')

    const cases = [
      { url: '/history?page=999', page: '2', indicator: /Halaman 2 dari 2/ },
      { url: '/history?page=0', page: null, indicator: /Halaman 1 dari 2/ },
      { url: '/history?page=abc', page: null, indicator: /Halaman 1 dari 2/ },
      {
        url: '/history?shift_id=abc',
        page: null,
        indicator: /Halaman 1 dari 2/,
      },
      {
        url: '/history?status=invalid',
        page: null,
        indicator: /Halaman 1 dari 2/,
      },
      {
        url: '/history?payment_method=invalid',
        page: null,
        indicator: /Halaman 1 dari 2/,
      },
      {
        url: '/history?date=2026-13-99',
        page: null,
        indicator: /Halaman 1 dari 2/,
      },
      {
        url: '/history?period=2026-13',
        page: null,
        indicator: /Halaman 1 dari 2/,
      },
    ]

    for (const testCase of cases) {
      await page.goto(testCase.url)
      await expect(page.getByText(testCase.indicator)).toBeVisible()
      await expect(
        page.getByText(/Gagal memuat riwayat transaksi/),
      ).toHaveCount(0)
      const url = new URL(page.url())
      expect(url.pathname).toBe('/history')
      if (testCase.page) {
        expect(url.searchParams.get('page')).toBe(testCase.page)
      } else {
        expect(url.searchParams.get('page')).toBeNull()
      }
      if (testCase.url.includes('shift_id=abc')) {
        expect(url.searchParams.has('shift_id')).toBe(false)
      }
      if (testCase.url.includes('status=invalid')) {
        expect(url.searchParams.has('status')).toBe(false)
      }
      if (testCase.url.includes('payment_method=invalid')) {
        expect(url.searchParams.has('payment_method')).toBe(false)
      }
      if (testCase.url.includes('date=2026-13-99')) {
        expect(url.searchParams.has('date')).toBe(false)
      }
      if (testCase.url.includes('period=2026-13')) {
        expect(url.searchParams.has('period')).toBe(false)
      }
    }
  })
})

test.describe('F6 navigasi browser Back/Forward', () => {
  test.use({ shift: 'owner' })

  test('Owner: Back dan Forward kembali ke halaman 2 yang sama', async ({
    page,
    control,
  }) => {
    await seedSales(control, 'e2e.owner', 1, 25)
    await login(page, 'owner')
    await preparePage2(page, 'e2e.owner')

    const row = page
      .getByRole('row')
      .filter({ hasText: 'F6NAV-e2e.owner-' })
      .first()
    await row.getByRole('button', { name: 'Detail' }).click()
    await expect(
      page.getByRole('heading', { name: 'Detail Transaksi' }),
    ).toBeVisible()

    await page.goBack()
    await expectHistoryPage2(page, 'e2e.owner')

    await page.goForward()
    await expect(
      page.getByRole('heading', { name: 'Detail Transaksi' }),
    ).toBeVisible()

    await page.goBack()
    await expectHistoryPage2(page, 'e2e.owner')
  })
})

test.describe('F6 pagination saat jumlah transaksi berubah', () => {
  test.use({ shift: 'owner' })

  test('Owner: halaman otomatis kembali ke 1 bila jumlah transaksi berkurang', async ({
    page,
    control,
  }) => {
    await seedSales(control, 'e2e.owner', 1, 25)
    await login(page, 'owner')
    await preparePage2(page, 'e2e.owner')

    await control('db-query', {
      sql: "delete from sale where id like 'F6NAV-e2e.owner-%' and id > 'F6NAV-e2e.owner-005'",
    })
    await page.reload()

    await expect(page.getByText(/Halaman 1 dari/)).toBeVisible()
    const url = new URL(page.url())
    expect(url.pathname).toBe('/history')
    expect(url.searchParams.get('page')).toBeNull()
    expect(url.searchParams.get('date')).toBe('2026-12-20')
    expect(url.searchParams.get('operator')).toBe('e2e.owner')
    expect(url.searchParams.get('payment_method')).toBe('Tunai')
    expect(url.searchParams.get('status')).toBe('aktif')
    await expect(
      page.getByRole('row').filter({ hasText: 'F6NAV-e2e.owner-001' }),
    ).toBeVisible()
    await expect(
      page.getByRole('row').filter({ hasText: 'F6NAV-e2e.owner-006' }),
    ).toHaveCount(0)
  })

  test('Owner: halaman 2 tetap bila jumlah transaksi bertambah', async ({
    page,
    control,
  }) => {
    await seedSales(control, 'e2e.owner', 1, 25)
    await login(page, 'owner')
    await preparePage2(page, 'e2e.owner')

    await seedSales(control, 'e2e.owner', 26, 10)
    await page.reload()

    await expectHistoryPage2(page, 'e2e.owner')
  })
})
