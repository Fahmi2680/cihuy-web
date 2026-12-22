// F3-UAT: koreksi manual UAT (currency live, marker tunggal, recovery bukti, NT-01..04, screenshot).
import type { Page } from '@playwright/test'
import path from 'node:path'
import { mkdirSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { expect, login, test } from './support'

const OUT_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../../../.local/playwright/screenshots/f3-manual-uat/corrections')
mkdirSync(OUT_DIR, { recursive: true })

async function snap(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready.then(() => true))
  await page.screenshot({ path: path.join(OUT_DIR, `${name}.png`), fullPage: true })
}

async function assertNoHorizontalOverflow(page: Page) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  expect(overflow, `overflow horizontal ${overflow}px`).toBeLessThanOrEqual(1)
}

test.describe('F3-UAT-01 currency nyata: open shift', () => {
  test.use({ shift: 'none' })
  test('mengetik langsung memformat, caret terjaga, paste valid diterima dan desimal ditolak', async ({ page }) => {
    await login(page, 'kasir')
    await page.goto('/inventory/open')
    const field = page.getByTestId('open-float')
    await expect(field).toBeVisible()
    const wrapper = field.locator('xpath=ancestor::div[contains(@class,"relative")][1]')
    await expect(wrapper.getByText('Rp', { exact: true })).toBeVisible()
    await expect(field).not.toHaveValue(/Rp/)

    await field.click()
    await page.keyboard.type('5')
    await expect(field).toHaveValue('5')
    await page.keyboard.type('000')
    await expect(field).toHaveValue('5.000')
    await page.keyboard.type('0')
    await expect(field).toHaveValue('50.000')
    expect(await field.evaluate((el: HTMLInputElement) => el.validity.valid)).toBe(true)

    await page.keyboard.press('ArrowLeft')
    await page.keyboard.type('9')
    await expect(field).toHaveValue('500.090')
    await page.keyboard.press('Backspace')
    await expect(field).toHaveValue('50.000')

    await page.keyboard.press('Control+a')
    await page.keyboard.type('500000')
    await expect(field).toHaveValue('500.000')

    await page.keyboard.press('Control+a')
    await page.keyboard.insertText('Rp12.500')
    await expect(field).toHaveValue('12.500')
    expect(await field.evaluate((el: HTMLInputElement) => el.validity.valid)).toBe(true)

    await page.keyboard.press('Control+a')
    await page.keyboard.insertText('12.34')
    await expect(field).toHaveValue('12.34')
    await expect(field).toHaveAttribute('aria-invalid', 'true')
    expect(await field.evaluate((el: HTMLInputElement) => el.validity.valid)).toBe(false)

    await page.keyboard.press('Control+a')
    await page.keyboard.press('Backspace')
    await expect(field).toHaveValue('')
    await page.keyboard.type('0')
    await expect(field).toHaveValue('0')
    await snap(page, 'open-shift-currency-1440x900')
  })
})

test.describe('F3-UAT-01 currency nyata: close shift', () => {
  test.use({ shift: 'kasir' })
  test('pengeluaran dan setoran memformat langsung tanpa error palsu', async ({ page }) => {
    await login(page, 'kasir')
    await page.goto('/inventory/close')
    const expenses = page.getByTestId('close-expenses')
    const deposit = page.getByTestId('close-deposit')
    await expenses.click()
    await page.keyboard.type('5000')
    await expect(expenses).toHaveValue('5.000')
    await deposit.click()
    await page.keyboard.type('90000')
    await expect(deposit).toHaveValue('90.000')
    expect(await expenses.evaluate((el: HTMLInputElement) => el.validity.valid)).toBe(true)
    expect(await deposit.evaluate((el: HTMLInputElement) => el.validity.valid)).toBe(true)
    await snap(page, 'close-shift-currency-1440x900')
  })
})

test.describe('F3-UAT-02 marker wajib tunggal', () => {
  test.use({ shift: 'none' })
  test('form buka shift: tepat satu asterisk per label wajib, tanpa label yatim', async ({ page }) => {
    await login(page, 'kasir')
    await page.goto('/inventory/open')
    for (const label of ['Slot shift*', 'Kiriman masuk (pcs)*', 'Stok fisik Stok Gabungan Dimsum (buah)*', 'Kas pembuka (Rp)*']) {
      await expect(page.locator('main').getByText(label, { exact: true })).toBeVisible()
    }
    const mainText = await page.locator('main').innerText()
    expect(mainText.match(/\*/g)).toHaveLength(4)
    const orphans = await page.evaluate(() => Array.from(document.querySelectorAll('main *')).filter((e) => { const t = (e.textContent ?? '').trim(); const label = e.closest('label'); return t === '*' && (!label || (label.textContent ?? '').trim() === '*') }).length)
    expect(orphans).toBe(0)
    expect(await page.getByTestId('open-float').evaluate((el: HTMLInputElement) => el.required)).toBe(true)
  })
})

