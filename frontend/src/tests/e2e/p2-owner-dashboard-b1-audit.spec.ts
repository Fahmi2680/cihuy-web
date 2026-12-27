import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { expect, login, test } from './support'

test.use({ shift: 'owner' })

const phase = process.env.P2_B1_PHASE === 'before' ? 'before' : 'after'
const evidenceRoot = fileURLToPath(
  new URL('../../../../docs/evidence/UX_P2_B1/', import.meta.url),
)

const viewports = [
  { label: '1920x1080', width: 1920, height: 1080 },
  { label: '1440x900', width: 1440, height: 900 },
  { label: '1366x768', width: 1366, height: 768 },
  { label: '768x1024', width: 768, height: 1024 },
  { label: '390x844', width: 390, height: 844 },
  { label: '320x700', width: 320, height: 700 },
]

const sectionViews = [
  { key: 'chart', title: 'Tren Penjualan 7 Hari Terakhir', tag: 'article' },
  { key: 'payment', title: 'Metode Pembayaran', tag: 'article' },
  { key: 'products', title: 'Produk terlaris', tag: 'section' },
  { key: 'sales-today', title: 'Penjualan Hari Ini', tag: 'section' },
  { key: 'recent', title: 'Transaksi Terbaru', tag: 'section' },
]

