import { test, expect, login } from './support'

test.describe('F3-UAT-06 integer leading zero', () => {
  test.use({ shift: 'kasir' })
  for (const width of [1440, 768, 390, 320]) {
    test(`delivery quantity replaces initial zero and keeps caret at ${width}px`, async ({ page }) => {
      await page.setViewportSize({ width, height: width < 500 ? 844 : 900 })
      await login(page, 'kasir')
      await page.goto('/inventory/delivery')
      const qty = page.getByTestId('delivery-qty-0')
      await expect(qty).toHaveValue('')
      await qty.click()
      await page.keyboard.type('1')
      await expect(qty).toHaveValue('1')
      await page.keyboard.type('5')
      await expect(qty).toHaveValue('15')
      await page.keyboard.press('Backspace')
      await expect(qty).toHaveValue('1')
      await page.keyboard.press('Control+a')
      await page.keyboard.insertText('25')
      await expect(qty).toHaveValue('25')
      await page.keyboard.press('Control+a')
      await page.keyboard.insertText('100')
      await expect(qty).toHaveValue('100')
      await page.keyboard.press('Control+a')
      await page.keyboard.insertText('2.5')
      // Malformed paste is displayed as invalid, never coerced to a number.
      await expect(qty).toHaveValue('2.5')
      await expect(qty).toHaveAttribute('aria-invalid', 'true')
      await page.keyboard.press('Control+a')
      await page.keyboard.insertText('100')
      await expect(qty).toHaveValue('100')
      await expect(qty).toHaveAttribute('aria-invalid', 'false')
      await page.keyboard.press('Control+a')
      await page.keyboard.press('Backspace')
      await expect(qty).toHaveValue('')
    })
  }
})