test.describe('F3-UAT-02 marker wajib tunggal katalog', () => {
  test.use({ shift: 'owner' })
  test('form katalog dan komposisi: tepat satu asterisk per label wajib', async ({ page }) => {
    await login(page, 'owner')
    await page.goto('/owner/catalog')
    await expect(page.getByRole('heading', { name: 'Manajemen Katalog', exact: true })).toBeVisible()
    for (const label of ['Nama produk*', 'Harga (Rp)*', 'Unit*', 'Kategori*', 'Paket*', 'Komponen*', 'Jumlah (pcs)*']) {
      await expect(page.locator('main').getByText(label, { exact: true })).toBeVisible()
    }
    const mainText = await page.locator('main').innerText()
    expect(mainText.match(/\*/g)?.filter((c) => c === '*')).toHaveLength(7)
    const orphans = await page.evaluate(() => Array.from(document.querySelectorAll('main *')).filter((e) => { const t = (e.textContent ?? '').trim(); const label = e.closest('label'); return t === '*' && (!label || (label.textContent ?? '').trim() === '*') }).length)
    expect(orphans).toBe(0)
  })
})

test.describe('R03 residual: delivery not_recorded', () => {
  test.use({ shift: 'kasir' })
  test('reload tetap terkunci; kirim ulang tuple asli eksplisit mencatat tepat satu gerakan', async ({ page }) => {
    await login(page, 'kasir')
    await page.goto('/inventory/delivery')
    let attempts = 0
    await page.route('**/api/delivery', async (route) => {
      const raw = route.request().postData() ?? ''
      const body = raw ? JSON.parse(raw) as Record<string, unknown> : {}
      if (body.action === 'status') { await route.continue(); return }
      attempts += 1
      if (attempts === 1) { await route.abort('failed'); return }
      await route.continue()
    })
    await expect(page.getByTestId('delivery-ref')).toHaveValue(/^KRM-\d{8}-\d{2,}$/)
    const refUat = await page.getByTestId('delivery-ref').inputValue()
    await page.getByTestId('delivery-catalog-0').selectOption('5'); await page.getByTestId('delivery-qty-0').fill('25')
    await page.getByRole('button', { name: 'Terima Kiriman', exact: true }).click()
    await expect(page.getByText('Hasil kiriman belum pasti')).toBeVisible()

    await page.reload()
    await expect(page.getByText('Hasil kiriman belum pasti')).toBeVisible()
    await expect(page.getByTestId('delivery-ref')).toBeDisabled()
    await expect(page.getByTestId('delivery-ref')).toHaveValue(refUat)

    await page.getByRole('button', { name: 'Periksa status kiriman asli' }).click()
    await expect(page.getByText(/Belum tercatat menurut status server/)).toBeVisible()
    await expect(page.getByRole('button', { name: 'Selesai — kiriman asli tercatat' })).toHaveCount(0)
    await expect(page.getByRole('button', { name: 'Selesai — kirim ulang tuple asli' })).toBeDisabled()
    await page.getByLabel('Belum tercatat di server').check()
    await page.getByLabel(/Saya sudah memeriksa bukti/).check()
    await expect(page.getByRole('button', { name: 'Selesai — kirim ulang tuple asli' })).toBeEnabled()
    await page.getByRole('button', { name: 'Selesai — kirim ulang tuple asli' }).click()
    await expect(page.getByText(/Tuple kiriman asli terkirim ulang tepat satu kali/)).toBeVisible()
    await expect(page.getByText(new RegExp(`25 pcs · e2e\\.kasir · ref ${refUat}`))).toHaveCount(1)
    expect(attempts).toBe(2)
    await expect(page.getByTestId('delivery-ref')).toBeEnabled()
  })
})

test.describe('R03 residual: tanpa bukti tidak dapat menyelesaikan', () => {
  test.use({ shift: 'none' })
  test('pilihan dan atestasi sebelum bukti tetap disabled; bukti gagal juga disabled', async ({ page }) => {
    await login(page, 'kasir')
    await page.goto('/inventory/open')
    await page.route('**/api/open', async (route) => { await route.abort('failed') })
    await page.getByTestId('open-physical').fill('88')
    await page.getByTestId('open-float').fill('75000')
    await page.getByRole('button', { name: 'Buka Shift', exact: true }).click()
    await expect(page.getByText('Hasil pembukaan shift belum pasti')).toBeVisible()

    const complete = page.getByRole('button', { name: /Selesai — mulai dari formulir kosong/ })
    await page.getByLabel(/Sudah tercatat di server/).check()
    await page.getByLabel(/Saya sudah memeriksa bukti/).check()
    await expect(complete).toBeDisabled()

    await page.route('**/api/state', async (route) => { await route.abort('failed') })
    await page.getByRole('button', { name: 'Periksa bukti pembukaan' }).click()
    await expect(page.getByText(/Pemeriksaan bukti gagal/)).toBeVisible()
    await expect(complete).toBeDisabled()
    await snap(page, 'recovery-evidence-failed-1440x900')

    await page.unroute('**/api/state')
    await page.reload()
    await expect(page.getByText('Hasil pembukaan shift belum pasti')).toBeVisible()
    await expect(page.getByRole('button', { name: /Selesai — mulai dari formulir kosong/ })).toBeDisabled()
    await expect(page.getByTestId('open-physical')).toHaveValue('88')
    await expect(page.getByTestId('open-physical')).toBeDisabled()
  })
})

