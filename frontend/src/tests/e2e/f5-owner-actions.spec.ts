// F5 browser acceptance: real UI actions for discrepancy approve/reject/recount,
// stale case_version, return/refund stock, over-limit rejection, and cashier
// route restriction. Every test gets an isolated fixture DB; no operational DB.
import { test, expect, login } from './support'
import type { Page } from '@playwright/test'

type Control = (op: string, arg?: unknown) => Promise<unknown>

const insertCatalog = (id: number, name: string) => `
  insert into catalog(id,name,price,branch_id,type,unit,is_active,stock_mode,is_internal)
  values(${id},'${name}',10000,'PLAJU','eceran','pcs',1,'independent',0)
`;
const insertStock = (id: number, quantity: number) => `
  insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason)
  values('PLAJU',${id},'awal',${quantity},'sistem','setup','setup uji UI F5')
`;
const insertDiscrepancy = (catalogId: number, physical: number, book: number) => `
  insert into stock_discrepancy(
    duty_id,sys_stock_at_audit,phys_stock_at_audit,diff,reason,reporter,reported_at,
    check_status,catalog_id,anchor_physical,anchor_book_stock,case_version
  ) values(
    42,${book},${physical},${physical - book},'Uji UI F5','owner','2026-12-18T08:00:00',
    'pending',${catalogId},${physical},${book},1
  )
`;

async function seedF5(control: Control) {
  // A shared_pool package sale (catalog 1, qty 2) with 16 historical units
  // of component 5 and the canonical "Penjualan paket" reason.
  await control('db-query', {
    sql: "insert into sale(id,menu,qty,method,received,duty_id,seller,branch_id,payment_method,cash_amount,qr_amount,status) values('VIS-043',1,2,'Tunai',100000,42,'e2e.owner','PLAJU','Tunai',100000,0,'aktif')",
  })
  await control('db-query', {
    sql: "insert into sale_item(sale_id,catalog_id,quantity,historical_price,subtotal) values('VIS-043',1,2,50000,100000)",
  })
  await control('db-query', {
    sql: "insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason) values('PLAJU',5,'keluar',16,'e2e.owner','VIS-043','Penjualan paket')",
  })
  for (const id of [100, 101, 102]) {
    await control('db-query', { sql: insertCatalog(id, `Uji UI #${id}`) })
    await control('db-query', { sql: insertStock(id, 100) })
  }
  await control('db-query', { sql: insertDiscrepancy(100, 90, 100) })
  await control('db-query', { sql: insertDiscrepancy(101, 90, 100) })
  await control('db-query', { sql: insertDiscrepancy(102, 90, 100) })
}

async function dbScalar(control: Control, sql: string): Promise<string> {
  const rows = (await control('db-query', { sql })) as unknown[][]
  return String(rows[0]?.[0] ?? '')
}

async function dbStock(control: Control, catalogId: number): Promise<string> {
  return dbScalar(
    control,
    `select coalesce(sum(case type when 'awal' then quantity when 'masuk' then quantity else -quantity end),0) `
    + `from stock_movement where catalog_id=${catalogId}`,
  )
}

async function fillCorrectionForm(
  page: Page,
  values: {
    operationId: string
    saleId: string
    catalogId: string
    qty: string
    method: 'Tunai' | 'Penyesuaian stok'
    reason?: string
  },
) {
  await page.getByLabel(/ID transaksi penjualan/i).fill(values.saleId)
  await page.getByLabel(/Alasan \(wajib\)/i).fill(values.reason ?? 'Retur uji UI')
  const row = page.locator('form tbody tr').first()
  const productSelect = row.locator('select').nth(0)
  await expect(productSelect).toBeEnabled()
  await productSelect.selectOption(values.catalogId)
  await row.locator('input').nth(0).fill(values.qty)
  await row.locator('select').nth(1).selectOption(values.method)
  await row.locator('input').nth(1).fill('')
  await page.getByLabel(/operation_id \(idempotency\)/i).fill(values.operationId)
}

