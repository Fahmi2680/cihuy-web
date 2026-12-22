import { test, expect, login, digest, fixturePassword } from './support'

test('UI login after server-side expiry succeeds without manual cookie deletion', async ({ page, control }) => {
  await login(page, 'kasir')
  const key = await digest(page)
  await control('expire', key)

  await page.reload()
  await expect(page).toHaveURL(/\/login$/)
  // The stale cookie is still present (not manually deleted by the user).
  expect((await page.context().cookies(page.url())).some(c => c.name === 'session_token')).toBe(true)

  const loginResponse = page.waitForResponse(r => new URL(r.url()).pathname === '/api/login' && r.request().method() === 'POST')
  await page.getByRole('textbox', { name: /username/i }).fill('e2e.kasir')
  await page.getByLabel(/^kata sandi/i).fill(fixturePassword('kasir'))
  await page.getByRole('button', { name: /^masuk$/i }).click()
  expect((await loginResponse).status()).toBe(200)
  await expect(page).toHaveURL(/\/dashboard$/)
  expect((await page.context().cookies(page.url())).some(c => c.name === 'session_token')).toBe(true)
})