test.describe('P2-B1 owner dashboard layout refinement', () => {
  for (const viewport of viewports) {
    test(`${viewport.label} layout and sections`, async ({ page }) => {
      const outDir = path.join(evidenceRoot, phase, viewport.label)
      fs.mkdirSync(outDir, { recursive: true })
      await page.setViewportSize({
        width: viewport.width,
        height: viewport.height,
      })
      await login(page, 'owner')

      await expect(
        page.getByRole('heading', {
          name: 'Shift Aktif (Milik Owner)',
          exact: true,
        }),
      ).toBeVisible()
      await expect(page.getByTestId('report-charts')).toBeVisible()
      await expect(
        page.getByRole('heading', { name: 'Penjualan Hari Ini', exact: true }),
      ).toBeVisible()
      await expect(
        page.getByRole('region', { name: 'Transaksi Terbaru' }),
      ).toBeVisible()

      await page.screenshot({
        path: path.join(outDir, 'dashboard-top.png'),
        clip: { x: 0, y: 0, width: viewport.width, height: viewport.height },
      })
      await page.screenshot({
        path: path.join(outDir, 'full-page.png'),
        fullPage: true,
      })

      for (const view of sectionViews) {
        const locator = page
          .locator(view.tag)
          .filter({
            has: page.getByRole('heading', { name: view.title, exact: true }),
          })
          .first()
        await expect(locator).toBeVisible()
        await locator.screenshot({
          path: path.join(outDir, `${view.key}.png`),
        })
      }

      const metrics = await page.evaluate(() => {
        const rect = (el: Element) => {
          const r = el.getBoundingClientRect()
          return {
            left: r.left,
            top: r.top,
            right: r.right,
            bottom: r.bottom,
            width: r.width,
            height: r.height,
          }
        }
        const find = (tag: string, title: string) =>
          Array.from(document.querySelectorAll(tag)).find((el) => {
            const heading = el.querySelector('h1,h2,h3,h4')
            return heading?.textContent?.trim() === title
          })
        const panel = (el: Element | null | undefined) => {
          if (!el) return null
          const r = rect(el)
          const s = getComputedStyle(el)
          const pl = parseFloat(s.paddingLeft) || 0
          const pr = parseFloat(s.paddingRight) || 0
          const pt = parseFloat(s.paddingTop) || 0
          const pb = parseFloat(s.paddingBottom) || 0
          const nodes = Array.from(el.querySelectorAll('*')).filter((n) => {
            const b = n.getBoundingClientRect()
            return b.width > 0 && b.height > 0
          })
          const content = nodes.length
            ? {
                left: Math.min(
                  ...nodes.map((n) => n.getBoundingClientRect().left),
                ),
                right: Math.max(
                  ...nodes.map((n) => n.getBoundingClientRect().right),
                ),
                top: Math.min(
                  ...nodes.map((n) => n.getBoundingClientRect().top),
                ),
                bottom: Math.max(
                  ...nodes.map((n) => n.getBoundingClientRect().bottom),
                ),
              }
            : null
          const textIssues: string[] = []
          for (const n of nodes) {
            const ns = getComputedStyle(n)
            if (
              (ns.overflow === 'hidden' || ns.textOverflow === 'ellipsis') &&
              n.scrollWidth > n.clientWidth + 1
            ) {
              textIssues.push(`<${n.tagName.toLowerCase()}>`)
            }
          }
          const childItems = Array.from(el.children).map((child) => {
            const cr = rect(child)
            const cs = getComputedStyle(child)
            return {
              tag: child.tagName.toLowerCase(),
              box: cr,
              display: cs.display,
              flex: cs.flex,
              justifyContent: cs.justifyContent,
              alignItems: cs.alignItems,
              padding: cs.padding,
              gap: cs.gap,
            }
          })
          const maxChildGap = childItems
            .slice(1)
            .reduce(
              (max, child, index) =>
                Math.max(max, child.box.top - childItems[index].box.bottom),
              0,
            )
          return {
            box: r,
            children: childItems,
            maxChildGap,
            style: {
              display: s.display,
              gridTemplateColumns: s.gridTemplateColumns,
              gap: s.gap,
              padding: s.padding,
              maxWidth: s.maxWidth,
              overflowX: s.overflowX,
              overflowY: s.overflowY,
            },
            content,
            empty: content
              ? {
                  horizontal: Math.max(
                    0,
                    r.width - pl - pr - (content.right - content.left),
                  ),
                  vertical: Math.max(
                    0,
                    r.height - pt - pb - (content.bottom - content.top),
                  ),
                }
              : null,
            scrollWidth: el.scrollWidth,
            clientWidth: el.clientWidth,
            scrollHeight: el.scrollHeight,
            clientHeight: el.clientHeight,
            textIssues,
          }
        }

        const chart = find('article', 'Tren Penjualan 7 Hari Terakhir')
        const payment = find('article', 'Metode Pembayaran')
        const grid = chart?.parentElement ?? undefined
        const reportCharts = document.querySelector(
          '[data-testid="report-charts"]',
        )
        const frames = Array.from(
          document.querySelectorAll('[data-testid="report-chart-card"]'),
        )
        const salesToday = find('section', 'Penjualan Hari Ini')
        const recent = document.querySelector(
          '[aria-label="Transaksi Terbaru"]',
        )
        const products = find('section', 'Produk terlaris')

        return {
          viewport: { width: window.innerWidth, height: window.innerHeight },
          documentScrollWidth: document.documentElement.scrollWidth,
          bodyScrollWidth: document.body.scrollWidth,
          main: panel(document.querySelector('main')),
          metricsGrid: panel(
            document.querySelector('[aria-label="Metrik Utama Bisnis"]'),
          ),
          chartPaymentGrid: grid ? panel(grid) : null,
          chartPanel: panel(chart),
          paymentPanel: panel(payment),
          reportCharts: panel(reportCharts),
          productsPanel: panel(products),
          salesTodayPanel: panel(salesToday),
          recentPanel: panel(recent),
          chartFrames: frames.map(panel),
          metricsCards: Array.from(
            document.querySelectorAll(
              '[aria-label="Metrik Utama Bisnis"] article',
            ),
          ).map(panel),
        }
      })

      fs.writeFileSync(
        path.join(outDir, 'dom.json'),
        JSON.stringify(metrics, null, 2),
      )

      if (phase === 'before') {
        test.info().annotations.push({ type: 'phase', description: phase })
        return
      }

      expect(metrics.metricsGrid?.box.width).toBeGreaterThan(0)
      expect(metrics.metricsCards).toHaveLength(6)
      expect(metrics.main?.style.maxWidth).toBe('1280px')
      expect(metrics.documentScrollWidth).toBeLessThanOrEqual(
        metrics.viewport.width,
      )
      expect(metrics.bodyScrollWidth).toBeLessThanOrEqual(
        metrics.viewport.width,
      )
      expect(metrics.chartPanel?.textIssues).toEqual([])
      expect(metrics.paymentPanel?.textIssues).toEqual([])
      expect(metrics.reportCharts?.textIssues).toEqual([])
      expect(metrics.salesTodayPanel?.textIssues).toEqual([])
      expect(metrics.recentPanel?.textIssues).toEqual([])
      expect(metrics.productsPanel?.textIssues).toEqual([])
      expect(metrics.chartPanel?.maxChildGap).toBeLessThanOrEqual(64)
      expect(metrics.paymentPanel?.maxChildGap).toBeLessThanOrEqual(64)
      expect(metrics.salesTodayPanel?.maxChildGap).toBeLessThanOrEqual(64)
      expect(metrics.recentPanel?.maxChildGap).toBeLessThanOrEqual(64)
      if (viewport.width >= 1024) {
        expect(metrics.chartPanel?.box.width).toBeGreaterThanOrEqual(
          (metrics.metricsGrid?.box.width ?? 0) - 2,
        )
        expect(metrics.paymentPanel?.box.height).toBeLessThan(600)
        expect(metrics.salesTodayPanel?.box.height).toBeLessThan(600)
      }
    })
  }
})
