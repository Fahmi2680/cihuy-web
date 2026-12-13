import { test, expect } from './support'
test('unauthenticated deep link opens login, not protected content', async ({ page }) => {
  await page.goto('/owner/dashboard')
  await expect(page).toHaveURL(/\/login$/)
  await expect(page.getByRole('heading', { name: 'Dimsum Mentai Cihuy' })).toBeVisible()
  await expect(page.getByRole('button', { name: /^masuk$/i })).toBeVisible()
  await expect(page.getByRole('heading', { name: /dashboard/i })).toHaveCount(0)
})
