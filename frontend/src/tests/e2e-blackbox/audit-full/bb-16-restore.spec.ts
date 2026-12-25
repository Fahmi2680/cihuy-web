import { expect, test } from '@playwright/test'
import fs from 'node:fs'
import path from 'node:path'
import { evidence, login } from './bb-helpers'

test.describe('BB-16 restore ke database sementara', () => {
  test('BB-16-001 pilih backup dan restore ke path terpisah', async ({ page }) => {
    await login(page, 'owner')
    await page.goto('/owner/backup')
    await expect(page.getByRole('heading', { name: 'Backup & Recovery' })).toBeVisible()
    await page.getByRole('button', { name: 'Pilih' }).first().click()
    const target = process.env.BB_RESTORE_TARGET
      ?? path.resolve(process.cwd(), '..', '.local/testing/BB-20261221-01/db/backup/restore-test.sqlite')
    if (fs.existsSync(target)) fs.unlinkSync(target)
    await page.getByLabel('Path target (.sqlite, bukan database operasional)').fill(target)
    await evidence(page, 'BB-16-001', ['BEFORE'])
    await page.getByRole('button', { name: 'Restore & smoke test' }).click()
    await expect(page.getByText('Restore selesai dan smoke test lulus.')).toBeVisible({ timeout: 30_000 })
    expect(fs.existsSync(target)).toBe(true)
    expect(fs.statSync(target).size).toBeGreaterThan(0)
    await evidence(page, 'BB-16-001', ['AFTER'])
  })
})