test.describe('F5 owner discrepancy actions', () => {
  test.use({ shift: 'owner' })

  test('owner approves a discrepancy from the inventory UI', async ({ page, control }) => {
    await seedF5(control)
    await login(page, 'owner')
        await page.goto('/owner/inventory')
            await expect(page.getByRole('heading', { name: 'Inventori & Mutasi Stok' })).toBeVisible()
            await page.getByRole('tab', { name: /Selisih Stok/ }).click()

    const row = page.locator('tr', { hasText: 'Uji UI #100' }).filter({ hasText: 'Menunggu' })
    await expect(row).toHaveCount(1)
    await row.getByRole('button', { name: 'Setujui' }).click()
    const dialog = page.getByRole('dialog', { name: 'Detail selisih stok' })
    await expect(dialog).toBeVisible()
    await dialog.locator('textarea').fill('Disetujui lewat UI')
    await dialog.getByRole('button', { name: 'Setujui & sesuaikan stok' }).click()

    await expect(page.getByText(/Selisih disetujui/)).toBeVisible()
    await expect(page.locator('tr', { hasText: 'Uji UI #100' }).filter({ hasText: 'Disetujui' })).toHaveCount(1)

    expect(await dbScalar(control, "select check_status from stock_discrepancy where catalog_id=100 and case_version=1")).toBe('approved')
    expect(await dbStock(control, 100)).toBe('90')
    expect(await dbScalar(control, "select count(*) from stock_movement where catalog_id=100 and type='penyesuaian'")).toBe('1')
    expect(await dbScalar(control, 'select count(*) from stock_discrepancy_event where discrepancy_id=(select id from stock_discrepancy where catalog_id=100 and case_version=1)')).toBe('1')
  })

  test('owner rejects to perlu hitung ulang and recounts without stock adjustment', async ({ page, control }) => {
    await seedF5(control)
    await login(page, 'owner')
        await page.goto('/owner/inventory')
            await expect(page.getByRole('heading', { name: 'Inventori & Mutasi Stok' })).toBeVisible()
            await page.getByRole('tab', { name: /Selisih Stok/ }).click()

    const pending = page.locator('tr', { hasText: 'Uji UI #101' }).filter({ hasText: 'Menunggu' })
    await expect(pending).toHaveCount(1)
    await pending.getByRole('button', { name: 'Tolak' }).click()
    let dialog = page.getByRole('dialog', { name: 'Detail selisih stok' })
    await expect(dialog).toBeVisible()
    await dialog.locator('textarea').fill('Rusak, perlu hitung ulang')
    await dialog.getByRole('button', { name: 'Tolak & minta recount' }).click()
    await expect(page.getByText(/ditolak; status berubah menjadi Perlu hitung ulang/)).toBeVisible()

    const recountRow = page.locator('tr', { hasText: 'Uji UI #101' }).filter({ hasText: 'Perlu hitung ulang' })
    await expect(recountRow).toHaveCount(1)
    await recountRow.getByRole('button', { name: 'Hitung ulang' }).click()
    dialog = page.getByRole('dialog', { name: 'Detail selisih stok' })
    await expect(dialog).toBeVisible()
    await dialog.locator('input[type=number]').fill('100')
    await dialog.getByLabel(/Catatan \(opsional\)/i).fill('Fisik kembali 100')
    await dialog.getByRole('button', { name: 'Simpan hitung ulang' }).click()
    await expect(page.getByText(/Hitung ulang disimpan/)).toBeVisible()
    await expect(page.locator('tr', { hasText: 'Uji UI #101' }).filter({ hasText: 'Reconciled tanpa penyesuaian' })).toHaveCount(1)

    expect(await dbScalar(control, "select check_status from stock_discrepancy where catalog_id=101 and case_version=2")).toBe('reconciled_without_adjustment')
    expect(await dbStock(control, 101)).toBe('100')
    expect(await dbScalar(control, "select count(*) from stock_movement where catalog_id=101 and type!='awal'")).toBe('0')
  })

  test('stale case_version returns 409 and the UI reloads without stock mutation', async ({ page, control }) => {
    await seedF5(control)
    await login(page, 'owner')
        await page.goto('/owner/inventory')
            await expect(page.getByRole('heading', { name: 'Inventori & Mutasi Stok' })).toBeVisible()
            await page.getByRole('tab', { name: /Selisih Stok/ }).click()

    const row = page.locator('tr', { hasText: 'Uji UI #102' }).filter({ hasText: 'Menunggu' })
    await expect(row).toHaveCount(1)
    await row.getByRole('button', { name: 'Setujui' }).click()
    const dialog = page.getByRole('dialog', { name: 'Detail selisih stok' })
    await expect(dialog).toBeVisible()
    await dialog.locator('textarea').fill('Stale UI')

    // Move the case after the detail was opened: old v1/anchor 90 must be 409.
    await control('db-query', {
      sql: "update stock_discrepancy set case_version=2, anchor_physical=85 where catalog_id=102 and check_status='pending'",
    })

    const responsePromise = page.waitForResponse(
      (response) =>
        response.request().method() === 'POST' &&
        new URL(response.url()).pathname === '/api/stock-discrepancy',
    )
    await dialog.getByRole('button', { name: 'Setujui & sesuaikan stok' }).click()
    const response = await responsePromise
    expect(response.status()).toBe(409)
    const body = (await response.json()) as { code?: string }
    expect(body.code).toBe('STALE_CASE_VERSION')

    // The UI closes the stale detail and reloads the latest list.
    await expect(page.locator('tr', { hasText: 'Uji UI #102' }).filter({ hasText: 'Menunggu' })).toHaveCount(1)
    expect(await dbStock(control, 102)).toBe('100')
    expect(await dbScalar(control, "select count(*) from stock_movement where catalog_id=102 and type!='awal'")).toBe('0')
    expect(await dbScalar(control, 'select case_version from stock_discrepancy where catalog_id=102 and check_status=\'pending\'')).toBe('2')
  })
})

