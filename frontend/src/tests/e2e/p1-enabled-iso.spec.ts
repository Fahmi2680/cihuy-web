import { test, expect } from '@playwright/test'
import { appendFileSync, mkdirSync, writeFileSync } from 'fs'

const BASE = process.env.BASE ?? 'http://127.0.0.1:5173'
const USER = 'e2e.kasir'
const PASS = process.env.KASIR_PASS ?? 'FinalKasir!2026'
const VP = { width: 320, height: 700 }
const SALE_ID = process.env.SALE_ID ?? '270cd3de-4951-48a1-9c47-8799429bf28a'
const OUT = 'C:/capstone/cihuy-web/.local/ux-remediation-p1/final/drawer/enabled-logs'
mkdirSync(OUT, { recursive: true })

const log = (event: string, data: unknown) => {
  const line = JSON.stringify({ t: new Date().toISOString(), event, data })
  appendFileSync(`${OUT}/enabled-checkpoints.jsonl`, line + '\n')
  console.log(line)
}
const live = (page: any, context: any, browser: any) => ({
  pageClosed: page.isClosed(),
  contextClosed: context.isClosed(),
  browserConnected: browser.isConnected(),
  url: page.url(),
})
const checkpoint = (name: string, page: any, context: any, browser: any, extra: Record<string, unknown> = {}) =>
  log(`checkpoint:${name}`, { ...live(page, context, browser), ...extra })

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

const withTimeout = async <T,>(label: string, fn: () => Promise<T>, ms: number) => {
  const start = Date.now()
  let timer: any
  const timeout = new Promise<{ timeout: true }>((resolve) => { timer = setTimeout(() => resolve({ timeout: true }), ms) })
  const outcome = await Promise.race([
    fn().then((v) => ({ ok: true as const, v }), (e) => ({ ok: false as const, e: String(e) })),
    timeout,
  ])
  clearTimeout(timer)
  const elapsed = Date.now() - start
  const result = 'timeout' in outcome ? { timeout: true } : outcome
  log(`enabled:${label}`, { elapsedMs: elapsed, timeoutMs: ms, timeoutExceeded: 'timeout' in result, ok: !('timeout' in result) && 'ok' in result && (result as any).ok, value: 'timeout' in result ? null : (result as any).v ?? null, error: 'timeout' in result ? null : (result as any).e ?? null })
  if ('timeout' in result) throw new Error(`${label} diagnostic timeout ${ms}ms`)
  if (!(result as any).ok) throw new Error((result as any).e)
  return (result as any).v as T
}

