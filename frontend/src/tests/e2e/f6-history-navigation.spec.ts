import { mkdirSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { test, expect, login, type Page } from './support'

const SHOT_DIR = fileURLToPath(
  new URL('../../../../docs/evidence/UX_P2_A/', import.meta.url),
)

async function shot(page: Page, name: string) {
  mkdirSync(SHOT_DIR, { recursive: true })
  await page.screenshot({ path: path.join(SHOT_DIR, name), fullPage: true })
}

async function seedSales(
  control: (op: string, arg?: unknown) => Promise<unknown>,
  operator: string,
  count: number,
) {
  const rows = Array.from({ length: count }, (_, index) => {
    const id = `F6NAV-${operator}-${String(index + 1).padStart(3, '0')}`
    return `('${id}',0,1,'Tunai',100000,42,'${operator}','Tunai',100000,0,'aktif','2026-12-20T00:00:00+07:00')`
  })
  await control('db-query', {
    sql: `insert into sale(id,menu,qty,method,received,duty_id,seller,payment_method,cash_amount,qr_amount,status,created) values ${rows.join(',')}`,
  })
}

async function preparePage2(page: Page, operator: string): Promise<string> {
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
  await expect(
    page.getByRole('button', { name: 'Berikutnya' }),
  ).toBeEnabled()
  const firstOnPage1 = (
    await page
      .getByRole('row')
      .filter({ hasText: 'F6NAV-' })
      .first()
      .innerText()
  ).trim()
  const page2Response = page.waitForResponse(
    (r) =>
      r.request().method() === 'POST' &&
      new URL(r.url()).pathname === '/api/history' &&
      (r.request().postData()?.includes('"offset":20') ?? false),
  )
  await page.getByRole('button', { name: 'Berikutnya' }).click()
  const response = await page2Response
  expect(response.ok()).toBeTruthy()
  const firstRow = page.getByRole('row').filter({ hasText: 'F6NAV-' }).first()
  await expect(firstRow).not.toHaveText(firstOnPage1, { timeout: 20_000 })
  return firstOnPage1
}

async function gotoFilteredPage2(page: Page, operator: string) {
  const firstOnPage1 = await preparePage2(page, operator)
  await expect(page.getByText(/Halaman 2 dari/)).toBeVisible()
  const firstOnPage2 = (
    await page
      .getByRole('row')
      .filter({ hasText: 'F6NAV-' })
      .first()
      .innerText()
  ).trim()
  expect(firstOnPage2).not.toBe(firstOnPage1)
  await expect(page.getByLabel('Operator')).toHaveValue(operator)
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

test.describe('F6 navigasi riwayat transaksi', () => {
  test.use({ shift: 'owner' })

  test('Owner: filter operator dan halaman 2 bertahan setelah Detail/Back/Refresh', async ({
    page,
    control,
  }) => {
    await seedSales(control, 'e2e.owner', 25)
    await login(page, 'owner')
    await gotoFilteredPage2(page, 'e2e.owner')

    const row = page
      .getByRole('row')
      .filter({ hasText: 'F6NAV-e2e.owner-' })
      .first()
    await expect(row).toBeVisible()
    await row.getByRole('button', { name: 'Detail' }).click()
    await expect(
      page.getByRole('heading', { name: 'Detail Transaksi' }),
    ).toBeVisible()

    await page.goBack()
    await expectHistoryPage2(page, 'e2e.owner')

    await page.reload()
    await expectHistoryPage2(page, 'e2e.owner')

    const backRow = page
      .getByRole('row')
      .filter({ hasText: 'F6NAV-e2e.owner-' })
      .first()
    await backRow.getByRole('button', { name: 'Detail' }).click()
    await expect(
      page.getByRole('heading', { name: 'Detail Transaksi' }),
    ).toBeVisible()
    await page.getByRole('button', { name: 'Kembali' }).click()
    await expectHistoryPage2(page, 'e2e.owner')

    await page.getByRole('button', { name: 'Reset' }).click()
    await expect(page).toHaveURL('/history')
    await expect(page.getByLabel('Operator')).toHaveValue('')
    await expect(page.getByText(/Halaman 1 dari/)).toBeVisible()
  })
})

test.describe('F6 navigasi riwayat transaksi kasir', () => {
  test.use({ shift: 'kasir' })

  test('Kasir: filter operator dan halaman 2 bertahan setelah Detail/Back/Refresh', async ({
    page,
    control,
  }) => {
    await seedSales(control, 'e2e.kasir', 25)
    await login(page, 'kasir')
    await gotoFilteredPage2(page, 'e2e.kasir')

    const row = page
      .getByRole('row')
      .filter({ hasText: 'F6NAV-e2e.kasir-' })
      .first()
    await expect(row).toBeVisible()
    await row.getByRole('button', { name: 'Detail' }).click()
    await expect(
      page.getByRole('heading', { name: 'Detail Transaksi' }),
    ).toBeVisible()

    await page.goBack()
    await expectHistoryPage2(page, 'e2e.kasir')

    await page.reload()
    await expectHistoryPage2(page, 'e2e.kasir')

    await page.getByRole('button', { name: 'Reset' }).click()
    await expect(page).toHaveURL('/history')
    await expect(page.getByLabel('Operator')).toHaveValue('')
    await expect(page.getByText(/Halaman 1 dari/)).toBeVisible()
  })
})

test.describe('F6 bukti navigasi riwayat transaksi (screenshot)', () => {
  test.use({ shift: 'owner' })

  test('F6 bukti navigasi riwayat transaksi (screenshot)', async ({
    page,
    control,
  }) => {
    await seedSales(control, 'e2e.owner', 25)
    await login(page, 'owner')
    await preparePage2(page, 'e2e.owner')
    await expect(page.getByText(/Halaman 2 dari/)).toBeVisible()
    await expect(
      page.getByRole('row').filter({ hasText: 'F6NAV-e2e.owner-001' }),
    ).toBeVisible()
    await shot(page, '01-history-page2-filter.png')

    const row = page
      .getByRole('row')
      .filter({ hasText: 'F6NAV-e2e.owner-' })
      .first()
    await row.getByRole('button', { name: 'Detail' }).click()
    await expect(
      page.getByRole('heading', { name: 'Detail Transaksi' }),
    ).toBeVisible()
    await page.goBack()
    await expect(
      page.getByRole('heading', { name: 'Riwayat Transaksi' }),
    ).toBeVisible()
    await expect(page.getByText(/Halaman 2 dari/)).toBeVisible()
    await expect(
      page.getByRole('row').filter({ hasText: 'F6NAV-e2e.owner-001' }),
    ).toBeVisible()
    await shot(page, '02-history-after-back.png')

    await page.reload()
    await expect(page.getByText(/Halaman 2 dari/)).toBeVisible()
    await expect(
      page.getByRole('row').filter({ hasText: 'F6NAV-e2e.owner-001' }),
    ).toBeVisible()
    await shot(page, '03-history-after-refresh.png')

    await page.getByRole('button', { name: 'Reset' }).click()
    await expect(page).toHaveURL('/history')
    await expect(page.getByText(/Halaman 1 dari/)).toBeVisible()
    await expect(
      page.getByRole('row').filter({ hasText: 'F6NAV-e2e.owner-025' }),
    ).toBeVisible()
    await shot(page, '04-history-reset-page1.png')
  })
})
