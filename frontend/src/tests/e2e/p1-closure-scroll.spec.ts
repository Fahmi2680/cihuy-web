import { test, expect } from '@playwright/test'
import { appendFileSync, mkdirSync, writeFileSync } from 'fs'

const BASE = process.env.BASE ?? 'http://127.0.0.1:5173'
const ROLE = process.env.ROLE ?? 'kasir'
const USER = ROLE === 'owner' ? 'e2e.owner' : 'e2e.kasir'
const PASS = ROLE === 'owner' ? process.env.OWNER_PASS ?? 'FinalOwner!2026' : process.env.KASIR_PASS ?? 'FinalKasir!2026'
const SCENARIO = process.env.SCENARIO ?? 'drawer'
const VP = process.env.VP === '320' ? { width: 320, height: 700 } : process.env.VP === '390' ? { width: 390, height: 844 } : { width: 1440, height: 900 }
const SALE_ID = process.env.SALE_ID ?? '270cd3de-4951-48a1-9c47-8799429bf28a'
const OUT = 'C:/capstone/cihuy-web/.local/ux-remediation-p1/final/drawer/scroll-logs'
mkdirSync(OUT, { recursive: true })

const log = (event: string, data: unknown) => {
  const line = JSON.stringify({ t: new Date().toISOString(), event, data })
  appendFileSync(`${OUT}/scroll-checkpoints.jsonl`, line + '\n')
  console.log(line)
}
const live = (page: any, context: any, browser: any) => ({
  pageClosed: page.isClosed(),
  contextClosed: context.isClosed(),
  browserConnected: browser.isConnected(),
  url: page.url(),
})
const checkpoint = (name: string, page: any, context: any, browser: any, extra: Record<string, unknown> = {}) => {
  let metrics: any = null
  let metricsError: string | null = null
  try {
    metrics = (globalThis as any).__lastMetrics ?? null
  } catch { /* noop */ }
  log(`checkpoint:${name}`, { ...live(page, context, browser), ...extra, metrics, metricsError })
}

function install(page: any, context: any, browser: any) {
  page.on('close', () => log('page-close', { url: page.url() }))
  page.on('crash', () => log('page-crash', {}))
  page.on('pageerror', (e: Error) => log('pageerror', { message: e.message, stack: e.stack }))
  page.on('console', (m: any) => {
    if (m.type() === 'error' || m.type() === 'warning') log('console-' + m.type(), { text: m.text() })
  })
  context.on('close', () => log('context-close', {}))
  browser.on('disconnected', () => log('browser-disconnected', {}))
}

async function login(page: any) {
  const csrf = await (await page.request.get(`${BASE}/api/csrf-token`, { headers: { Origin: BASE } })).json()
  const res = await page.request.post(`${BASE}/api/login`, {
    data: { user: USER, password: PASS },
    headers: { 'X-CSRF-Token': csrf.csrf_token, Origin: BASE },
  })
  expect(res.ok(), `login ${USER}: ${res.status()} ${await res.text()}`).toBeTruthy()
}

const metricsOf = (dialog: any) => dialog.evaluate((el: HTMLElement) => ({
  scrollTop: el.scrollTop, scrollHeight: el.scrollHeight, clientHeight: el.clientHeight,
  scrollAvailable: el.scrollHeight > el.clientHeight,
}), null, { timeout: 2000 })

