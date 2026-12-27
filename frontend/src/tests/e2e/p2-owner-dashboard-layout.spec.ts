import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { expect, login, test } from './support'

test.use({ shift: 'owner' })

const phase = process.env.P2_B_PHASE === 'before' ? 'before' : 'after'
const evidenceDir = fileURLToPath(new URL('../../../../docs/evidence/UX_P2_B/', import.meta.url))

const viewports = [
  { label: '1920x1080', width: 1920, height: 1080, columns: 3 },
  { label: '1440x900', width: 1440, height: 900, columns: 3 },
  { label: '1366x768', width: 1366, height: 768, columns: 3 },
  { label: '768x1024', width: 768, height: 1024, columns: 2 },
  { label: '390x844', width: 390, height: 844, columns: 1 },
  { label: '320x700', width: 320, height: 700, columns: 1 },
]

function normalize(value: string | null | undefined): string {
  return (value ?? '').replace(/\s+/g, ' ').trim()
}

test.describe('P2-B owner dashboard six-card grid', () => {
  for (const viewport of viewports) {
    test(`layout ${viewport.label}`, async ({ page }) => {
      fs.mkdirSync(evidenceDir, { recursive: true })
      await page.setViewportSize({ width: viewport.width, height: viewport.height })
      await login(page, 'owner')

      const region = page.locator('section[aria-label="Metrik Utama Bisnis"]')
      await expect(region).toBeVisible()
      await expect(region.locator('article')).toHaveCount(6)

      const firstValue = region.locator('article').first().locator('p.font-headline')
      await expect.poll(async () => normalize(await firstValue.textContent()), { timeout: 5000 }).not.toBe('Tidak tersedia')

      const evidenceName = `${phase}-${viewport.label}`
      await page.screenshot({ path: path.join(evidenceDir, `${evidenceName}-full.png`), fullPage: true })

      const metrics = await region.evaluate((sectionElement) => {
        const section = sectionElement as HTMLElement
        const norm = (value: string | null | undefined) => (value ?? '').replace(/\s+/g, ' ').trim()
        const cards = Array.from(section.querySelectorAll('article')) as HTMLElement[]
        const rect = (el: HTMLElement) => {
          const r = el.getBoundingClientRect()
          return { left: r.left, top: r.top, right: r.right, bottom: r.bottom, width: r.width, height: r.height }
        }
        const overlapArea = (a: ReturnType<typeof rect>, b: ReturnType<typeof rect>) =>
          Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left)) *
          Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top))
        const overlaps: string[] = []
        for (let i = 0; i < cards.length; i += 1) {
          for (let j = i + 1; j < cards.length; j += 1) {
            if (overlapArea(rect(cards[i]), rect(cards[j])) > 1) {
              overlaps.push(`card-${i + 1} overlaps card-${j + 1}`)
            }
          }
        }

        const textIssues: string[] = []
        for (const [index, card] of cards.entries()) {
          if (card.scrollWidth > card.clientWidth + 1) {
            textIssues.push(`card-${index + 1} horizontal overflow: ${card.scrollWidth} > ${card.clientWidth}`)
          }
          for (const node of Array.from(card.querySelectorAll('*'))) {
            const style = getComputedStyle(node)
            if ((style.overflow === 'hidden' || style.textOverflow === 'ellipsis') && node.scrollWidth > node.clientWidth + 1) {
              textIssues.push(`card-${index + 1} clipped text at <${node.tagName.toLowerCase()}>`)
            }
          }
        }

        return {
          gridTemplateColumns: getComputedStyle(section).gridTemplateColumns,
          gridColumns: getComputedStyle(section).gridTemplateColumns.split(/\s+/).filter(Boolean).length,
          cards: cards.map((card) => {
            const rectValue = rect(card)
            return {
              label: norm(card.querySelector('header span')?.textContent),
              value: norm(card.querySelector('p.font-headline')?.textContent),
              subtext: norm(card.querySelector('p.font-body')?.textContent),
              box: rectValue,
            }
          }),
          overlaps,
          textIssues,
          viewport: { width: window.innerWidth, height: window.innerHeight },
          documentScrollWidth: document.documentElement.scrollWidth,
          bodyScrollWidth: document.body.scrollWidth,
        }
      })

      fs.writeFileSync(path.join(evidenceDir, `${evidenceName}-layout.json`), JSON.stringify(metrics, null, 2))

      if (phase === 'before') {
        // Baseline evidence only: the failing 5+1 grid is recorded before the fix.
        test.info().annotations.push({ type: 'phase', description: phase })
        return
      }

      expect(metrics.gridColumns).toBe(viewport.columns)
      expect(metrics.cards).toHaveLength(6)
      expect(metrics.overlaps).toEqual([])
      expect(metrics.textIssues).toEqual([])
      expect(metrics.documentScrollWidth).toBeLessThanOrEqual(metrics.viewport.width)
      expect(metrics.bodyScrollWidth).toBeLessThanOrEqual(metrics.viewport.width)
    })
  }
})