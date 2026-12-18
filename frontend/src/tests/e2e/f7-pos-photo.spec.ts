// F7: POS product photo visibility with valid shift fixture
import { expect, login, test, openLogout } from './support'

test.describe('F7: POS product photo', () => {
  // Use kasir with an open shift so POS is accessible
  test.use({ shift: 'kasir' })

  test('product photo appears on POS after owner upload', async ({ page }) => {
    await login(page, 'owner')
    await page.goto('/owner/catalog')

    // Add a new non-internal product via the UI
    const productName = 'Test Photo Product'
    await page.getByTestId('catalog-name').fill(productName)
    await page.getByTestId('catalog-price').fill('15000')
    await page.getByTestId('catalog-type').selectOption('eceran')
    await page.getByTestId('catalog-unit').fill('pcs')
    await page.getByTestId('catalog-stock-mode').selectOption('independent')
    // category: pick first option (index 1 since index 0 is placeholder)
    await page.getByTestId('catalog-category').selectOption({ index: 1 })
    await page.getByRole('button', { name: 'Tambah Produk' }).click()
    await page.waitForLoadState('networkidle')

    // Find the newly added product row and click Foto
    const newRow = page.locator('tbody tr', { hasText: productName }).first()
    await expect(newRow).toBeVisible()
    await newRow.getByRole('button', { name: 'Foto' }).click()

    // Dialog opens
    const dialog = page.getByTestId('catalog-photo-dialog')
    await expect(dialog).toBeVisible()

    // Upload a small PNG
    const fileInput = dialog.getByTestId('catalog-photo-input')
    await expect(fileInput).toBeVisible()
    // Use setInputFiles with a generated PNG buffer via data URL? Playwright supports Buffer.
    // We'll create a tiny PNG programmatically via page.evaluate.
    const pngBase64 = await page.evaluate(() => {
      const canvas = document.createElement('canvas')
      canvas.width = 200
      canvas.height = 150
      const ctx = canvas.getContext('2d')!
      ctx.fillStyle = '#c81e1e'
      ctx.fillRect(0, 0, 200, 150)
      ctx.fillStyle = '#fff'
      ctx.font = 'bold 24px sans-serif'
      ctx.fillText('TEST', 60, 80)
      return canvas.toDataURL('image/png').split(',')[1]
    })
    const buffer = Buffer.from(pngBase64, 'base64')
    await fileInput.setInputFiles({
      name: 'test-photo.png',
      mimeType: 'image/png',
      buffer,
    })

    // Wait for upload to complete (network idle)
    await page.waitForLoadState('networkidle')

    // Close dialog if still open (success or error)
    const closeBtn = dialog.locator('button:has-text("Tutup")').first()
    if (await closeBtn.isVisible({ timeout: 2000 })) {
      await closeBtn.click()
      await expect(dialog).toBeHidden()
    }

    // Logout owner
    const confirmBtn = await openLogout(page)
    await confirmBtn.click()

    // Now login as kasir (same shift fixture already has open shift)
    // The fixture seeds a shift for kasir, so we can just login kasir and go to POS
    await login(page, 'kasir')
    await page.goto('/pos')
    await page.waitForLoadState('networkidle')

    // Wait for POS to load and product grid visible
    await expect(page.getByRole('heading', { name: 'Katalog produk' })).toBeVisible({ timeout: 10000 })

    // Find the product button that should now show the photo
    // The product with uploaded photo is the one we added (by name).
    // We look for ProductImage with data-testid="product-photo" in the row with our product name.
    const productRow = page.locator('tbody tr', { hasText: productName }).first()
    const productPhoto = productRow.locator('[data-testid="product-photo"]').first()
    await expect(productPhoto).toBeVisible({ timeout: 10000 })
    // Ensure it's an img (not placeholder)
    await expect(productPhoto).toHaveAttribute('src', /\/api\/catalog-photo\/product_photos\//)

    // Also verify placeholder NOT shown
    const placeholder = productRow.locator('[data-testid="product-photo-placeholder"]').first()
    await expect(placeholder).toBeHidden()
  })
})