test.describe('F5 owner correction actions', () => {
  test.use({ shift: 'owner' })

  test('owner cancels multi-product sale from summary without manual items', async ({ page, control }) => {
    await seedF5(control)
    await control('db-query', {
      sql: "insert into sale(id,menu,qty,method,received,duty_id,seller,branch_id,payment_method,cash_amount,qr_amount,status) values('VIS-BATAL',1,4,'Tunai',40000,42,'e2e.owner','PLAJU','Tunai',40000,0,'aktif')",
    })
    await control('db-query', {
      sql: "insert into sale_item(sale_id,catalog_id,quantity,historical_price,subtotal) values('VIS-BATAL',100,3,10000,30000)",
    })
    await control('db-query', {
      sql: "insert into sale_item(sale_id,catalog_id,quantity,historical_price,subtotal) values('VIS-BATAL',101,1,10000,10000)",
    })
    await control('db-query', {
      sql: "insert into correction(operation_id,reference_type,reference_id,reason,actor,time,act_koreksi,refund_method,refund_amount) values('op-ui-prior-retur','sale','VIS-BATAL','Retur sebagian','owner','2026-12-19T09:00:00+07:00','retur','Tunai',10000)",
    })
    await control('db-query', {
      sql: "insert into correction_item(correction_id,sale_id,catalog_id,qty,refund_method,refund_amount) values((select id from correction where operation_id='op-ui-prior-retur'),'VIS-BATAL',100,1,'Tunai',10000)",
    })

    await login(page, 'owner')
    await page.goto('/owner/corrections')
    await expect(page.getByRole('heading', { name: 'Koreksi, Retur & Refund' })).toBeVisible()
    await page.getByLabel('Aktor koreksi').selectOption('batal')
    await page.getByLabel(/ID transaksi penjualan/i).fill('VIS-BATAL')
    const summary = page.getByTestId('correction-cancel-summary')
    await expect(summary).toContainText('Uji UI #100')
    await expect(summary).toContainText('Uji UI #101')
    await expect(page.getByTestId('correction-cancel-total')).toContainText('Rp30.000')
    await expect(page.locator('form tbody tr')).toHaveCount(2)
    await expect(page.getByLabel(/Alasan \(wajib\)/i)).toBeVisible()
    await page.getByLabel(/Alasan \(wajib\)/i).fill('Batal transaksi penuh')
    await page.getByLabel(/operation_id/i).fill('op-ui-batal')
    await page.getByRole('button', { name: 'Simpan koreksi', exact: true }).click()
    await expect(page.getByText(/Koreksi berhasil disimpan/)).toBeVisible({ timeout: 15_000 })

    expect(await dbScalar(control, "select status from sale where id='VIS-BATAL'")).toBe('batal')
    expect(await dbScalar(control, "select refund_amount from correction where operation_id='op-ui-batal'")).toBe('30000')
    const remaining = (await control('db-query', {
      sql: "select ci.catalog_id,ci.qty from correction_item ci join correction c on c.id=ci.correction_id where c.operation_id='op-ui-batal' order by ci.catalog_id",
    })) as unknown[][]
    expect(remaining.map((row) => [Number(row[0]), Number(row[1])])).toEqual([[100, 2], [101, 1]])

    // Second cancellation attempt is blocked with a clear message and no mutation.
    await page.getByLabel('Aktor koreksi').selectOption('batal')
    await page.getByLabel(/ID transaksi penjualan/i).fill('VIS-BATAL')
    await expect(page.getByText('Transaksi sudah batal')).toBeVisible()
    await page.getByLabel(/Alasan \(wajib\)/i).fill('Coba batal kedua')
    await page.getByLabel(/operation_id/i).fill('op-ui-batal-2')
    await page.getByRole('button', { name: 'Simpan koreksi', exact: true }).click()
    await expect(page.getByText('Transaksi sudah batal; tidak dapat dibatalkan lagi.')).toBeVisible()
    expect(await dbScalar(control, "select count(*) from correction where reference_id='VIS-BATAL' and act_koreksi='batal'")).toBe('1')
  })

  test('owner returns shared_pool through UI and rejects over-limit quantity', async ({ page, control }) => {
    await seedF5(control)
    await login(page, 'owner')
    await page.goto('/owner/corrections')
    await expect(page.getByRole('heading', { name: 'Koreksi, Retur & Refund' })).toBeVisible()
    const beforeStock = await dbStock(control, 5)

    // Over-limit return (3 of 2 sold) is refused before any mutation.
    await fillCorrectionForm(page, {
      operationId: 'op-ui-over',
            saleId: 'VIS-043',
            catalogId: '1',
            qty: '3',
            method: 'Tunai',
    })
    await page.getByRole('button', { name: 'Simpan koreksi' }).click()
    const qtyValid = await page.locator('form tbody tr input[type="number"]').first().evaluate((el) => (el as HTMLInputElement).checkValidity())
    expect(qtyValid).toBe(false)
    expect(await dbStock(control, 5)).toBe(beforeStock)
    expect(await dbScalar(control, 'select count(*) from correction')).toBe('0')

    // Valid historical package return restores the 16 component units.
    await fillCorrectionForm(page, {
      operationId: 'op-ui-ok',
            saleId: 'VIS-043',
            catalogId: '1',
            qty: '2',
            method: 'Penyesuaian stok',
          })
          await page.getByRole('button', { name: 'Simpan koreksi' }).click()
          await expect(page.getByText(/Koreksi berhasil disimpan/)).toBeVisible()
              const correctionRow = page.locator('tr').filter({ hasText: 'VIS-043' }).filter({ hasText: 'Sale #' })
                  await expect(correctionRow).toHaveCount(1)
                  await correctionRow.getByRole('button', { name: 'Detail' }).click()
                  const detailModal = page.getByTestId('correction-detail-modal')
                  await expect(detailModal).toBeVisible()
                  const adjustmentRow = detailModal
                    .getByTestId('correction-detail-adjustment')
                    .getByRole('row')
                    .filter({ hasText: 'Stok Gabungan Dimsum' })
                  await expect(adjustmentRow).toContainText('16')

          expect(await dbStock(control, 5)).toBe(String(Number(beforeStock) + 16))
          expect(await dbScalar(control, "select count(*) from correction where operation_id='op-ui-ok'")).toBe('1')
          // The original sale is not deleted.
          expect(await dbScalar(control, "select status from sale where id='VIS-043'")).toBe('aktif')
  })
})

test.describe('F5 cashier restriction', () => {
  test.use({ shift: 'kasir' })

  test('kasir cannot open owner correction or inventory screens', async ({ page }) => {
    await login(page, 'kasir')
    await page.goto('/owner/corrections')
    await expect(page).toHaveURL(new RegExp('/dashboard$'))
    await expect(page.getByText('Buat koreksi')).toHaveCount(0)

    await page.goto('/owner/inventory')
    await expect(page).toHaveURL(new RegExp('/dashboard$'))
    await expect(page.getByText('Inventori & Mutasi Stok')).toHaveCount(0)
  })
})