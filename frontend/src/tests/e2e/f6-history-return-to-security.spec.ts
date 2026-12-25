import { test, expect, login } from './support'

test.describe('F6 returnTo keamanan', () => {
  test.use({ shift: 'owner' })

  test('Owner: returnTo absolut/tautan jahat tidak membuka redirect', async ({
    page,
  }) => {
    await login(page, 'owner')
    const attempts = [
      'https://evil.example/path',
      '//evil.example/path',
      '/admin',
      'javascript:alert(1)',
    ]

    for (const returnTo of attempts) {
      await page.goto(
        `/transactions/VIS-042?returnTo=${encodeURIComponent(returnTo)}`,
      )
      await expect(
        page.getByRole('heading', { name: 'Detail Transaksi' }),
      ).toBeVisible()
      await page.getByRole('button', { name: 'Kembali' }).click()
      await expect(page).toHaveURL('/history')
    }
  })
})
