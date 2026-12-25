import { test, expect } from '@playwright/test'
import { appendFileSync, mkdirSync } from 'fs'

const BASE = process.env.BASE ?? 'http://127.0.0.1:5174'
const USER = 'e2e.kasir'
const PASS = process.env.KASIR_PASS ?? 'FinalKasir!2026'
const SALE_ID = process.env.SALE_ID ?? '270cd3de-4951-48a1-9c47-8799429bf28a'
const VP = { width: 390, height: 844 }
const OUT = process.env.OUT ?? 'C:/capstone/cihuy-web/.local/ux-remediation-p1/final/drawer/diag'
mkdirSync(OUT, { recursive: true })

const log = (event: string, data: unknown) => {
  const line = JSON.stringify({ t: new Date().toISOString(), event, data })
  appendFileSync(`${OUT}/diag-events.jsonl`, line + '\n')
  console.log(line)
}

function install(page: any, context: any, browser: any, tag: string) {
  page.on('close', () => log(`${tag}:page-close`, { url: page.url() }))
  page.on('crash', () => log(`${tag}:page-crash`, {}))
  page.on('pageerror', (e: Error) => log(`${tag}:pageerror`, { message: e.message, stack: e.stack }))
  page.on('console', (m: any) => {
    if (m.type() === 'error' || m.type() === 'warning') log(`${tag}:console-${m.type()}`, { text: m.text() })
  })
  context.on('close', () => log(`${tag}:context-close`, {}))
  browser.on('disconnected', () => log(`${tag}:browser-disconnected`, {}))
}

async function login(page: any) {
  const csrf = await (await page.request.get(`${BASE}/api/csrf-token`, { headers: { Origin: BASE } })).json()
  const res = await page.request.post(`${BASE}/api/login`, {
    data: { user: USER, password: PASS },
    headers: { 'X-CSRF-Token': csrf.csrf_token, Origin: BASE },
  })
  expect(res.ok(), `login ${USER}: ${res.status()} ${await res.text()}`).toBeTruthy()
}

async function openDrawer(page: any) {
  await page.getByRole('button', { name: 'Buka menu navigasi' }).click()
  const dialog = page.getByRole('dialog')
  await dialog.waitFor({ state: 'visible', timeout: 5000 })
  return dialog
}

const metrics = (dialog: any) => dialog.evaluate((el: HTMLElement) => ({
  dialogScrollTop: el.scrollTop,
  dialogScrollHeight: el.scrollHeight,
  dialogClientHeight: el.clientHeight,
  bodyScrollTop: document.documentElement.scrollTop,
  bodyScrollHeight: document.documentElement.scrollHeight,
  innerHeight: window.innerHeight,
}), null, { timeout: 2000 }).catch((e: Error) => ({ error: e.message }))

test('A drawer close via button (diagnostic)', async ({ page, context, browser }) => {
  install(page, context, browser, 'A')
  await context.tracing.start({ screenshots: true, snapshots: true, sources: true })
  await page.setViewportSize(VP)
  await login(page)
  await page.goto(`${BASE}/transactions/${SALE_ID}`)
  await page.waitForTimeout(1000)
  log('A-start', { url: page.url(), pageClosed: page.isClosed(), contextClosed: context.isClosed() })
  const dialog = await openDrawer(page)
  log('A-open', { visible: await dialog.isVisible(), metrics: await metrics(dialog) })
  await page.screenshot({ path: `${OUT}/diag-A-open.png`, fullPage: true })
  const close = dialog.getByRole('button', { name: /Tutup/i }).first()
  await close.click({ timeout: 5000 })
  await page.waitForTimeout(500)
  log('A-after-close', {
    pageClosed: page.isClosed(), contextClosed: context.isClosed(), browserConnected: browser.isConnected(),
    url: page.url(), dialogVisible: await dialog.isVisible().catch(() => 'error'),
  })
  expect(page.isClosed()).toBeFalsy()
  expect(context.isClosed()).toBeFalsy()
  expect(await dialog.isHidden()).toBeTruthy()
  await context.tracing.stop({ path: `${OUT}/trace-A.zip` })
})

