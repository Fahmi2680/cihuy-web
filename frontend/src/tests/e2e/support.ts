import { test as base, expect, type Page } from '@playwright/test'

export type { Page }
import { spawn, spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { once } from 'node:events'
import { createInterface } from 'node:readline'
import { fileURLToPath } from 'node:url'
import path from 'node:path'

export const frontend = fileURLToPath(new URL('../../../', import.meta.url))
export type Role = 'owner' | 'kasir'
const defaultUsers: Record<Role, string> = { owner: 'e2e.owner', kasir: 'e2e.kasir' }
function pickPython(): string {
  if (process.env.PYTHON) return process.env.PYTHON
  for (const candidate of ['python3', 'python']) {
    const probe = spawnSync(candidate, ['-c', 'import reportlab, PIL'], { stdio: 'ignore' })
    if (probe.status === 0) return candidate
  }
  return 'python'
}
const fixturePython = pickPython()
type Command = (op: string, arg?: unknown) => Promise<unknown>
let fixturePasswords: Partial<Record<Role, string>> | undefined

export function fixturePassword(role: Role): string {
  if (!fixturePasswords?.[role]) throw new Error('Fixture password belum tersedia; jalankan fixture terlebih dahulu.')
  return fixturePasswords[role]
}
export const test = base.extend<{ control: Command; shift: Role | 'none'; users: Record<Role, string> }>({
  shift: ['none', { option: true }],
  users: [defaultUsers, { option: true }],
  control: [async ({ baseURL, shift, users }, use) => {
    const child = spawn(fixturePython, ['-u', path.join(frontend, 'e2e-tools/backend.py')], {
      cwd: frontend, stdio: ['pipe', 'pipe', 'inherit'],
      env: { ...process.env, CIHUY_DEV_MODE: 'true', CIHUY_TEST_MODE: 'true', CIHUY_ALLOWED_ORIGINS: baseURL },
    })
    const closed = once(child, 'close')
    const lines = createInterface({ input: child.stdout })[Symbol.asyncIterator]()
    async function reply() {
      const line = await lines.next()
      if (line.done) throw new Error('Fixture backend exited; inspect stderr.')
      return JSON.parse(line.value)
    }
    const cmd = async (op: string, arg?: unknown) => { child.stdin.write(JSON.stringify([op, arg]) + '\n'); return reply() }
    const previous = process.env.CIHUY_BACKEND_TARGET
    try {
      const port = await reply()
      process.env.CIHUY_BACKEND_TARGET = `http://127.0.0.1:${port}`
      await cmd('seed', { shift, users })
      fixturePasswords = (await cmd('fixture-password', {})) as Record<Role, string>
      const { createServer } = await import('vite')
      const vite = await createServer({ root: frontend, logLevel: 'warn', server: {
        // listen() must succeed on our own IPv4 socket. Never poll/reuse another process.
        host: '127.0.0.1', port: Number(new URL(baseURL!).port), strictPort: true, hmr: false,
      } })
      try { await vite.listen(); await use(cmd) } finally { await vite.close() }
    } finally {
      if (previous === undefined) delete process.env.CIHUY_BACKEND_TARGET
      else process.env.CIHUY_BACKEND_TARGET = previous
      child.stdin.end(); const [code] = await closed
      expect(code, 'fixture process exit').toBe(0)
    }
  }, { auto: true }],
})
export { expect }
export const routeFor = (role: Role) => role === 'owner' ? '/owner/dashboard' : '/dashboard'
export async function submit(page: Page, user: string, password: string) {
  await page.getByRole('textbox', { name: /username/i }).fill(user)
  await page.getByLabel(/^kata sandi/i).fill(password)
  const response = page.waitForResponse(r => new URL(r.url()).pathname === '/api/login' && r.request().method() === 'POST')
  await page.getByRole('button', { name: /^masuk$/i }).click()
  return response
}
export async function login(page: Page, role: Role, username = defaultUsers[role]) {
  await page.goto('/login')
  const response = await submit(page, username, fixturePassword(role))
  expect(response.status()).toBe(200)
  await expect(page).toHaveURL(new RegExp(`${routeFor(role)}$`))
  return response
}
export async function digest(page: Page) {
  const cookie = (await page.context().cookies(page.url())).find(c => c.name === 'session_token')
  expect(cookie).toMatchObject({ domain: 'localhost', path: '/', httpOnly: true, sameSite: 'Lax', secure: false })
  expect(cookie!.expires).toBeGreaterThan(Date.now() / 1000)
  expect(await page.evaluate(() => document.cookie.includes('session_token='))).toBe(false)
  return createHash('sha256').update(cookie!.value).digest('hex')
}
export async function openLogout(page: Page) {
  const viewport = page.viewportSize()
  const isMobile = Boolean(viewport && viewport.width < 1024)
  if (isMobile) {
    // Tablet/mobile: Keluar is inside the shared drawer — open it via the header's
    // visible "Buka menu navigasi" trigger, then click Keluar inside.
    const menu = page.getByRole('button', { name: /buka menu navigasi/i }).first()
    await expect(menu).toBeVisible()
    await menu.click()
    // Scope Keluar within the drawer dialog to avoid picking the off-screen
    // sidebar Keluar (which comes first in the DOM).
    const drawerDialog = page.getByRole('dialog', { name: /menu navigasi/i })
    const drawerKeluar = drawerDialog.getByRole('button', { name: /^keluar$|^logout$/i }).first()
    await expect(drawerKeluar).toBeVisible()
    await drawerKeluar.click()
  } else {
    const keluar = page.getByRole('button', { name: /^keluar$|^logout$/i }).first()
    await expect(keluar).toBeVisible()
    await keluar.click()
  }
  const confirm = page.getByTestId('confirm-logout-dialog')
  await expect(confirm).toBeVisible()
  return confirm.getByRole('button', { name: /keluar|logout/i })
}
