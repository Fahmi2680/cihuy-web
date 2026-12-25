// @ts-nocheck
import { test, expect } from '@playwright/test'
import { writeFileSync } from 'fs'

const BASE = process.env.BASE || process.env.CIBUY_E2E_BASE || 'http://127.0.0.1:5173'
const ROLE = process.env.ROLE ?? 'kasir'
const USER = ROLE === 'owner' ? 'e2e.owner' : 'e2e.kasir'
const PASS = ROLE === 'owner' ? process.env.OWNER_PASS ?? 'OwnerPass!2026' : process.env.KASIR_PASS ?? 'KasirPass!2026'
const SCENARIO = process.env.SCENARIO ?? 'dashboard-own-pagi'
const VP = process.env.VP === '320' ? { width: 320, height: 700 } : process.env.VP === '390' ? { width: 390, height: 844 } : { width: 1440, height: 900 }
const OUT = process.env.OUT ?? 'C:/capstone/cihuy-web/.local/ux-remediation-p1/20261224-p1/png/after'

async function login(page: Page) {
  const csrf = await (await page.request.get(`${BASE}/api/csrf-token`, { headers: { Origin: BASE } })).json()
  const res = await page.request.post(`${BASE}/api/login`, {
    data: { user: USER, password: PASS },
    headers: { 'X-CSRF-Token': csrf.csrf_token, Origin: BASE },
  })
  expect(res.ok(), `login ${USER}: ${res.status()} ${await res.text()}`).toBeTruthy()
}

test('P1 evidence', async ({ page }) => {
  await page.setViewportSize(VP)
  await login(page)
  const path = SCENARIO.startsWith('drawer') ? '/transactions/1' : '/dashboard'
  await page.goto(`${BASE}${path}`)
  await page.waitForTimeout(1200)
  const text = (await page.locator('body').innerText()).replace(/\u00a0/g, ' ')
  console.log('BODY_START\n' + text.slice(0, 2500) + '\nBODY_END')
  const checks: Array<[string, boolean]> = []
  const check = (name: string, ok: boolean) => checks.push([name, ok])

  if (SCENARIO === 'dashboard-own-pagi') {
    check('2 transaksi', /2 transaksi/.test(text))
    check('shift Rp45.000', /Rp45\.000/.test(text))
    check('transaksi 25.000', /Rp25\.000/.test(text))
    check('transaksi 20.000', /Rp20\.000/.test(text))
    check('badge Shift Aktif', /Shift Aktif/.test(text))
  } else if (SCENARIO === 'dashboard-own-sore') {
    check('0 transaksi', /0 transaksi/.test(text))
    check('shift Rp0', /Rp0/.test(text))
    check('list kosong', /Belum ada transaksi pada shift ini/.test(text))
    check('tanpa transaksi Pagi', !/Rp25\.000/.test(text) && !/Rp20\.000/.test(text))
  } else if (SCENARIO === 'dashboard-other') {
    check('Operator Lain', /Operator Lain/.test(text))
    check('transaksi disembunyikan', /Transaksi tidak ditampilkan/.test(text))
    check('tanpa transaksi Pagi', !/Rp25\.000/.test(text) && !/Rp20\.000/.test(text))
  } else if (SCENARIO === 'dashboard-none') {
    check('Belum Ada Shift Aktif', /Belum Ada Shift Aktif/.test(text))
  } else if (SCENARIO === 'drawer') {
    await page.getByRole('button', { name: 'Buka menu navigasi' }).click()
    const dialog = page.getByRole('dialog')
    await dialog.waitFor({ state: 'visible', timeout: 5000 })
    check('drawer terbuka', await dialog.isVisible())
    check('Profil', await page.getByText(/Profil/).first().isVisible().catch(() => false))
    check('Ganti Kata Sandi', await page.getByText(/Ganti Kata Sandi/).first().isVisible().catch(() => false))
    check('Keluar', await page.getByText(/Keluar/).first().isVisible().catch(() => false))
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
    check('tanpa overflow', overflow <= 0, String(overflow))
    await dialog.evaluate((el) => { el.scrollTop = el.scrollHeight })
    await page.waitForTimeout(300)
    check('gulir Keluar', await page.getByText(/Keluar/).first().isVisible().catch(() => false))
    const close = dialog.getByRole('button', { name: /Tutup/i }).first()
    if (await close.count()) { await close.click(); await page.waitForTimeout(300) }
    check('tertutup close', await dialog.isHidden().catch(() => true))
    await page.getByRole('button', { name: 'Buka menu navigasi' }).click()
    await dialog.waitFor({ state: 'visible', timeout: 5000 })
    await page.keyboard.press('Escape')
    await page.waitForTimeout(300)
    check('tertutup Escape', await dialog.isHidden().catch(() => true))
    const focused = await page.evaluate(() => document.activeElement?.getAttribute('aria-label'))
    check('fokus kembali', focused === 'Buka menu navigasi', String(focused))
  }

  const name = `${SCENARIO}-${ROLE}-${VP.width}`.replace(/[^a-z0-9-]+/gi, '-')
  await page.screenshot({ path: `${OUT}/${name}.png`, fullPage: true })
  const resultPath = process.env.RESULT_JSON ?? `${OUT}/${name}.json`
  writeFileSync(resultPath, JSON.stringify({ ROLE, USER, SCENARIO, VP, checks }, null, 2))
  console.log(JSON.stringify({ name, passed: checks.filter((c) => c[1]).length, total: checks.length, checks }))
  expect(checks.filter((c) => !c[1]), JSON.stringify(checks)).toEqual([])
}, { timeout: 60_000 })