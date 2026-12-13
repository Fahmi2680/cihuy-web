// F3-UI-01: identitas login dan sesi yang dipulihkan berasal dari backend fixture asli.
import type { Page } from '@playwright/test'
import { test, expect, login, routeFor, type Role } from './support'
import { captureF3 } from './f3-evidence'

const views = [[1440, 900], [768, 1024], [390, 844], [320, 700]] as const
const longUsers = {
  kasir: 'uji.kAsIrPenanggungJawabOperasionalCabangPlajuTanpaSpasiUntukUji',
  owner: 'uji.oWnErPenanggungJawabOperasionalCabangPlajuTanpaSpasiUntukUji',
}
const api = (page: Page, path: string, method: string) => page.waitForResponse(r =>
  new URL(r.url()).pathname === path && r.request().method() === method && r.ok())
const heading = (page: Page, user: string) => page.getByRole('heading', { level: 1, name: `Selamat datang, ${user}!`, exact: true })
const menu = (page: Page) => page.getByRole('button', { name: 'Buka menu navigasi', exact: true })
const drawer = (page: Page) => page.getByRole('dialog', { name: 'Menu navigasi', exact: true })

async function readyDashboard(page: Page, role: Role, expectedUser: string) {
  const loginResponse = await login(page, role, expectedUser)
  const checkIdentity = async (r: typeof loginResponse) => {
    const { ok, user, role: sessionRole } = await r.json()
    expect({ ok, user, role: sessionRole }).toEqual({ ok: true, user: expectedUser, role })
  }
  await checkIdentity(loginResponse)
  await expect(heading(page, expectedUser)).toBeVisible()
  const [session] = await Promise.all([
    api(page, '/api/session', 'GET'), page.reload(),
  ])
  await checkIdentity(session)
  if (role === 'kasir') await expect(page.getByText(/Kasir:/)).toContainText(expectedUser)
  else await expect(page.getByText(/Dijalankan oleh Owner/)).toContainText(expectedUser)
  await expect(page.getByRole('heading', { name: role === 'kasir' ? 'Shift Pagi' : 'Shift Aktif (Milik Owner)', exact: true })).toBeVisible()
  if (role === 'owner') await expect(page.getByText(/^Diperbarui .+ WIB$/)).toBeVisible()
  await page.evaluate(() => document.fonts.ready.then(() => true))
}

async function checkLayout(page: Page, user: string) {
  const title = heading(page, user)
  await expect(title).toBeInViewport()
  await expect(title).toHaveAttribute('title', `Selamat datang, ${user}!`)
  const layout = await title.evaluate((el: HTMLHeadingElement) => {
    const header = el.closest('header')!
    const root = el.closest('[data-role]')!
    const badge = header.querySelector('[role="status"]')!.getBoundingClientRect()
    const toggle = header.querySelector('button')!.getBoundingClientRect()
    const text = el.getBoundingClientRect()
    const main = root.querySelector('main')!
    const mainRect = main.getBoundingClientRect()
    const offenders = Array.from(document.querySelectorAll('body *')).map((x: any) => {
        const r = x.getBoundingClientRect()
        return { tag: x.tagName, cls: String(x.className).slice(0, 120), right: Math.round(r.right), left: Math.round(r.left), w: Math.round(r.width), text: (x.textContent || '').slice(0, 60) }
      }).filter((o: any) => o.right > mainRect.right + 1 && o.left >= mainRect.left - 1)
    return { pageOverflow: document.documentElement.scrollWidth - innerWidth,
      panelOverflow: Math.max(0, main.scrollWidth - main.clientWidth),
      offenders: offenders.slice(0, 25),
      panelRightOverflow: Math.max(0, mainRect.right - mainRect.left - main.clientWidth),
      rootRightOverflow: 0,
      textWidth: text.width, textRight: text.right, textLeft: text.left,
      toggleWidth: toggle.width, toggleRight: toggle.right, badgeLeft: badge.left, badgeRight: badge.right }
  })
  expect(layout.pageOverflow, 'halaman tidak bergeser horizontal').toBeLessThanOrEqual(1)
  expect(layout.panelOverflow, 'area dashboard tidak bergeser horizontal: ' + JSON.stringify(layout.offenders)).toBeLessThanOrEqual(1)
  if (layout.panelOverflow > 1) console.log('DIAG_OFFENDERS', JSON.stringify(layout.offenders))
  expect(layout.panelRightOverflow, 'area konten dashboard tidak melebihi lebarnya').toBeLessThanOrEqual(1)

  expect(layout.textWidth).toBeGreaterThan(0)
  expect(layout.textRight).toBeLessThanOrEqual(layout.badgeLeft + 1)
  expect(layout.badgeRight).toBeLessThanOrEqual(page.viewportSize()!.width + 1)
  if (page.viewportSize()!.width < 1024) {
    await expect(menu(page)).toBeInViewport()
    expect(layout.toggleWidth, 'nama tidak boleh menyusutkan tombol menu').toBeGreaterThanOrEqual(40)
    expect(layout.toggleRight).toBeLessThanOrEqual(layout.textLeft + 1)
  } else {
    await expect(menu(page)).toBeHidden()
    await expect(page.locator('#app-sidebar').getByRole('button', { name: 'Keluar', exact: true })).toBeInViewport()
  }
}

