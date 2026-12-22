import { test, expect } from './support'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const REPO_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../../..')
const SCREEN_DIR = path.join(process.env.CIHUY_E2E_SCREEN_DIR || path.join(REPO_ROOT, '.local', 'playwright', 'screenshots', 'f2-manual-uat', 'screenshots'), 'login')
fs.mkdirSync(SCREEN_DIR, { recursive: true })

const WIDTHS = [1440, 768, 390, 320]

for (const width of WIDTHS) {
  test(`login regression + screenshots at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 })
    await page.goto('/login')

    const user = page.getByRole('textbox', { name: /username/i })
    const pass = page.getByLabel(/^kata sandi/i)
    await expect(user).toBeVisible()
    await expect(pass).toBeVisible()

    const ub = await user.boundingBox()
    const pb = await pass.boundingBox()
    expect(ub).not.toBeNull()
    expect(pb).not.toBeNull()
    expect(Math.round(pb!.width)).toBe(Math.round(ub!.width))
    expect(Math.round(pb!.height)).toBe(Math.round(ub!.height))
    expect(Math.round(ub!.height)).toBeGreaterThanOrEqual(44)
    const form = await page.locator('form').boundingBox()
    expect(form).not.toBeNull()
    expect(Math.abs(form!.width - ub!.width)).toBeLessThanOrEqual(1)
    expect(Math.abs(form!.x - pb!.x)).toBeLessThanOrEqual(1)
    const style = (el: Element) => { const s = getComputedStyle(el); return [s.borderRadius,s.borderWidth,s.paddingLeft,s.paddingTop,s.paddingBottom] }
    expect(await user.evaluate(style)).toEqual(await pass.evaluate(style))

    const btn = page.getByRole('button', { name: /^masuk$/i })
    await expect(btn).toBeVisible()
    const bb = await btn.boundingBox()
    expect(bb).not.toBeNull()
    expect(Math.round(bb!.width)).toBe(Math.round(ub!.width))
    expect(Math.round(bb!.height)).toBeGreaterThanOrEqual(44)
    for (const field of [user,pass]) {
      const id = await field.getAttribute('id'); expect(id).toBeTruthy()
      const label = page.locator(`label[for="${id}"]`)
      await expect(label).toHaveCount(1); const mark = label.getByText('*', {exact:true})
      await expect(mark).toBeVisible(); await expect(mark).toHaveCSS('color','rgb(185, 28, 28)')
      await expect(field).toHaveAttribute('required','')
    }

    expect(await page.getByText('*').count()).toBeGreaterThanOrEqual(1)

    const html = await page.content()
    // The asterisk is a real visible element, not literal markup text.
    expect(await page.getByText('*', { exact: true }).count()).toBeGreaterThanOrEqual(1)
    expect(await page.getByText('Kata Sandi').count()).toBeGreaterThanOrEqual(1)
    // No literal markup leaks into visible text nodes.
    expect(await page.getByText(/<span/).count()).toBe(0)
    expect(html).not.toContain('SCR-K-01')

    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)
    expect(overflow).toBe(false)

    await page.evaluate(() => document.fonts.ready.then(() => true))
    await page.screenshot({ path: path.join(SCREEN_DIR, `login-normal-${width}.png`), animations: 'disabled' })

    await user.fill('salah-pengguna')
    await pass.fill('salah-kata-sandi')
    const response = page.waitForResponse(r => r.url().includes('/api/login') && r.request().method() === 'POST')
    await page.getByRole('button', { name: /^masuk$/i }).click()
    const res = await response
    expect(res!.status()).toBe(401)
    await expect(page.getByText(/tidak sesuai/)).toBeVisible()
    const alert = page.getByRole('alert'); const close = alert.getByRole('button', {name:'Tutup peringatan'})
    const box = (await alert.boundingBox())!, cb = (await close.boundingBox())!
    expect(cb.width).toBeGreaterThanOrEqual(44); expect(cb.height).toBeGreaterThanOrEqual(44)
    // Dismiss placed top-right: right-aligned, in top half of the alert, no overlap with message.
    expect(box.x + box.width - cb.x - cb.width).toBeLessThanOrEqual(40)
    expect(cb.y - box.y).toBeLessThan(box.height / 2)
    const msg = (await alert.getByText(/tidak sesuai/i).boundingBox())!
    expect(msg.x + msg.width <= cb.x + 4 || msg.y + msg.height <= cb.y + 4).toBe(true)
    await page.screenshot({ path: path.join(SCREEN_DIR, `login-invalid-${width}.png`), animations: 'disabled' })
    await close.focus(); await expect(close).toBeFocused(); await page.keyboard.press('Enter'); await expect(alert).not.toBeVisible()
  })
}