test('B keyboard navigation and Escape (diagnostic)', async ({ page, context, browser }) => {
  install(page, context, browser, 'B')
  await context.tracing.start({ screenshots: true, snapshots: true, sources: true })
  await page.setViewportSize(VP)
  await login(page)
  await page.goto(`${BASE}/transactions/${SALE_ID}`)
  await page.waitForTimeout(1000)
  log('B-start', { url: page.url(), pageClosed: page.isClosed(), contextClosed: context.isClosed() })
  const dialog = await openDrawer(page)
  const focusIn = await page.evaluate(() => !!document.activeElement && !!document.querySelector('[role="dialog"]')?.contains(document.activeElement))
  log('B-focus-in', { focusIn })
  for (let i = 0; i < 5; i++) {
    await page.keyboard.press('Tab')
    await page.waitForTimeout(100)
  }
  const focusAfterTab = await page.evaluate(() => ({
    inDialog: !!document.activeElement && !!document.querySelector('[role="dialog"]')?.contains(document.activeElement),
    label: document.activeElement?.getAttribute('aria-label') ?? document.activeElement?.textContent?.slice(0, 40),
  }))
  log('B-focus-after-tab', focusAfterTab)
  await page.keyboard.press('Escape')
  await page.waitForTimeout(500)
  log('B-after-escape', {
    pageClosed: page.isClosed(), contextClosed: context.isClosed(), browserConnected: browser.isConnected(),
    dialogVisible: await dialog.isVisible().catch(() => 'error'),
    activeLabel: await page.evaluate(() => document.activeElement?.getAttribute('aria-label') ?? document.activeElement?.textContent?.slice(0, 40)),
  })
  expect(page.isClosed()).toBeFalsy()
  expect(context.isClosed()).toBeFalsy()
  expect(await dialog.isHidden()).toBeTruthy()
  await context.tracing.stop({ path: `${OUT}/trace-B.zip` })
})

test('C scroll with real scroll container (diagnostic)', async ({ page, context, browser }) => {
  install(page, context, browser, 'C')
  await context.tracing.start({ screenshots: true, snapshots: true, sources: true })
  await page.setViewportSize(VP)
  await login(page)
  await page.goto(`${BASE}/transactions/${SALE_ID}`)
  await page.waitForTimeout(1000)
  log('C-start', { url: page.url(), pageClosed: page.isClosed(), contextClosed: context.isClosed() })
  const dialog = await openDrawer(page)
  const before = await metrics(dialog)
  log('C-before-scroll', before)
  await page.screenshot({ path: `${OUT}/diag-C-before.png`, fullPage: true })
  await dialog.hover({ position: { x: 100, y: 100 } })
  await page.mouse.wheel(0, 1200)
  await page.waitForTimeout(500)
  const afterWheel = await metrics(dialog)
  log('C-after-wheel', afterWheel)
  log('C-after-wheel-liveness', {
    pageClosed: page.isClosed(), contextClosed: context.isClosed(), browserConnected: browser.isConnected(),
  })
  await page.screenshot({ path: `${OUT}/diag-C-after-wheel.png`, fullPage: true })
  if (!page.isClosed() && !context.isClosed()) {
    await dialog.evaluate((el: HTMLElement) => { el.scrollTop = el.scrollHeight }, null, { timeout: 2000 }).catch(() => {})
    await page.waitForTimeout(300)
    log('C-after-evaluate', await metrics(dialog))
    log('C-after-evaluate-liveness', {
      pageClosed: page.isClosed(), contextClosed: context.isClosed(), browserConnected: browser.isConnected(),
    })
  }
  expect(page.isClosed()).toBeFalsy()
  expect(context.isClosed()).toBeFalsy()
  await context.tracing.stop({ path: `${OUT}/trace-C.zip` })
})