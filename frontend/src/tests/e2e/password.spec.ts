import { randomUUID } from 'node:crypto'
import type { Locator } from '@playwright/test'
import { expect, fixturePassword, routeFor, test, type Page, type Role } from './support'

test.use({ trace: 'off', screenshot: 'off', video: 'off' })

// Keep values out of Playwright fill step titles and assertion diagnostics.
async function enterSecret(input: Locator, value: string) {
  await input.evaluate((el: HTMLInputElement, secret) => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(el, secret)
    el.dispatchEvent(new Event('input', { bubbles: true }))
  }, value)
}

async function signIn(page: Page, user: string, secret: string, role: Role, rejected = false) {
  await page.goto('/login')
  await page.getByLabel(/username/i).fill(user)
  await enterSecret(page.getByLabel(/^kata sandi/i), secret)
  const response = page.waitForResponse(r => r.url().endsWith('/api/login') && r.request().method() === 'POST')
  await page.getByRole('button', { name: /^masuk$/i }).click()
  expect((await response).status()).toBe(rejected ? 401 : 200)
  await expect(page).toHaveURL(rejected ? '/login' : routeFor(role))
}

async function openForm(page: Page, target?: string) {
  if (target) {
    await page.goto('/owner/accounts')
    const row = page.getByRole('row').filter({ has: page.getByRole('cell', { name: target, exact: true }) })
    await row.getByRole('button', { name: /reset kata sandi/i }).click()
  } else {
    const mobile = page.viewportSize()!.width < 1024
    const drawer = page.getByRole('dialog', { name: /menu navigasi/i })
    if (mobile && !await drawer.isVisible()) await page.getByRole('button', { name: /buka menu navigasi/i }).click()
    await (mobile ? drawer : page).getByRole('button', { name: 'Ganti Kata Sandi', exact: true }).click()
  }
  const dialog = page.getByRole('dialog').filter({ has: page.getByLabel(/^konfirmasi kata sandi baru/i) })
  await expect(dialog).toBeVisible()
  const fields = [
    dialog.getByLabel(target ? /^kata sandi owner/i : /^kata sandi saat ini/i),
    dialog.getByLabel(/^kata sandi baru/i),
    dialog.getByLabel(/^konfirmasi kata sandi baru/i),
  ]
  for (const field of fields) {
    await expect(field).toHaveAttribute('type', 'password')
    expect(await field.evaluate((el: HTMLInputElement) => el.value.length)).toBe(0)
  }
  return { dialog, fields, save: dialog.getByRole('button', { name: 'Simpan Perubahan' }) }
}

for (const [width, height] of [[1440, 900], [320, 640], [390, 844]]) {
  for (const scenario of ['owner', 'kasir', 'reset'] as const) {
    test(`password ${scenario} at ${width}px: cancel, save and authenticate`, async ({ page, users }) => {
      await page.setViewportSize({ width, height })
      const actor = scenario === 'reset' ? 'owner' : scenario
      const role = scenario === 'reset' ? 'kasir' : scenario
      const target = scenario === 'reset' ? users.kasir : undefined
      const endpoint = target ? '/api/password-reset' : '/api/password-change'
      const next = randomUUID()
      const current = fixturePassword(actor)
      await signIn(page, users[actor], current, actor)
      const writes: string[] = []
      page.on('request', req => {
        const path = new URL(req.url()).pathname
        if (req.method() === 'POST' && /^\/api\/password-(change|reset)$/.test(path)) writes.push(path)
      })
      const { dialog, fields, save } = await openForm(page, target)
      const cancel = dialog.getByRole('button', { name: 'Batal', exact: true })
      await expect(dialog).toBeInViewport({ ratio: 0.99 })
      await expect.poll(() => dialog.evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1)
      expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(1)
      for (const control of [...fields, cancel, save]) {
        await control.scrollIntoViewIfNeeded()
        await expect(control).toBeInViewport({ ratio: 0.99 })
      }
      for (const [index, field] of fields.entries()) {
        const toggle = field.locator('..').getByRole('button')
        await toggle.click()
        await expect(field).toHaveAttribute('type', 'text')
        await expect(dialog.locator('input[type=password]')).toHaveCount(2)
        await toggle.click()
        await expect(field).toHaveAttribute('type', 'password')
        await enterSecret(field, index === 0 ? current : next)
      }
      await cancel.click()
      await expect(dialog).toBeHidden()
      const form = await openForm(page, target)
      expect(writes).toEqual([])
      await enterSecret(form.fields[0], current)
      await enterSecret(form.fields[1], next)
      await enterSecret(form.fields[2], next)
      const saved = page.waitForResponse(r => r.url().endsWith(endpoint) && r.request().method() === 'POST')
      await form.save.click()
      const response = await saved
      expect(response.ok()).toBe(true)
      const body = await response.text()
      await expect(form.dialog).toBeHidden()
      expect(writes).toEqual([endpoint])
      await expect(page).toHaveURL(target ? '/owner/accounts' : '/login')
      if (!target) await expect(page.getByRole('button', { name: /^masuk$/i })).toBeVisible()
      const exposed = await page.evaluate(() => [location.href, document.body.innerText,
        JSON.stringify(localStorage), JSON.stringify(sessionStorage)].join(' '))
      expect([current, next].some(value => body.includes(value) || exposed.includes(value))).toBe(false)
      await page.context().clearCookies()
      await signIn(page, users[role], fixturePassword(role), role, true)
      await signIn(page, users[role], next, role)
    })
  }
}
