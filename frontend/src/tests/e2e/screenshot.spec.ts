import path from 'node:path'
import { mkdir } from 'node:fs/promises'
import { test, expect, login, frontend, type Role } from './support'

// Setiap tes memeriksa data dari backend fixture asli sebelum mengambil gambar.
interface Scene { name: string; role: Role | null; shift: Role | 'none'; heading?: RegExp }
const scenes: Scene[] = [
  { name: 'login', role: null, shift: 'none' },
  { name: 'cashier-no-shift', role: 'kasir', shift: 'none', heading: /^Belum Ada Shift Aktif$/ },
  { name: 'cashier-own-shift', role: 'kasir', shift: 'kasir', heading: /^Shift Pagi$/ },
  { name: 'owner-no-shift', role: 'owner', shift: 'none', heading: /^Status Shift: Belum Ada Shift Aktif$/ },
  { name: 'owner-own-shift', role: 'owner', shift: 'owner', heading: /^Shift Aktif \(Milik Owner\)$/ },
  { name: 'other-operator-shift', role: 'kasir', shift: 'owner', heading: /^Shift Aktif Dijalankan Operator Lain$/ },
]
const views = [[1440,'desktop-1440'],[768,'tablet-768'],[390,'mobile-390'],[320,'mobile-320']] as const
const target = path.join(process.env.CIHUY_E2E_SCREEN_DIR || path.join(frontend, 'test-results'), 'f2-screenshots')
for (const scene of scenes) {
  test.describe(scene.name, () => {
    test.use({ shift: scene.shift })
    for (const [width, name] of views) {
      test(`at ${name}`, async ({ page }) => {
        await page.setViewportSize({ width, height: 900 })
        if (scene.role) {
          const response = page.waitForResponse(r => new URL(r.url()).pathname === '/api/state' && r.request().method() === 'POST')
          await login(page, scene.role)
          const res = await response
          expect(res.status()).toBe(200)
          expect(await res.json()).toMatchObject({ ok: true, role: scene.role, branch: 'PLAJU', stock: 136,
            shift_state: scene.shift === 'none' ? 'none' : scene.shift === scene.role ? 'own' : 'other' })
          await expect(page.getByRole('heading', { name: scene.heading! })).toBeVisible()
        } else {
          await page.goto('/login')
          await expect(page.getByRole('button', { name: /^Masuk$/i })).toBeVisible()
        }
        await page.evaluate(() => document.fonts.ready.then(() => true))
        await mkdir(target, { recursive: true })
        await page.screenshot({ path: path.join(target, `${scene.name}-${name}.png`), fullPage: true, animations: 'disabled' })
      })
    }
  })
}
