import path from 'node:path'
import { expect, type Page } from '@playwright/test'

const runRoot = process.env.BB_RUN_ROOT

if (!runRoot) {
  throw new Error('BB_RUN_ROOT environment variable is required')
}

export const RUN_ROOT = runRoot
export const SHOTS = path.join(RUN_ROOT, 'screenshots')

export function requiredEnv(name: string): string {
  const value = process.env[name]
  if (!value) throw new Error(`${name} environment variable is required`)
  return value
}

export function testPassword(): string {
  return requiredEnv('BB_TEST_PASSWORD')
}

export async function login(page: Page, role: 'owner' | 'kasir') {
  await page.goto('/login')
  await page.getByLabel(/username/i).fill(role)
  await page.getByRole('textbox', { name: 'Kata Sandi' }).fill(testPassword())
  await page.getByRole('button', { name: /^masuk$/i }).click()
  await page.waitForURL((url) =>
    role === 'owner' ? url.pathname === '/owner/dashboard' : url.pathname === '/dashboard',
  )
}

export async function logout(page: Page) {
  await page.getByRole('button', { name: /^keluar$|^logout$/i }).first().click()
  const dialog = page.getByTestId('confirm-logout-dialog')
  await expect(dialog).toBeVisible()
  await dialog.getByRole('button', { name: /keluar|logout/i }).click()
  await page.waitForURL((url) => url.pathname === '/login')
}

export async function shot(page: Page, id: string, phase: 'BEFORE' | 'PROCESS' | 'AFTER', fullPage = false) {
  await page.evaluate(() => document.fonts.ready)
  await page.waitForTimeout(250)
  await page.screenshot({
    path: path.join(SHOTS, `${id}_${phase}.png`),
    fullPage,
  })
}

export async function evidence(
  page: Page,
  id: string,
  phases: Array<'BEFORE' | 'PROCESS' | 'AFTER'> = ['BEFORE', 'AFTER'],
  fullPage = false,
) {
  for (const phase of phases) await shot(page, id, phase, fullPage)
}

async function ensureKasirOpen(page: Page) {
  if (page.url() === 'about:blank') await login(page, 'kasir')
  await page.goto('/inventory/open')
  if (new URL(page.url()).pathname === '/login') {
    await login(page, 'kasir')
    await page.goto('/inventory/open')
  }
}


export async function openKasirShift(page: Page) {
  await ensureKasirOpen(page)
  const form = page.getByTestId('open-incoming')
  const active = page.getByText(/Masih ada shift aktif/)
  await expect(form.or(active).first()).toBeVisible({ timeout: 15_000 })
  if (await active.isVisible()) {
    await expect(page.getByText(/Shift Aktif/).first()).toBeVisible()
    return
  }
  if (await form.isVisible()) {
    await expect(page.getByRole('heading', { name: 'Buka Shift' })).toBeVisible()
    await page.getByTestId('open-incoming').fill('0')
    await page.getByTestId('open-physical').fill('1019')
    await page.getByTestId('open-physical-6').fill('841')
    await page.getByTestId('open-physical-7').fill('1235')
    await page.getByTestId('open-physical-8').fill('1306')
    await page.getByTestId('open-physical-14').fill('1396')
    const openBB = page.getByTestId('open-physical-15')
    if (await openBB.count()) await openBB.fill('0')
    await page.getByTestId('open-float').fill('150000')
    await page.getByRole('button', { name: 'Buka Shift' }).click()
    await expect(page.getByText(/Shift berhasil dibuka/)).toBeVisible()
  }
}

async function ensureKasirClose(page: Page) {
  if (page.url() === 'about:blank') await login(page, 'kasir')
  await page.goto('/inventory/close')
  if (new URL(page.url()).pathname === '/login') {
    await login(page, 'kasir')
    await page.goto('/inventory/close')
  }
}

export async function closeKasirShift(page: Page) {
  await ensureKasirClose(page)
  await expect(page.getByRole('heading', { name: 'Tutup Shift' })).toBeVisible()
  await page.getByLabel('Stok fisik Stok Gabungan Dimsum').fill('1019')
  await page.getByLabel('Stok fisik Es Teh Manis').fill('841')
  await page.getByLabel('Stok fisik Dimsum Ayam').fill('1235')
  await page.getByLabel('Stok fisik Dimsum Udang').fill('1306')
  await page.getByLabel('Stok fisik Dimsum Keju Lumer').fill('1396')
  const bbProduct = page.getByLabel('Stok fisik BB Test Produk')
  if (await bbProduct.count()) await bbProduct.fill('0')
  const expectedCard = page.locator('article', { hasText: 'Expected kas' }).first()
  const expectedText = await expectedCard.innerText().catch(() => '')
  const expectedMatch = expectedText.match(/Rp\s*([\d.,]+)/)
  const deposit = expectedMatch ? expectedMatch[1].replace(/[.,]/g, '') : '0'
  await page.getByTestId('close-expenses').fill('0')
  await page.getByTestId('close-deposit').fill(deposit)
  await page.getByRole('button', { name: 'Tutup Shift' }).click()
  const dialog = page.getByTestId('confirm-close-dialog')
  await expect(dialog).toBeVisible()
  await dialog.getByRole('button', { name: 'Confirm' }).click()
  await expect(page.getByText(/Shift ditutup/)).toBeVisible()
}

export async function addProduct(page: Page, name: string, qty = 1) {
  const button = page.getByRole('button', { name: new RegExp(name) }).first()
  await button.click()
  if (qty > 1) {
    const plus = page.getByLabel(`Tambah ${name}`).first()
    for (let index = 1; index < qty; index += 1) await plus.click()
  }
}

export async function payCash(page: Page, received: number) {
  await page.getByRole('button', { name: 'Tunai', exact: true }).click()
  await page.getByLabel('Uang diterima').fill(String(received))
  await page.getByRole('checkbox', { name: /Pembayaran tunai sudah diterima/i }).check()
  await page.getByRole('button', { name: 'Bayar & simpan' }).click()
  await expect(page.getByRole('heading', { name: 'Struk Digital' })).toBeVisible()
}

export async function payQris(page: Page) {
  await page.getByRole('button', { name: 'QRIS', exact: true }).click()
  await page.getByRole('checkbox', { name: /Konfirmasi QRIS melalui merchant/i }).check()
  await page.getByRole('button', { name: 'Bayar & simpan' }).click()
  await expect(page.getByRole('heading', { name: 'Struk Digital' })).toBeVisible()
}

export async function payCombination(page: Page, qris: number, cash: number) {
  await page.getByRole('button', { name: 'Kombinasi', exact: true }).click()
  await page.getByLabel('Nominal QRIS kombinasi').fill(String(qris))
  await page.getByLabel('Uang tunai kombinasi').fill(String(cash))
  await page.getByRole('checkbox', { name: /Konfirmasi QRIS melalui merchant/i }).check()
  await page.getByRole('button', { name: 'Bayar & simpan' }).click()
  await expect(page.getByRole('heading', { name: 'Struk Digital' })).toBeVisible()
}