const longKasir = 'uji.kAsIrPenanggungJawabOperasionalCabangPlajuTanpaSpasiUntukUjiPanjangSekali'
test.describe('UAT-NT-01 nama akun panjang', () => {
  test.use({ shift: 'kasir', users: { kasir: longKasir, owner: 'e2e.owner' } })
  test('tidak overflow pada lima lebar; hamburger dan logout pendek terjangkau', async ({ page }) => {
    await login(page, 'kasir', longKasir)
    await expect(page.getByRole('heading', { level: 1, name: `Selamat datang, ${longKasir}!`, exact: true })).toBeVisible()
    for (const [width, height] of [[1440, 900], [1024, 600], [768, 1024], [390, 844], [320, 640]] as const) {
      await page.setViewportSize({ width, height })
      await page.reload()
      await expect(page.getByRole('heading', { level: 1, name: `Selamat datang, ${longKasir}!`, exact: true })).toBeVisible()
      await assertNoHorizontalOverflow(page)
      await snap(page, `long-account-${width}x${height}`)
      if (width < 1024) {
        await page.getByRole('button', { name: 'Buka menu navigasi', exact: true }).click()
        await expect(page.getByRole('dialog', { name: 'Menu navigasi', exact: true })).toBeVisible()
        await page.getByRole('dialog', { name: 'Menu navigasi', exact: true }).getByRole('button', { name: 'Tutup menu', exact: true }).click()
        await expect(page.getByRole('dialog', { name: 'Menu navigasi', exact: true })).toHaveCount(0)
      } else {
        await expect(page.locator('#app-sidebar').getByRole('button', { name: 'Keluar', exact: true })).toBeVisible()
      }
    }
  })
})

test.describe('F3-UAT-04 komposisi responsif dan screenshot', () => {
  test.use({ shift: 'owner' })
  test('nama paket panjang tidak overflow; daftar memakai nama nyata pada lima lebar', async ({ page }) => {
    await login(page, 'owner')
    await page.goto('/owner/catalog')
    const longName = 'Paket Dimsum Mentai Keju Mozarella Pedas Level Satu Sangat Panjang Sekali Untuk Uji Tata Letak'
    await page.getByTestId('catalog-name').fill(longName)
    await page.getByTestId('catalog-price').click()
    await page.keyboard.type('30000')
    await expect(page.getByTestId('catalog-price')).toHaveValue('30.000')
    await page.getByTestId('catalog-type').selectOption('paket')
    await page.getByTestId('catalog-unit').fill('pcs')
    await page.getByTestId('catalog-category').selectOption({ label: 'Dimsum' })
    await page.getByRole('button', { name: 'Tambah Produk', exact: true }).click()
        // Paket tanpa mode/session baru biasanya dibuat nonaktif; tampilkan tab Semua
        // sebelum mencari baris, sesuai perilaku katalog yang sudah benar.
        await page.getByTestId('catalog-tab-semua').click()
        const addedRow = page.getByRole('row', { name: new RegExp(longName) })
        await expect(addedRow.getByRole('cell', { name: longName, exact: true })).toBeVisible()

    const packageSelect = page.getByRole('combobox', { name: 'Paket' })
    const componentSelect = page.getByRole('combobox', { name: 'Komponen' })
    await packageSelect.selectOption({ label: `${longName} (draft)` })
    const shared = componentSelect.locator('option').filter({ hasText: 'Stok Gabungan Dimsum' }).first()
    await componentSelect.selectOption(await shared.getAttribute('value') ?? '')
    await page.getByRole('button', { name: 'Tambah Komposisi', exact: true }).click()
    await expect(page.getByText(new RegExp(`${longName.replace(/[.*+?^${'{}'}()|[\\]\\\\]/g, '\\$&')} → Stok Gabungan Dimsum × 8 pcs`))).toBeVisible()

    for (const [width, height] of [[1440, 900], [1024, 600], [768, 1024], [390, 844], [320, 640]] as const) {
      await page.setViewportSize({ width, height })
      await page.goto('/owner/catalog')
      await expect(page.getByRole('heading', { name: 'Manajemen Katalog', exact: true })).toBeVisible()
      await assertNoHorizontalOverflow(page)
      const pkgBox = await page.getByRole('combobox', { name: 'Paket' }).boundingBox()
      const compBox = await page.getByRole('combobox', { name: 'Komponen' }).boundingBox()
      const btnBox = await page.getByRole('button', { name: 'Tambah Komposisi', exact: true }).boundingBox()
      expect(pkgBox).not.toBeNull(); expect(compBox).not.toBeNull(); expect(btnBox).not.toBeNull()
      expect(pkgBox!.x + pkgBox!.width).toBeLessThanOrEqual(width + 1)
      expect(compBox!.x + compBox!.width).toBeLessThanOrEqual(width + 1)
      expect(btnBox!.x + btnBox!.width).toBeLessThanOrEqual(width + 1)
      await snap(page, `catalog-composition-${width}x${height}`)
    }
  })
})
