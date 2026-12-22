// Live browser acceptance (headed) untuk FINAL PRE-UAT REVIEW.
// Setiap test memakai fixture backend SQLite terisolasi dari support.ts.
import { expect, login, openLogout, test } from '../e2e/support'
import type { Page } from '@playwright/test'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'

type Control = (op: string, arg?: unknown) => Promise<unknown>

const EVIDENCE = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  '../../../../.local/playwright/screenshots/live-acceptance-retest-2026-12-19',
)
fs.mkdirSync(EVIDENCE, { recursive: true })

const todayWib = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Jakarta' }).format(new Date())
const monthWib = () => todayWib().slice(0, 7)

async function shot(page: Page, name: string) {
  await page.screenshot({ path: path.join(EVIDENCE, name), fullPage: true })
}

async function pngBuffer(page: Page, color: string, label: string): Promise<Buffer> {
  const base64 = await page.evaluate(({ color, label }) => {
    const canvas = document.createElement('canvas')
    canvas.width = 240
    canvas.height = 180
    const ctx = canvas.getContext('2d')
    if (!ctx) throw new Error('canvas tidak tersedia')
    ctx.fillStyle = color
    ctx.fillRect(0, 0, canvas.width, canvas.height)
    ctx.fillStyle = '#ffffff'
    ctx.font = 'bold 28px sans-serif'
    ctx.fillText(label, 24, 100)
    return canvas.toDataURL('image/png').split(',')[1]
  }, { color, label })
  return Buffer.from(base64, 'base64')
}

const jpeg = Buffer.from([0xff, 0xd8, 0xff, 0xe0, 0x00, 0x10, 0x00, 0x00, 0x01, 0x03, 0x01, 0x22, 0x00, 0x01, 0x01, 0x00, 0xff, 0xd9])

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

async function expectNoOverflow(page: Page, label: string) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  expect(overflow, `horizontal overflow ${label}`).toBeLessThanOrEqual(1)
}

