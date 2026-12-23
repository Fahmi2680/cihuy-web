import { randomUUID } from 'node:crypto'
import { expect, test, type Locator, type Page } from '@playwright/test'
import { testPassword } from './bb-helpers'

test.use({ trace: 'off', screenshot: 'off', video: 'off' })

// Keep values out of Playwright fill step titles and assertion diagnostics.
async function enterSecret(input: Locator, value: string) {
  await input.evaluate((el: HTMLInputElement, secret) => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(el, secret)
    el.dispatchEvent(new Event('input', { bubbles: true }))
  }, value)
}

async function login(page: Page, name: string, secret: string, role: 'owner' | 'kasir') {
  await page.context().clearCookies()
  await page.goto('/login')
  await page.getByLabel(/username/i).fill(name)
  await enterSecret(page.getByLabel(/^kata sandi/i), secret)
  await page.getByRole('button', { name: /^masuk$/i }).click()
  await expect(page).toHaveURL(role === 'owner' ? '/owner/dashboard' : '/dashboard')
}

// Only mutate disposable accounts. The shared round's original logins stay valid
// even if the test stops between saving a password and verifying the new login.
for (const [index, scenario] of (['owner', 'kasir', 'reset'] as const).entries()) {
  test(`BB-19-00${index + 1} ${scenario}: simpan kata sandi dan masuk kembali`, async ({ page }) => {
    const role = scenario === 'reset' ? 'kasir' : scenario
    const user = `pw.${randomUUID().slice(0, 8)}`
    const initial = randomUUID()
    const next = randomUUID()
    await login(page, 'owner', testPassword(), 'owner')
    await page.goto('/owner/accounts')
    await page.getByLabel('Nama akun').fill(user)
    await enterSecret(page.getByLabel(/^kata sandi/i), initial)
    await page.getByLabel('Peran').selectOption(role)
    await page.getByRole('button', { name: 'Tambah akun' }).click()
    const row = page.getByRole('row').filter({ has: page.getByRole('cell', { name: user, exact: true }) })
    await expect(row).toBeVisible()
    if (scenario === 'reset') {
      await row.getByRole('button', { name: /reset kata sandi/i }).click()
    } else {
      await login(page, user, initial, role)
      await page.getByRole('button', { name: 'Ganti Kata Sandi', exact: true }).click()
    }
    const dialog = page.getByRole('dialog').filter({ has: page.getByLabel(/^konfirmasi kata sandi baru/i) })
    const reset = scenario === 'reset'
    await enterSecret(dialog.getByLabel(reset ? /^kata sandi owner/i : /^kata sandi saat ini/i), reset ? testPassword() : initial)
    await enterSecret(dialog.getByLabel(/^kata sandi baru/i), next)
    await enterSecret(dialog.getByLabel(/^konfirmasi kata sandi baru/i), next)
    await dialog.getByRole('button', { name: 'Simpan Perubahan' }).click()
    await expect(dialog).toBeHidden()
    await login(page, user, next, role)
  })
}
