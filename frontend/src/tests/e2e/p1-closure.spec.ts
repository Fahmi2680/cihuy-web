import { test, expect } from '@playwright/test'
import { writeFileSync, existsSync, statSync, mkdirSync } from 'fs'

const BASE = process.env.BASE || 'http://127.0.0.1:5173'
const ROLE = process.env.ROLE ?? 'kasir'
const USER = ROLE === 'owner' ? 'e2e.owner' : 'e2e.kasir'
const PASS = ROLE === 'owner' ? process.env.OWNER_PASS ?? 'FinalOwner!2026' : process.env.KASIR_PASS ?? 'FinalKasir!2026'
const SCENARIO = process.env.SCENARIO ?? 'dashboard-own-sore'
const VP = process.env.VP === '320' ? { width: 320, height: 700 } : process.env.VP === '390' ? { width: 390, height: 844 } : { width: 1440, height: 900 }
const OUT = process.env.OUT ?? 'C:/capstone/cihuy-web/.local/ux-remediation-p1/final/after'
const SHOT_DIR = process.env.SHOT_DIR ?? 'C:/capstone/cihuy-web/.local/ux-p1/p1-final-closure/after/f03'
mkdirSync(SHOT_DIR, { recursive: true })

async function login(page) {
  const csrf = await (await page.request.get(`${BASE}/api/csrf-token`, { headers: { Origin: BASE } })).json()
  const res = await page.request.post(`${BASE}/api/login`, {
    data: { user: USER, password: PASS },
    headers: { 'X-CSRF-Token': csrf.csrf_token, Origin: BASE },
  })
  expect(res.ok(), `login ${USER}: ${res.status()} ${await res.text()}`).toBeTruthy()
}