async function checkNavigationAndLogout(page: Page, role: Role, user: string) {
  const mobile = page.viewportSize()!.width < 1024
  const nav = mobile ? drawer(page) : page.locator('#app-sidebar')
  if (mobile) {
    await menu(page).click()
    await expect(nav).toBeInViewport()
    await nav.getByRole('button', { name: 'Tutup menu', exact: true }).click()
    await expect(drawer(page)).toHaveCount(0)
    await menu(page).click()
  } else { await expect(drawer(page)).toHaveCount(0) }
  await expect(nav.getByRole('link', { name: 'Dashboard', exact: true })).toHaveAttribute('href', routeFor(role))
  const exit = nav.getByRole('button', { name: 'Keluar', exact: true })
  const confirm = page.getByTestId('confirm-logout-dialog')
  await exit.click()
  await expect(confirm.getByRole('heading', { name: 'Konfirmasi Keluar', exact: true })).toBeVisible()
  await confirm.getByRole('button', { name: 'Batal', exact: true }).click()
  await expect(confirm).toHaveCount(0)
  await expect(page).toHaveURL(new RegExp(`${routeFor(role)}$`))
  if (mobile) await nav.getByRole('button', { name: 'Tutup menu', exact: true }).click()
  await expect(heading(page, user)).toBeInViewport()
  if (mobile) await menu(page).click()
  await exit.click()
  const [logout] = await Promise.all([api(page, '/api/logout', 'POST'), confirm.getByRole('button', { name: 'Keluar', exact: true }).click()])
  expect(logout.status()).toBe(200)
  await expect(page).toHaveURL(/\/login$/)
  await page.goto(routeFor(role))
  await expect(page).toHaveURL(/\/login$/)
  await expect(page.getByRole('button', { name: 'Masuk', exact: true })).toBeVisible()
  await expect(page.getByRole('heading', { name: /^Selamat datang,/ })).toHaveCount(0)
}

for (const role of ['kasir', 'owner'] as const) {
  test.describe(`F3-UI-01 greeting (${role})`, () => {
    test.use({ shift: role })
    for (const [width, height] of views) {
      test(`identitas eksak, navigasi dan logout pada ${width}px`, async ({ page }) => {
        await page.setViewportSize({ width, height })
        const user = `e2e.${role}`
        await readyDashboard(page, role, user)
        await checkLayout(page, user)
        await captureF3(page, 'sapaan', `greeting-${role}-${width}`)
        await checkNavigationAndLogout(page, role, user)
      })
    }
  })
  test.describe(`F3-UI-01 nama panjang (${role})`, () => {
    test.use({ shift: role, users: longUsers })
    test('identitas panjang dari server pada keempat lebar', async ({ page }) => {
      const user = longUsers[role]
      await readyDashboard(page, role, user)
      for (const [width, height] of views) {
        await page.setViewportSize({ width, height })
        await checkLayout(page, user)
        await captureF3(page, 'sapaan', `panjang-${role}-${width}`)
        if (width < 1024) {
          await menu(page).click()
          await expect(drawer(page).getByRole('link', { name: 'Dashboard', exact: true })).toBeInViewport()
          await drawer(page).getByRole('button', { name: 'Tutup menu', exact: true }).click()
          await expect(drawer(page)).toHaveCount(0)
        }
      }
    })
  })
}