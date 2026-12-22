// Catalog UX: tabs/search/pagination, modal edit, status actions, and POS hiding.
import { test, expect, login } from './support'

type Control = (op: string, arg?: unknown) => Promise<unknown>

async function insertCatalog(control: Control, id: number, name: string, isActive: number, stockMode: string) {
  await control('db-query', {
    sql: `insert into catalog(id,name,price,branch_id,type,unit,is_active,stock_mode,category_id)
          values(${id},'${name}',15000,'PLAJU','eceran','pcs',${isActive},'${stockMode}',1)`,
  })
}

async function insertStock(control: Control, catalogId: number, quantity: number) {
  await control('db-query', {
    sql: `insert into stock_movement(branch_id,catalog_id,type,quantity,actor,reference_id,reason)
          values('PLAJU',${catalogId},'awal',${quantity},'sistem','setup-catalog-ux','setup UI katalog UX')`,
  })
}

test.describe('Catalog UX owner', () => {
  test.use({ shift: 'owner' })

  test('tabs, search, and pagination work together', async ({ page, control }) => {
    for (let index = 0; index < 25; index += 1) {
      await insertCatalog(control, 1000 + index, `UX Page ${String(index).padStart(2, '0')}`, 1, 'untracked')
    }
    await login(page, 'owner')
    await page.goto('/owner/catalog')
    await expect(page.getByRole('heading', { name: 'Manajemen Katalog', exact: true })).toBeVisible()

    await expect(page.getByRole('row', { name: /UX Page 00/ })).toBeVisible()
    await expect(page.getByRole('row', { name: /UX Page 24/ })).toHaveCount(0)

    await page.getByRole('button', { name: 'Berikutnya' }).click()
    await expect(page.getByRole('row', { name: /UX Page 20/ })).toBeVisible()
    await expect(page.getByRole('row', { name: /UX Page 13/ })).toHaveCount(0)

    await page.getByTestId('catalog-search').fill('UX Page')
    await expect(page.getByRole('row', { name: /UX Page 00/ })).toBeVisible()
    await expect(page.getByRole('row', { name: /UX Page 20/ })).toHaveCount(0)

    await page.getByTestId('catalog-tab-nonaktif').click()
    await expect(page.getByRole('row', { name: /UX Page/ })).toHaveCount(0)
  })

  test('edit modal and activate/deactivate actions keep the active tab', async ({ page, control }) => {
    await insertCatalog(control, 2000, 'UX Edit Target', 1, 'untracked')
    await insertStock(control, 2000, 50)
    await login(page, 'owner')
    await page.goto('/owner/catalog')
    await page.getByTestId('catalog-search').fill('UX Edit Target')
    const row = page.getByRole('row', { name: /UX Edit Target/ })
    await expect(row).toBeVisible()

    await row.getByRole('button', { name: 'Edit' }).click()
    const dialog = page.getByTestId('catalog-edit-modal')
    await expect(dialog).toBeVisible()
    await expect(dialog.getByLabel('Nama produk')).toHaveValue('UX Edit Target')
    await expect(dialog.getByTestId('catalog-edit-type')).toHaveValue('eceran')
    await expect(dialog.getByTestId('catalog-edit-unit')).toHaveValue('pcs')

    await dialog.getByLabel('Nama produk').fill('UX Edit Target V2')
    await dialog.getByTestId('catalog-edit-save').click()
    await expect(dialog).toHaveCount(0)
    await expect(page.getByRole('row', { name: /UX Edit Target V2/ })).toBeVisible()
    await expect(page.getByTestId('catalog-tab-aktif')).toHaveAttribute('aria-selected', 'true')

    const activeRow = page.getByRole('row', { name: /UX Edit Target V2/ })
    await activeRow.getByRole('button', { name: 'Nonaktifkan' }).click()
    const confirm = page.getByTestId('catalog-status-dialog')
    await expect(confirm).toBeVisible()
    await confirm.getByRole('button', { name: 'Nonaktifkan' }).click()
    await expect(page.getByTestId('catalog-tab-aktif')).toHaveAttribute('aria-selected', 'true')
    await expect(page.getByRole('row', { name: /UX Edit Target V2/ })).toHaveCount(0)

    await page.getByTestId('catalog-tab-nonaktif').click()
    await expect(page.getByRole('row', { name: /UX Edit Target V2/ })).toBeVisible()
    await page.getByRole('row', { name: /UX Edit Target V2/ }).getByRole('button', { name: 'Aktifkan Kembali' }).click()
    const confirmAgain = page.getByTestId('catalog-status-dialog')
    await expect(confirmAgain).toBeVisible()
    await confirmAgain.getByRole('button', { name: 'Aktifkan Kembali' }).click()
    await expect(page.getByTestId('catalog-tab-nonaktif')).toHaveAttribute('aria-selected', 'true')
    await expect(page.getByRole('row', { name: /UX Edit Target V2/ })).toHaveCount(0)

    await page.getByTestId('catalog-tab-aktif').click()
    await expect(page.getByRole('row', { name: /UX Edit Target V2/ })).toBeVisible()
  })
})

test.describe('Catalog POS visibility', () => {
  test.use({ shift: 'kasir' })

  test('kasir POS does not show an inactive product', async ({ page, control }) => {
    await insertCatalog(control, 3000, 'UX Hanya Nonaktif', 0, 'untracked')
    await insertCatalog(control, 3001, 'UX Jual Aktif', 1, 'untracked')
    await insertStock(control, 3001, 50)
    await login(page, 'kasir')
    await page.goto('/pos')
    await expect(page.getByRole('button', { name: /UX Jual Aktif/ })).toBeVisible()
    await expect(page.getByText('UX Hanya Nonaktif')).toHaveCount(0)
  })
})
