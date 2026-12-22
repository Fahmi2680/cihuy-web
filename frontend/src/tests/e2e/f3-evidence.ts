import { mkdir } from 'node:fs/promises'
import path from 'node:path'
import type { Locator, Page } from '@playwright/test'
import { frontend, test } from './support'

/** Regresi biasa tidak menimpa bukti terkurasi atau bukti F2/preflight. */
export async function captureF3(page: Page, group: 'sapaan' | 'stitch', name: string, region?: Locator) {
  const filename = `${name}.png`
  const target = process.env.CIHUY_F3_CAPTURE === '1'
    ? path.join(frontend, '../.local/playwright/screenshots/f3-ui-verifikasi', group, filename)
    : test.info().outputPath(group, filename)
  await mkdir(path.dirname(target), { recursive: true })
  await page.evaluate(() => document.fonts.ready.then(() => true))
  // The AppShell scrolls internally: capture the visible viewport or the requested
  // live section, not an off-screen form hidden below a fullPage screenshot.
  await (region ?? page).screenshot({ path: target, animations: 'disabled' })
}