test.describe('LIVE-01 alur utama owner-kasir sampai tutup tanpa selisih', () => {
  test.use({ shift: 'none' })

  test('login owner, katalog/foto, login kasir, buka shift, kiriman, modal, POS tunai/QRIS/kombinasi, riwayat, tutup tanpa selisih', async ({ page, control }) => {
    test.setTimeout(300_000)
    const productName = 'Produk Live Acceptance'

    // 1. Owner login + dashboard.
    await login(page, 'owner')
    await expect(page.getByRole('heading', { name: /Selamat datang/i })).toBeVisible()
    await shot(page, '01-owner-dashboard.png')

    // 2. Katalog: tambah produk + upload / ganti / hapus foto.
    await page.goto('/owner/catalog')
    await expect(page.getByRole('heading', { name: 'Manajemen Katalog', exact: true })).toBeVisible()
    await page.getByTestId('catalog-name').fill(productName)
    await page.getByTestId('catalog-price').fill('12000')
    await page.getByTestId('catalog-type').selectOption('eceran')
    await page.getByTestId('catalog-unit').fill('pcs')
    await page.getByTestId('catalog-stock-mode').selectOption('independent')
    await page.getByTestId('catalog-category').selectOption({ label: 'Dimsum' })
    await page.getByRole('button', { name: 'Tambah Produk', exact: true }).click()
    await expect(page.getByText(/ditambahkan/)).toBeVisible()
    const catalogRow = page.locator('tbody tr', { hasText: productName }).first()
    await expect(catalogRow).toBeVisible()
    await catalogRow.getByRole('button', { name: 'Foto', exact: true }).click()
    const photoDialog = page.getByTestId('catalog-photo-dialog')
    await expect(photoDialog).toBeVisible()
    await expect(photoDialog.getByText('Belum ada foto; placeholder akan ditampilkan.')).toBeVisible()

    const photoInput = photoDialog.getByTestId('catalog-photo-input')
    await photoInput.setInputFiles({ name: 'foto-1.png', mimeType: 'image/png', buffer: await pngBuffer(page, '#c0000a', 'FOTO 1') })
    await expect(photoDialog.getByText('Foto produk berhasil disimpan.')).toBeVisible({ timeout: 15_000 })
    await expect(photoDialog.getByText('Foto produk tersimpan.')).toBeVisible()
    const photoImg = photoDialog.locator('[data-testid="product-photo"]').first()
    await expect(photoImg).toBeVisible()
    const firstSrc = await photoImg.getAttribute('src')
    expect(firstSrc).toMatch(/\/api\/catalog-photo\/product_photos\//)
    await shot(page, '02-catalog-photo-upload.png')

    await photoInput.setInputFiles({ name: 'foto-2.png', mimeType: 'image/png', buffer: await pngBuffer(page, '#1d4ed8', 'FOTO 2') })
    await expect(photoDialog.getByText('Foto produk berhasil disimpan.')).toBeVisible({ timeout: 15_000 })
    await expect.poll(async () => await photoImg.getAttribute('src'), { timeout: 15_000 }).not.toBe(firstSrc)
    await expect(photoDialog.getByText(/Ganti Foto/)).toBeVisible()
    await shot(page, '03-catalog-photo-replace.png')

    await photoDialog.getByTestId('catalog-photo-delete').click()
    await expect(photoDialog.getByText('Foto produk dihapus.')).toBeVisible({ timeout: 15_000 })
    await expect(photoDialog.getByText('Belum ada foto; placeholder akan ditampilkan.')).toBeVisible()
    await expect(photoDialog.getByTestId('product-photo-placeholder').first()).toBeVisible()
    await shot(page, '04-catalog-photo-delete.png')
    await photoDialog.getByRole('button', { name: 'Tutup', exact: true }).click()
    await expect(photoDialog).toHaveCount(0)

    // 3. Login kasir (logout owner dulu).
    const confirmLogout = await openLogout(page)
    await confirmLogout.click()
    await expect(page).toHaveURL(/\/login$/)
    await login(page, 'kasir')

    // 4. Buka shift + pemeriksaan stok fisik (semua holder independent).
    await page.goto('/inventory/open')
    await expect(page.getByRole('heading', { name: 'Buka Shift', exact: true })).toBeVisible()
    await page.getByTestId('open-incoming').fill('0')
    const openHolders = (await control('db-query', {
      sql: "select id from catalog where branch_id='PLAJU' and is_active=1 and stock_mode='independent' order by id",
    })) as unknown[][]
    for (const [rawId] of openHolders) {
      const id = Number(rawId)
      const field = id === 5 ? page.getByTestId('open-physical') : page.getByTestId(`open-physical-${id}`)
      await expect(field).toBeVisible()
      await field.fill(id === 5 ? '136' : '0')
    }
    await page.getByTestId('open-float').fill('150000')
    await page.getByRole('button', { name: 'Buka Shift', exact: true }).click()
    await expect(page.getByText('Shift berhasil dibuka')).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Shift Aktif' })).toBeVisible()
    await shot(page, '05-open-shift.png')

    // 5. Penerimaan kiriman multi-item.
    await page.goto('/inventory/delivery')
    await expect(page.getByRole('heading', { name: 'Terima Kiriman Stok', exact: true })).toBeVisible()
    const refInput = page.getByTestId('delivery-ref')
    await expect(refInput).toHaveValue(/^KRM-\d{8}-\d{2,}$/)
    const deliveryRef = await refInput.inputValue()
    await page.getByTestId('delivery-catalog-0').selectOption({ label: `${productName} (pcs)` })
    await page.getByTestId('delivery-qty-0').fill('24')
    await page.getByRole('button', { name: /Tambah baris produk/ }).click()
    await page.getByTestId('delivery-catalog-1').selectOption('5')
    await page.getByTestId('delivery-qty-1').fill('40')
    await page.getByTestId('delivery-source').fill('Supplier Live Acceptance')
    await page.getByTestId('delivery-note').fill('uji live acceptance multi-item')
    await page.getByRole('button', { name: 'Terima Kiriman', exact: true }).click()
    await expect(page.getByText('Kiriman diterima')).toBeVisible()
    await shot(page, '06-delivery-multi-item.png')

    // 6. Riwayat kiriman: buka Detail (modal popup).
    await page.goto('/inventory/history')
    await expect(page.getByRole('heading', { name: 'Riwayat Kiriman', exact: true })).toBeVisible()
    const deliveryRow = page.getByRole('row', { name: new RegExp(deliveryRef) })
    await expect(deliveryRow).toBeVisible()
    await deliveryRow.getByRole('button', { name: 'Detail', exact: true }).click()
    const deliveryModal = page.getByRole('dialog', { name: 'Detail Kiriman' })
    await expect(deliveryModal).toBeVisible()
    await expect(deliveryModal.getByTestId('delivery-detail-ref')).toHaveText(deliveryRef)
    await expect(deliveryModal.getByText(productName)).toBeVisible()
    await expect(deliveryModal.getByText(/Stok Gabungan Dimsum/)).toBeVisible()
    await shot(page, '07-delivery-detail-modal.png')

    // 7. Tutup modal via Escape; posisi tabel/filter/pagination tetap.
    const scrollBefore = await page.evaluate(() => window.scrollY)
    await page.keyboard.press('Escape')
    await expect(deliveryModal).toHaveCount(0)
    await expect(deliveryRow).toBeVisible()
    await expect(page.getByText(/Halaman 1 dari/)).toBeVisible()
    expect(await page.evaluate(() => window.scrollY)).toBe(scrollBefore)
    await shot(page, '08-delivery-modal-closed-table-preserved.png')

    // 8. Transaksi tunai dengan kembalian.
    await page.goto('/pos')
    await expect(page.getByRole('heading', { name: 'Katalog produk' })).toBeVisible()
    await page.getByRole('button', { name: /Dimsum Mentai Keju/ }).click()
    await page.getByLabel('Uang diterima').fill('100000')
    let saleResponse = page.waitForResponse((r) => new URL(r.url()).pathname === '/api/sale' && r.request().method() === 'POST')
    await page.getByRole('button', { name: /Bayar & simpan/ }).click()
    let saleBody = (await (await saleResponse).json()) as { ok: boolean; sale: { id: string } }
    expect(saleBody.ok).toBe(true)
    const cashSaleId = saleBody.sale.id
    await expect(page.getByRole('heading', { name: 'Struk Digital' })).toBeVisible()
    await expect(page.getByText(/Rp75\.000/).first()).toBeVisible()
    await shot(page, '09-pos-cash-change.png')
    await page.keyboard.press('Escape')
    await expect(page.getByRole('heading', { name: 'Struk Digital' })).toHaveCount(0)

    // 9a. Transaksi QRIS.
    await page.getByRole('button', { name: /Dimsum Mentai Keju/ }).click()
    await page.getByRole('button', { name: 'QRIS', exact: true }).click()
    await page.getByRole('checkbox').check()
    saleResponse = page.waitForResponse((r) => new URL(r.url()).pathname === '/api/sale' && r.request().method() === 'POST')
    await page.getByRole('button', { name: /Bayar & simpan/ }).click()
    saleBody = (await (await saleResponse).json()) as { ok: boolean; sale: { id: string } }
    expect(saleBody.ok).toBe(true)
    const qrisSaleId = saleBody.sale.id
    await expect(page.getByRole('heading', { name: 'Struk Digital' })).toBeVisible()
    await shot(page, '10-pos-qris.png')
    await page.keyboard.press('Escape')
    await expect(page.getByRole('heading', { name: 'Struk Digital' })).toHaveCount(0)

    // 9b. Upload bukti QRIS dari riwayat transaksi.
    await page.goto('/history')
    const qrisRow = page.getByRole('row', { name: new RegExp(qrisSaleId) })
    await expect(qrisRow).toBeVisible()
    await qrisRow.getByRole('button', { name: 'Detail', exact: true }).click()
    await expect(page.getByRole('heading', { name: 'Detail Transaksi' })).toBeVisible()
    await page.locator('input[type="file"]').setInputFiles({ name: 'bukti-qris-live.jpg', mimeType: 'image/jpeg', buffer: jpeg })
    await page.getByRole('button', { name: 'Upload', exact: true }).click()
    await expect(page.getByText(/Bukti tersimpan:/)).toBeVisible()
    await expect(page.getByText(/menunggu/i).first()).toBeVisible()
    await shot(page, '11-qris-proof-upload.png')

    // 10. Transaksi kombinasi.
    await page.goto('/pos')
    await expect(page.getByRole('heading', { name: 'Katalog produk' })).toBeVisible()
    await page.getByRole('button', { name: /Dimsum Mentai Keju/ }).click()
    await page.getByRole('button', { name: 'Kombinasi', exact: true }).click()
    await page.getByLabel('Nominal QRIS kombinasi').fill('10000')
    await page.getByLabel('Uang tunai kombinasi').fill('15000')
    await page.getByRole('checkbox').check()
    saleResponse = page.waitForResponse((r) => new URL(r.url()).pathname === '/api/sale' && r.request().method() === 'POST')
    await page.getByRole('button', { name: /Bayar & simpan/ }).click()
    saleBody = (await (await saleResponse).json()) as { ok: boolean; sale: { id: string } }
    expect(saleBody.ok).toBe(true)
    const comboId = saleBody.sale.id
    await expect(page.getByRole('heading', { name: 'Struk Digital' })).toBeVisible()
    await shot(page, '12-pos-combination.png')
    await page.keyboard.press('Escape')
    await expect(page.getByRole('heading', { name: 'Struk Digital' })).toHaveCount(0)

    // 11. Verifikasi riwayat transaksi.
    await page.goto('/history')
    for (const [id, method] of [[cashSaleId, 'Tunai'], [qrisSaleId, 'QRIS'], [comboId, 'Kombinasi']] as const) {
      const row = page.getByRole('row', { name: new RegExp(id) })
      await expect(row).toBeVisible()
      await expect(row).toContainText(method)
    }
    await shot(page, '13-history-verification.png')

    // 12. Tutup shift tanpa selisih: alasan tidak wajib.
    await page.goto('/inventory/close')
    await expect(page.getByRole('heading', { name: 'Pratinjau Penutupan' })).toBeVisible()
    const holders = (await control('db-query', {
      sql: "select id from catalog where branch_id='PLAJU' and is_active=1 and stock_mode='independent' order by id",
    })) as unknown[][]
    for (const [rawId] of holders) {
      const id = Number(rawId)
      const balance = await dbStock(control, id)
      const field = id === 5 ? page.getByTestId('close-physical') : page.getByTestId(`close-physical-${id}`)
      await expect(field).toBeVisible()
      await field.fill(balance)
    }
    await page.getByTestId('close-expenses').fill('0')
    await page.getByRole('button', { name: 'Perbarui Pratinjau' }).click()
    await page.getByTestId('close-deposit').fill('190000')
    await expect(page.getByTestId('close-reason')).toHaveCount(0)
    await shot(page, '14-close-without-difference-no-reason.png')
    await page.getByRole('button', { name: 'Tutup Shift', exact: true }).click()
    await expect(page.getByTestId('confirm-close-dialog')).toBeVisible()
    await page.getByRole('button', { name: 'Confirm', exact: true }).click()
    await expect(page.getByText(/Shift ditutup/)).toBeVisible()
    await expect(page.getByText(/selisih kas Rp0/)).toBeVisible()
    await expect(page.getByText(/Selisih stok 0/)).toBeVisible()
    await shot(page, '15-close-without-difference-success.png')
  })
})

test.describe('LIVE-02 tutup dengan selisih dan approval owner', () => {
  test.use({ shift: 'kasir' })

  test('alasan wajib saat selisih, whitespace ditolak, opsi unknown tersedia, owner approve discrepancy', async ({ page }) => {
    test.setTimeout(300_000)
    await login(page, 'kasir')
    await page.goto('/inventory/close')
    await expect(page.getByRole('heading', { name: 'Pratinjau Penutupan' })).toBeVisible()
    await page.getByTestId('close-physical').fill('133')
    await page.getByTestId('close-expenses').fill('0')
    await page.getByRole('button', { name: 'Perbarui Pratinjau' }).click()
    await page.getByTestId('close-deposit').fill('165000')
    await expect(page.getByTestId('close-reason')).toBeVisible()
    await page.getByTestId('close-reason').fill('   ')
    await page.getByRole('button', { name: 'Tutup Shift', exact: true }).click()
    await expect(page.getByText('Alasan wajib diisi bila ada selisih stok atau kas.')).toBeVisible()
    await expect(page.getByTestId('confirm-close-dialog')).toHaveCount(0)
    await shot(page, '16-close-difference-empty-reason-rejected.png')

    await page.getByTestId('close-reason-unknown').click()
    const unknownReason = 'Penyebab belum diketahui; perlu pemeriksaan Owner'
    await expect(page.getByTestId('close-reason')).toHaveValue(unknownReason)
    await shot(page, '17-close-difference-unknown-reason.png')
    await page.getByRole('button', { name: 'Tutup Shift', exact: true }).click()
    await expect(page.getByTestId('confirm-close-dialog')).toBeVisible()
    await page.getByRole('button', { name: 'Confirm', exact: true }).click()
    await expect(page.getByText(/Shift ditutup/)).toBeVisible()
    await expect(page.getByText(/Selisih stok:.*#5.*-3/)).toBeVisible()
    await expect(page.getByText(/discrepancy pending/)).toBeVisible()
    await expect(page.getByText(/stok sistem tidak diubah/)).toBeVisible()
    await shot(page, '18-close-difference-success.png')

    // 14. Owner memeriksa dan menyetujui discrepancy.
    const confirm = await openLogout(page)
    await confirm.click()
    await expect(page).toHaveURL(/\/login$/)
    await login(page, 'owner')
    await page.goto('/owner/inventory')
    await expect(page.getByRole('heading', { name: 'Inventori & Mutasi Stok' })).toBeVisible()
    const pendingRow = page.getByRole('row', { name: /-3/ }).filter({ hasText: 'Menunggu' })
    await expect(pendingRow).toHaveCount(1)
    await pendingRow.getByRole('button', { name: 'Approve', exact: true }).click()
    const dialog = page.getByRole('dialog', { name: 'Detail selisih stok' })
    await expect(dialog).toBeVisible()
    await dialog.locator('textarea').fill('Disetujui lewat live acceptance')
    await dialog.getByRole('button', { name: 'Setujui & sesuaikan stok' }).click()
    await expect(page.getByText(/Selisih disetujui/)).toBeVisible()
    const approvedRow = page.getByRole('row', { name: /Stok Gabungan Dimsum/ }).filter({ hasText: 'Disetujui' })
    await expect(approvedRow).toHaveCount(1)
    await expect(approvedRow).toContainText('133')
    await shot(page, '19-owner-approved-discrepancy.png')
  })
})

test.describe('LIVE-03 koreksi/refund, laporan, PDF, QRIS, backup/restore, mobile', () => {
  test.use({ shift: 'kasir' })

  test('koreksi refund long reason, laporan harian/bulanan, PDF, QRIS reconciliation, backup restore, mobile', async ({ page, control }) => {
    test.setTimeout(300_000)
    await login(page, 'owner')
    const day = todayWib()
    const month = monthWib()
    const longReason = 'Retur pelanggan live acceptance: ' + 'x'.repeat(240) + ' selesai'

    // 15. Koreksi transaksi dan refund dengan alasan panjang.
    await page.goto('/owner/corrections')
    await expect(page.getByRole('heading', { name: 'Koreksi, Retur & Refund' })).toBeVisible()
    await page.getByLabel(/ID transaksi penjualan/i).fill('VIS-042')
    await expect(page.getByLabel('Produk item 1')).toBeEnabled()
    await page.getByLabel('Produk item 1').selectOption('0')
    await page.getByLabel(/Alasan \(wajib\)/i).fill(longReason)
    const correctionRow = page.locator('form tbody tr').first()
    await correctionRow.locator('input').nth(0).fill('1')
    await correctionRow.locator('select').nth(1).selectOption('Tunai')
    await correctionRow.locator('input').nth(1).fill('5000')
    await page.getByLabel(/operation_id/i).fill(`op-live-refund-${Date.now()}`)
    await page.getByRole('button', { name: 'Simpan koreksi', exact: true }).click()
    await page.waitForTimeout(1200)
    await shot(page, '20-owner-correction-refund-result.png')
    await expect(page.getByText(/Koreksi berhasil disimpan/)).toBeVisible({ timeout: 15_000 })
    await expect(page.getByRole('row', { name: /Sale #VIS-042/ })).toHaveCount(1)
    await expect(page.getByRole('row', { name: /Sale #VIS-042/ })).toContainText('Tunai · Rp5.000')
    const dbCorrection = (await control('db-query', {
      sql: "select refund_method,refund_amount from correction where reference_id='VIS-042' order by id desc limit 1",
    })) as unknown[][]
    expect(Number(dbCorrection[0]?.[1] ?? 0)).toBe(5000)
    await shot(page, '20-owner-correction-refund-long-reason.png')

    const fetchReport = async (filters: Record<string, unknown>) => page.evaluate(async (body) => {
      const csrfRes = await fetch('/api/csrf-token', { credentials: 'same-origin' })
      const csrf = (await csrfRes.json()) as { csrf_token: string }
      const res = await fetch('/api/report', {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf.csrf_token },
        body: JSON.stringify({ ...body, format: 'f6' }),
      })
      return { status: res.status, body: await res.json() } as { status: number; body: { ok: boolean; report: Record<string, any> } }
    }, filters)
    const assertConsistentReport = (report: Record<string, any>) => {
      expect(report.gross_sales).toBe(40000)
      expect(report.tunai).toBe(15000)
      expect(report.qr).toBe(25000)
      expect(report.refund_total).toBe(5000)
      expect(report.net_sales).toBe(35000)
      expect(report.transaction_count).toBe(1)
      expect(report.charts.gross_vs_net).toEqual({ gross: 40000, net: 35000 })
      expect(report.charts.payment_composition).toEqual({ tunai: 15000, qr: 25000, total: 40000 })
      const timeline = report.charts.timeline as Array<Record<string, number>>
      expect(report.charts.granularity).toBe('hour')
      expect(timeline.reduce((sum, p) => sum + p.gross, 0)).toBe(40000)
      expect(timeline.reduce((sum, p) => sum + p.refund, 0)).toBe(5000)
      expect(timeline.reduce((sum, p) => sum + p.net, 0)).toBe(35000)
      expect(timeline.reduce((sum, p) => sum + p.transactions, 0)).toBe(1)
      for (const point of timeline) {
        expect(Number.isInteger(point.transactions)).toBe(true)
      }
    }

    // 16. Laporan harian dan bulanan dengan grafik.
    await page.goto('/owner/reports')
    await expect(page.getByRole('heading', { name: 'Laporan Keuangan', exact: true })).toBeVisible()
    const dateInput = page.getByLabel('Tanggal (WIB)')
    const periodInput = page.getByLabel('Periode', { exact: true })
    const shiftInput = page.getByLabel('Shift', { exact: true })
    await dateInput.fill(day)
    await page.getByRole('button', { name: 'Muat laporan', exact: true }).click()
    await expect(page.getByTestId('report-charts')).toBeVisible()
    await expect(page.getByTestId('report-chart-card')).toHaveCount(5)
    await expect(page.getByText(longReason).first()).toBeVisible()
    await expect(page.getByText('Rp40.000').first()).toBeVisible()
    await expect(page.getByText('Rp5.000').first()).toBeVisible()
    await expect(page.getByText('Rp35.000').first()).toBeVisible()
    let reportRes = await fetchReport({ date: day })
    expect(reportRes.status).toBe(200)
    assertConsistentReport(reportRes.body.report)
    await shot(page, '21-report-daily-charts.png')

    // Filter shift harus memakai angka yang sama.
    await shiftInput.fill('42')
    await page.getByRole('button', { name: 'Muat laporan', exact: true }).click()
    await expect(page.getByTestId('report-charts')).toBeVisible()
    reportRes = await fetchReport({ date: day, shift_id: 42 })
    expect(reportRes.status).toBe(200)
    assertConsistentReport(reportRes.body.report)
    await shot(page, '22-report-daily-shift-filter.png')
    await shiftInput.fill('')

    await periodInput.fill(month)
    await page.getByRole('button', { name: 'Muat laporan', exact: true }).click()
    await expect(page.getByTestId('report-charts')).toBeVisible()
    await expect(page.getByTestId('report-chart-card')).toHaveCount(5)
    await expect(page.getByText(longReason).first()).toBeVisible()
    reportRes = await fetchReport({ period: month })
    expect(reportRes.status).toBe(200)
    expect(reportRes.body.report.gross_sales).toBe(40000)
    expect(reportRes.body.report.refund_total).toBe(5000)
    expect(reportRes.body.report.net_sales).toBe(35000)
    expect(reportRes.body.report.charts.granularity).toBe('day')
    await shot(page, '23-report-monthly-charts.png')

    // 17. Unduh PDF dengan refund dan alasan panjang.
    await dateInput.fill(day)
    await page.getByRole('button', { name: 'Muat laporan', exact: true }).click()
    await expect(page.getByText(longReason).first()).toBeVisible()
    const [download] = await Promise.all([
      page.waitForEvent('download'),
      page.getByTestId('report-export-pdf').click(),
    ])
    const pdfPath = path.join(EVIDENCE, 'report-refund-long-reason.pdf')
    await download.saveAs(pdfPath)
    const pdfBytes = fs.readFileSync(pdfPath)
    expect(pdfBytes.subarray(0, 4).toString()).toBe('%PDF')
    expect(pdfBytes.length).toBeGreaterThan(2000)

    // 18. Buka PDF pada tab viewer browser (best-effort; tetap simpan bukti PDF).
    const viewer = await page.context().newPage()
    try {
      await viewer.goto(pathToFileURL(pdfPath).href, { waitUntil: 'commit', timeout: 15_000 })
      await viewer.waitForTimeout(2500)
      await viewer.screenshot({ path: path.join(EVIDENCE, '24-pdf-viewer.png') }).catch(() => {})
    } catch {
      // Viewer internal Chromium dapat mengunduh alih-alih merender; PDF tetap tersimpan.
    } finally {
      await viewer.close()
    }

    // 19. Rekonsiliasi QRIS.
    await page.goto('/owner/qris-reconciliation')
    await expect(page.getByRole('heading', { name: /QRIS/i }).first()).toBeVisible()
    await page.getByLabel(/Nominal merchant QRIS/).fill('25000')
    await page.getByRole('button', { name: /Simpan & hitung selisih/ }).click()
    await expect(page.getByText(/selisih Rp0/)).toBeVisible()
    await expect(page.getByText('Sesuai').first()).toBeVisible()
    await shot(page, '25-qris-reconciliation.png')

    // 20. Backup, verify, dan restore terisolasi.
    await page.goto('/owner/backup')
    await expect(page.getByRole('heading', { name: 'Backup & Recovery' })).toBeVisible()
    await page.getByRole('button', { name: 'Buat backup', exact: true }).click()
    await expect(page.getByText('Backup dibuat dan diverifikasi.')).toBeVisible({ timeout: 15_000 })
    await page.getByRole('button', { name: 'Verifikasi', exact: true }).first().click()
    await expect(page.getByText('Backup berhasil diverifikasi.')).toBeVisible({ timeout: 15_000 })
    await page.getByRole('button', { name: 'Pilih', exact: true }).first().click()
    const backupPath = await page.getByLabel(/^Path backup/).inputValue()
    expect(backupPath).not.toBe('')
    const restoreTarget = path.join(path.dirname(backupPath), `restore-live-${Date.now()}.sqlite`)
    await page.getByLabel(/^Path target/).fill(restoreTarget)
    await page.getByRole('button', { name: 'Restore & smoke test' }).click()
    await expect(page.getByText('Restore selesai dan smoke test lulus.')).toBeVisible({ timeout: 20_000 })
    await shot(page, '26-backup-verify-restore-isolated.png')

    // 21. Pengujian tampilan mobile (390 dan 320).
    await page.setViewportSize({ width: 390, height: 844 })
    await page.goto('/owner/reports')
    await expect(page.getByTestId('report-charts')).toBeVisible()
    await expectNoOverflow(page, 'reports 390')
    await shot(page, '27-mobile-reports-390.png')
    await page.goto('/owner/dashboard')
    await expect(page.getByRole('heading', { name: /Selamat datang/i })).toBeVisible()
    await expectNoOverflow(page, 'dashboard 390')
    await shot(page, '28-mobile-dashboard-390.png')
    const menu = page.getByRole('button', { name: /Buka menu navigasi/i }).first()
    if (await menu.isVisible()) {
      await menu.click()
      await expect(page.getByRole('dialog', { name: /menu navigasi/i })).toBeVisible()
      await shot(page, '29-mobile-drawer-390.png')
    }
    await page.setViewportSize({ width: 320, height: 640 })
    await page.goto('/owner/reports')
    await expect(page.getByTestId('report-charts')).toBeVisible()
    await expectNoOverflow(page, 'reports 320')
    await shot(page, '30-mobile-reports-320.png')
    await page.goto('/owner/dashboard')
    await expect(page.getByRole('heading', { name: /Selamat datang/i })).toBeVisible()
    await expectNoOverflow(page, 'dashboard 320')
    await shot(page, '31-mobile-dashboard-320.png')
  })
})