test('P1 closure', async ({ page }) => {
  await page.setViewportSize(VP)
  await login(page)
  const path = SCENARIO.startsWith('drawer') ? `/transactions/${process.env.SALE_ID ?? '1'}` : '/dashboard'
  await page.goto(`${BASE}${path}`)
  await page.waitForTimeout(1200)
  const text = (await page.locator('body').innerText()).replace(/\u00a0/g, ' ')
  const checks = []
  const check = (name, ok, detail = '') => checks.push([name, !!ok, detail])

  if (SCENARIO === 'dashboard-own-sore') {
    check('shift Sore aktif', /Shift Sore/.test(text))
    check('0 transaksi', /0 transaksi/.test(text))
    check('Rp0', /Rp0/.test(text))
    check('daftar kosong', /Belum ada transaksi pada shift ini/.test(text))
    check('tanpa transaksi Pagi', !/Rp25\.000/.test(text) && !/Rp20\.000/.test(text))
  } else if (SCENARIO === 'dashboard-other') {
    check('badge Operator Lain', /Operator Lain/.test(text))
    check('transaksi tidak ditampilkan', /Transaksi tidak ditampilkan/.test(text))
    check('tanpa transaksi Pagi', !/Rp25\.000/.test(text) && !/Rp20\.000/.test(text))
  } else if (SCENARIO === 'drawer') {
    await page.getByRole('button', { name: 'Buka menu navigasi' }).click()
    const dialog = page.getByRole('dialog')
    await dialog.waitFor({ state: 'visible', timeout: 5000 })
    check('drawer terbuka', await dialog.isVisible())
    check('fokus masuk drawer', await page.evaluate(() => !!document.activeElement && document.querySelector('[role="dialog"]')?.contains(document.activeElement)).catch(() => false))
    const openName = `drawer-${ROLE}-${VP.width}`
    const openPath = `${SHOT_DIR}/${openName}-open.png`
    const openBuffer = await page.screenshot({ fullPage: false })
    writeFileSync(openPath, openBuffer)
    console.log('screenshot-open', openPath, openBuffer.length, 'exists', existsSync(openPath), existsSync(openPath) ? statSync(openPath).size : 0)
    const ganti = dialog.getByRole('button', { name: /Ganti Kata Sandi/i }).first()
    const keluar = dialog.getByRole('button', { name: /Keluar/i }).first()
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
    check('Ganti Kata Sandi', await ganti.isVisible().catch(() => false))
    check('Keluar', await keluar.isVisible().catch(() => false))
    check('tanpa overflow', overflow <= 0, String(overflow))
    check('Ganti Kata Sandi bisa diklik', await ganti.isEnabled().catch(() => false))
    check('Keluar bisa diklik', await keluar.isEnabled().catch(() => false))
    let scrolled = false
    let beforeMetrics: any = null
    try {
      beforeMetrics = await dialog.evaluate((el: HTMLElement) => ({ h: el.scrollHeight, c: el.clientHeight, t: el.scrollTop }), null, { timeout: 2000 }).catch(() => null)
      const scrollExpected = !!beforeMetrics && beforeMetrics.h > beforeMetrics.c
      console.log('scroll-before', JSON.stringify({ viewport: VP, ...beforeMetrics, scrollExpected }))
      if (scrollExpected) {
        await dialog.hover({ position: { x: 100, y: 100 } })
        await page.mouse.wheel(0, 1200)
        await page.waitForTimeout(400)
        const after = await dialog.evaluate((el: HTMLElement) => ({ h: el.scrollHeight, c: el.clientHeight, t: el.scrollTop }), null, { timeout: 2000 }).catch(() => null)
        scrolled = !!beforeMetrics && !!after && after.t > beforeMetrics.t
        console.log('scroll-after', JSON.stringify({ before: beforeMetrics, after }))
      } else {
        console.log('scroll-skipped', JSON.stringify({ viewport: VP, metrics: beforeMetrics, reason: 'no vertical overflow' }))
      }
    } catch { scrolled = false }
    await page.waitForTimeout(300).catch(() => {})
    const keluarVisible = await page.getByText(/Keluar/).first().isVisible().catch(() => false)
    check('gulir Keluar', !beforeMetrics || beforeMetrics.h <= beforeMetrics.c ? true : (scrolled && keluarVisible), JSON.stringify({ beforeMetrics, scrolled, keluarVisible }))
    const close = dialog.getByRole('button', { name: /Tutup/i }).first()
    if (await close.count()) { await close.click(); await page.waitForTimeout(300) }
    check('tertutup setelah close', await dialog.isHidden().catch(() => true))
    await page.getByRole('button', { name: 'Buka menu navigasi' }).click()
    await dialog.waitFor({ state: 'visible', timeout: 5000 })
    check('fokus masuk drawer (reopen)', await page.evaluate(() => !!document.activeElement && document.querySelector('[role="dialog"]')?.contains(document.activeElement)).catch(() => false))
    await page.keyboard.press('Escape')
    await page.waitForTimeout(300)
    check('tertutup setelah Escape', await dialog.isHidden().catch(() => true))
    const focused = await page.evaluate(() => document.activeElement?.getAttribute('aria-label'))
    check('fokus kembali', focused === 'Buka menu navigasi', String(focused))
  }

  const name = `${SCENARIO}-${ROLE}-${VP.width}`.replace(/[^a-z0-9-]+/gi, '-')
  const finalPath = `${SHOT_DIR}/${name}.png`
  const finalBuffer = await page.screenshot({ fullPage: true })
  writeFileSync(finalPath, finalBuffer)
  console.log('screenshot-final', finalPath, finalBuffer.length, 'exists', existsSync(finalPath), existsSync(finalPath) ? statSync(finalPath).size : 0)
  const resultPath = process.env.RESULT_JSON ?? `${OUT}/${name}.json`
  writeFileSync(resultPath, JSON.stringify({ ROLE, USER, SCENARIO, VP, checks }, null, 2))
  console.log(JSON.stringify({ name, passed: checks.filter((c) => c[1]).length, total: checks.length, checks }))
  expect(checks.filter((c) => !c[1]), JSON.stringify(checks)).toEqual([])
}, { timeout: 60_000 })