test('P1 enabled isolation Kasir 320', async ({ page, context, browser }) => {
  install(page, context, browser)
  await context.tracing.start({ screenshots: true, snapshots: true, sources: true })
  try {
    await page.setViewportSize(VP)
    await login(page)
    await page.goto(`${BASE}/transactions/${SALE_ID}`)
    await page.waitForTimeout(1200)
    checkpoint('before-open', page, context, browser)

    await page.getByRole('button', { name: 'Buka menu navigasi' }).click()
    const dialog = page.getByRole('dialog')
    await dialog.waitFor({ state: 'visible', timeout: 5000 })
    checkpoint('drawer-open', page, context, browser, { visible: await dialog.isVisible() })
    const interactive = await dialog.locator('button, a, [role="button"]').evaluateAll((els) => els.map((el) => ({
      tag: el.tagName, role: el.getAttribute('role'), text: (el.textContent ?? '').slice(0, 80), name: el.getAttribute('aria-label'),
    })))
    checkpoint('dialog-interactive', page, context, browser, { interactive })
    const profilText = page.getByText(/Profil/).first()
    checkpoint('profil-text', page, context, browser, await profilText.evaluate((el) => ({ tag: el.tagName, role: el.getAttribute('role'), text: el.textContent })).catch(() => null))
    const overflowX = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
    checkpoint('overflow', page, context, browser, { overflowX })

    const profil = dialog.getByRole('button', { name: /Profil/i }).first()
    const ganti = dialog.getByRole('button', { name: /Ganti Kata Sandi/i }).first()
    const keluar = dialog.getByRole('button', { name: /Keluar/i }).first()

    const enabled = async (label: string, loc: any) => {
      let count = 0
      let visible = false
      try { count = await loc.count() } catch (e) { checkpoint(`error-${label}-count`, page, context, browser, { error: String(e) }); throw e }
      try { visible = await loc.isVisible() } catch (e) { checkpoint(`error-${label}-visible`, page, context, browser, { error: String(e) }); throw e }
      checkpoint(`before-${label}`, page, context, browser, { count, visible })
      const result = await withTimeout(label, async () => loc.isEnabled(), 5000)
      checkpoint(`after-${label}`, page, context, browser, { enabled: result })
      expect(result, `${label} enabled`).toBe(true)
    }

    await enabled('profile', profil)
    checkpoint('profile-ok', page, context, browser)
    await enabled('password', ganti)
    checkpoint('password-ok', page, context, browser)
    await enabled('logout', keluar)
    checkpoint('logout-ok', page, context, browser)
    checkpoint('enabled-all-ok', page, context, browser)

    // Scroll granular hanya setelah tiga enabled selesai.
    const beforeMetrics = await dialog.evaluate((el: HTMLElement) => ({
      scrollTop: el.scrollTop, scrollHeight: el.scrollHeight, clientHeight: el.clientHeight,
      scrollAvailable: el.scrollHeight > el.clientHeight,
    }), null, { timeout: 2000 })
    checkpoint('before-metrics', page, context, browser, { metrics: beforeMetrics })
    expect(beforeMetrics.scrollAvailable, 'overflow vertikal tersedia di 320px').toBe(true)

    const step = async <T,>(name: string, fn: () => Promise<T>) => {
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
    const afterMetrics = await step('scroll-metrics', async () => dialog.evaluate((el: HTMLElement) => ({
      scrollTop: el.scrollTop, scrollHeight: el.scrollHeight, clientHeight: el.clientHeight,
    }), null, { timeout: 2000 }))
    const scrolled = afterMetrics.scrollTop > beforeMetrics.scrollTop
    checkpoint('scroll-result', page, context, browser, { before: beforeMetrics, after: afterMetrics, scrolled })
    await page.waitForTimeout(300).catch(() => {})
    checkpoint('after-scroll', page, context, browser)

    const checks: Array<[string, boolean, string?]> = []
    const check = (name: string, ok: boolean, detail = '') => checks.push([name, !!ok, detail])
    check('drawer terbuka', true)
    check('Profil', await page.getByText(/Profil/).first().isVisible().catch(() => false))
    check('Ganti Kata Sandi', await page.getByText(/Ganti Kata Sandi/).first().isVisible().catch(() => false))
    check('Keluar', await page.getByText(/Keluar/).first().isVisible().catch(() => false))
    check('tanpa overflow', overflowX <= 0, String(overflowX))
    check('Profil bisa diklik', true)
    check('Ganti Kata Sandi bisa diklik', true)
    check('Keluar bisa diklik', true)
    check('gulir Keluar', scrolled && (await page.getByText(/Keluar/).first().isVisible().catch(() => false)))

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

    const name = `enabled-kasir-320`
    await page.screenshot({ path: `${OUT}/${name}.png`, fullPage: true })
    writeFileSync(`${OUT}/${name}.json`, JSON.stringify({ checks, beforeMetrics, afterMetrics, scrolled }, null, 2))
    console.log(JSON.stringify({ name, passed: checks.filter((c) => c[1]).length, total: checks.length, checks }))
    expect(checks.filter((c) => !c[1]), JSON.stringify(checks)).toEqual([])
  } finally {
    await context.tracing.stop({ path: `${OUT}/trace-kasir-320.zip` }).catch(() => {})
  }
}, { timeout: 60_000 })