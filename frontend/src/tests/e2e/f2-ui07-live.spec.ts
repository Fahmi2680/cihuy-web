import { test, expect, login } from './support'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

// F2-UI-07 targeted browser verification against an isolated fixture (CIHUY_E2E_PORT).
// Spins its own Vite+backend via support.ts; never touches the user's live 5173/8780.
const REPO_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../../..')
const PHASE = process.env.F2_UI07_PHASE || 'after' // 'before' | 'after'
const SCREEN_DIR = path.join(process.env.CIHUY_E2E_SCREEN_DIR || path.join(REPO_ROOT, '.local', 'playwright', 'screenshots', 'f2-manual-uat', 'screenshots'), 'f2-ui07', PHASE)
fs.mkdirSync(SCREEN_DIR, { recursive: true })

const DESKTOP: [number, number][] = [
  [1440, 900],
  [1366, 768],
  [1280, 720],
  [1024, 600],
]

function fullyInView(box: any, vp: any) {
  return box && box.y >= 0 && box.y + box.height <= vp.height && box.x >= 0 && box.x + box.width <= vp.width
}

test.describe('F2-UI-07 desktop Keluar visibility (viewport-aware shell)', () => {
  for (const [w, h] of DESKTOP) {
    for (const role of ['owner', 'kasir'] as const) {
      test(`keluar fully in viewport without scroll @ ${w}x${h} (${role})`, async ({ page }) => {
        await page.setViewportSize({ width: w, height: h })
        await login(page, role)
        await page.screenshot({ path: path.join(SCREEN_DIR, `keluar-after-login-${role}-${w}x${h}.png`), animations: 'disabled' })

        const keluar = page.getByRole('button', { name: /^keluar$|^logout$/i }).first()
        const vp = page.viewportSize()!

        // Screenshot the Keluar area before any assertion (captures real state).
        await page.screenshot({ path: path.join(SCREEN_DIR, `keluar-box-${role}-${w}x${h}.png`), animations: 'disabled' })

        await expect(keluar).toBeVisible()
        const box = await keluar.boundingBox()
        expect(box).not.toBeNull()
        if (PHASE === 'before') {
          // Bug present: Keluar is NOT fully inside the visible viewport.
          expect(fullyInView(box!, vp)).toBe(false)
        } else {
          // Fixed: Keluar fully inside the visible viewport immediately after render.
          expect(fullyInView(box!, vp)).toBe(true)
        }

        // Scroll dashboard content; Keluar must remain visible (not scroll away).
        await page.evaluate(() => window.scrollBy(0, 300))
        await expect(keluar).toBeVisible()
        const box2 = await keluar.boundingBox()
        if (PHASE === 'after') {
          expect(fullyInView(box2!, vp)).toBe(true)
        }

        // Click Keluar -> confirmation dialog -> Cancel -> session remains authenticated.
        await keluar.click()
        const confirm = page.getByTestId('confirm-logout-dialog')
        await expect(confirm).toBeVisible()
        await confirm.getByRole('button', { name: /batal/i }).click()
        await expect(confirm).not.toBeVisible()
        await expect(keluar).toBeVisible()
        await page.screenshot({ path: path.join(SCREEN_DIR, `keluar-after-cancel-${role}-${w}x${h}.png`), animations: 'disabled' })
      })
    }
  }
})

test.describe('F2-UI-07 mobile drawer Keluar preserved', () => {
  for (const w of [390, 320]) {
    test(`drawer Keluar accessible without dashboard scroll @ ${w}px`, async ({ page }) => {
      await page.setViewportSize({ width: w, height: 897 })
      await login(page, 'owner')
      const menu = page.getByRole('button', { name: /buka menu navigasi/i }).first()
      await expect(menu).toBeVisible()
      await menu.click()
      const drawer = page.getByRole('dialog', { name: /menu navigasi/i })
      const keluar = drawer.getByRole('button', { name: /^keluar$|^logout$/i }).first()
      await expect(keluar).toBeVisible()
      await keluar.click()
      const confirm = page.getByTestId('confirm-logout-dialog')
      await expect(confirm).toBeVisible()
      await confirm.getByRole('button', { name: /batal/i }).click()
      await expect(confirm).not.toBeVisible()
    })
  }
})
