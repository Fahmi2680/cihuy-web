// F-01 pagination URL persistence: page survives F5, refresh button, modal, back/forward.
import { expect, login, test } from './support'

test.describe('F-01 riwayat kiriman pagination URL', () => {
  test.use({ shift: 'owner' })

  test('page URL bertahan saat F5, Perbarui, modal Detail, dan Back/Forward', async ({ page, control }) => {
    await login(page, 'owner')
    await control('db-query', {
      sql: "with recursive n(x) as (select 1 union all select x+1 from n where x<205) "
        + "insert into delivery(duty_id,ref,receiver,source,received_at,operation_id,payload_fingerprint,note) "
        + "select 42,printf('KRM-PAGE-%03d',x),'e2e.owner','E2E',"
        + "printf('2026-12-19T%02d:%02d:00+07:00',8+(x-1)/60,(x-1)%60),"
        + "null,printf('%064d',x),'pagination' from n",
    })
    await control('db-query', {
      sql: "with recursive n(x) as (select 1 union all select x+1 from n where x<205) "
        + "insert into delivery_item(duty_id,ref,catalog_id,quantity,historical_name,unit_snapshot,stock_movement_id) "
        + "select 42,printf('KRM-PAGE-%03d',x),5,1,'Stok Gabungan Dimsum','pcs',null from n",
    })

    await page.goto('/inventory/history')
    await expect(page).toHaveURL(/\/inventory\/history\?page=1$/)
    await expect(page.getByText('Halaman 1 dari 11')).toBeVisible()
    await expect(page.getByText('KRM-PAGE-205')).toBeVisible()

    await page.goto('/inventory/history?page=2')
    await expect(page.getByText('Halaman 2 dari 11')).toBeVisible()
    await page.reload()
    await expect(page).toHaveURL(/\/inventory\/history\?page=2$/)
    await expect(page.getByText('Halaman 2 dari 11')).toBeVisible()
    await expect(page.getByText('KRM-PAGE-185')).toBeVisible()

    await page.goto('/inventory/history?page=10')
    await expect(page.getByText('Halaman 10 dari 11')).toBeVisible()
    await page.reload()
    await expect(page).toHaveURL(/\/inventory\/history\?page=10$/)
    await expect(page.getByText('Halaman 10 dari 11')).toBeVisible()

    await page.getByRole('button', { name: 'Perbarui', exact: true }).click()
    await expect(page.getByText('Halaman 10 dari 11')).toBeVisible()
    await expect(page).toHaveURL(/\/inventory\/history\?page=10$/)

    const detailButton = page.locator('tbody tr').first().getByRole('button', { name: 'Detail', exact: true })
    await detailButton.click()
    const dialog = page.getByRole('dialog', { name: 'Detail Kiriman' })
    await expect(dialog).toBeVisible()
    await dialog.getByRole('button', { name: 'Tutup', exact: true }).click()
    await expect(dialog).toHaveCount(0)
    await expect(page).toHaveURL(/\/inventory\/history\?page=10$/)
    await expect(page.getByText('Halaman 10 dari 11')).toBeVisible()

    await page.goto('/inventory/history?page=2')
    await expect(page.getByText('Halaman 2 dari 11')).toBeVisible()
    await page.getByRole('button', { name: 'Berikutnya', exact: true }).click()
    await expect(page).toHaveURL(/\/inventory\/history\?page=3$/)
    await expect(page.getByText('Halaman 3 dari 11')).toBeVisible()
    await page.goBack()
    await expect(page).toHaveURL(/\/inventory\/history\?page=2$/)
    await expect(page.getByText('Halaman 2 dari 11')).toBeVisible()
    await page.goForward()
    await expect(page).toHaveURL(/\/inventory\/history\?page=3$/)
    await expect(page.getByText('Halaman 3 dari 11')).toBeVisible()
  })
})