test('P1 closure scroll isolation', async ({ page, context, browser }) => {
  install(page, context, browser)
  await context.tracing.start({ screenshots: true, snapshots: true, sources: true })
  await page.setViewportSize(VP)
  await login(page)
  await page.goto(`${BASE}/transactions/${SALE_ID}`)
  await page.waitForTimeout(1200)
  checkpoint('before-open', page, context, browser)

  await page.getByRole('button', { name: 'Buka menu navigasi' }).click()
  const dialog = page.getByRole('dialog')
  await dialog.waitFor({ state: 'visible', timeout: 5000 })
  const openVisible = await dialog.isVisible()
  checkpoint('drawer-open', page, context, browser, { visible: openVisible })

  const checks: Array<[string, boolean, string?]> = []
  const check = (name: string, ok: boolean, detail = '') => checks.push([name, !!ok, detail])
  check('drawer terbuka', openVisible)
  check('Profil', await page.getByText(/Profil/).first().isVisible().catch(() => false))
  check('Ganti Kata Sandi', await page.getByText(/Ganti Kata Sandi/).first().isVisible().catch(() => false))
  check('Keluar', await page.getByText(/Keluar/).first().isVisible().catch(() => false))
  const overflowX = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  check('tanpa overflow', overflowX <= 0, String(overflowX))
  checkpoint('overflow', page, context, browser, { overflowX })

  const profil = dialog.getByRole('button', { name: /Profil/i }).first()
  const ganti = dialog.getByRole('button', { name: /Ganti Kata Sandi/i }).first()
  const keluar = dialog.getByRole('button', { name: /Keluar/i }).first()
  check('Profil bisa diklik', await profil.isEnabled().catch(() => false))
  check('Ganti Kata Sandi bisa diklik', await ganti.isEnabled().catch(() => false))
  check('Keluar bisa diklik', await keluar.isEnabled().catch(() => false))
  checkpoint('controls-enabled', page, context, browser)

  const beforeMetrics = await dialog.evaluate((el: HTMLElement) => ({
    scrollTop: el.scrollTop, scrollHeight: el.scrollHeight, clientHeight: el.clientHeight,
    scrollAvailable: el.scrollHeight > el.clientHeight,
  }), null, { timeout: 2000 })
  checkpoint('before-metrics', page, context, browser, { metrics: beforeMetrics })
  const scrollExpected = beforeMetrics.scrollAvailable
  if (VP.width === 320) expect(beforeMetrics.scrollAvailable, `overflow vertikal tersedia di 320px`).toBe(true)

  const step = async <T,>(name: string, fn: () => Promise<T>): Promise<T> => {
    checkpoint(`before-${name}`, page, context, browser)
    try {
      const result = await fn()
      checkpoint(`after-${name}`, page, context, browser, { result: result as any })
      return result
    } catch (e) {
      checkpoint(`error-${name}`, page, context, browser, { error: String(e) })
      throw e
    }
  }

  await step('hover', async () => { await dialog.hover({ position: { x: 100, y: 100 } }) })
  await step('wheel', async () => { await page.mouse.wheel(0, 1200) })
  const afterMetrics = await step('scroll-metrics', async () => metricsOf(dialog))
  const scrolled = afterMetrics.scrollTop > beforeMetrics.scrollTop
  checkpoint('scroll-result', page, context, browser, { before: beforeMetrics, after: afterMetrics, scrolled })
  await page.waitForTimeout(300).catch(() => {})
  checkpoint('after-scroll', page, context, browser)
  check('gulir Keluar', scrollExpected ? (scrolled && (await page.getByText(/Keluar/).first().isVisible().catch(() => false))) : true, scrollExpected ? '' : 'no-overflow (scrollHeight==clientHeight)')

  const close = dialog.getByRole('button', { name: /Tutup/i }).first()
  await step('close-count', async () => close.count())
  check('tertutup setelah close', await dialog.isHidden().catch(() => true))
  await step('close-click', async () => { await close.click({ timeout: 5000 }); await page.waitForTimeout(300) })
  checkpoint('after-close-click', page, context, browser)

  await step('reopen', async () => {
    await page.getByRole('button', { name: 'Buka menu navigasi' }).click()
    await dialog.waitFor({ state: 'visible', timeout: 5000 })
  })
  checkpoint('reopened', page, context, browser)
  await step('escape', async () => { await page.keyboard.press('Escape'); await page.waitForTimeout(300) })
  checkpoint('after-escape', page, context, browser)
  check('tertutup setelah Escape', await dialog.isHidden().catch(() => true))
  const focused = await page.evaluate(() => document.activeElement?.getAttribute('aria-label'))
  check('fokus kembali', focused === 'Buka menu navigasi', String(focused))
  const inDialog = await page.evaluate(() => !!document.activeElement && !!document.querySelector('[role="dialog"]')?.contains(document.activeElement))
  check('fokus masuk drawer', inDialog)
  checkpoint('focus-restoration', page, context, browser, { focused, inDialog })

  const name = `${SCENARIO}-${ROLE}-${VP.width}`.replace(/[^a-z0-9-]+/gi, '-')
  await page.screenshot({ path: `${OUT}/${name}.png`, fullPage: true })
  writeFileSync(`${OUT}/${name}.json`, JSON.stringify({ ROLE, USER, SCENARIO, VP, checks, beforeMetrics, afterMetrics, scrolled }, null, 2))
  console.log(JSON.stringify({ name, passed: checks.filter((c) => c[1]).length, total: checks.length, checks }))
  expect(checks.filter((c) => !c[1]), JSON.stringify(checks)).toEqual([])
  await context.tracing.stop({ path: `${OUT}/trace-${ROLE}-${VP.width}.zip` })
}, { timeout: 60_000 })