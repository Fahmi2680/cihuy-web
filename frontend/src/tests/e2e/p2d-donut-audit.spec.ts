import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { expect, login, test } from "./support";

const phase = process.env.P2D_PHASE === "before" ? "before" : "after";
const evidenceRoot = fileURLToPath(
  new URL("../../../../docs/evidence/UX_P2_D", import.meta.url),
);
const outDir = path.join(evidenceRoot, phase);
fs.mkdirSync(outDir, { recursive: true });

const viewports = [
  { label: "1920x1080", width: 1920, height: 1080 },
  { label: "1440x900", width: 1440, height: 900 },
  { label: "1366x768", width: 1366, height: 768 },
  { label: "768x1024", width: 768, height: 1024 },
  { label: "390x844", width: 390, height: 844 },
  { label: "320x700", width: 320, height: 700 },
];


test.describe("P2-D donut audit", () => {
  test.use({ shift: "owner" });

  for (const viewport of viewports) {
    test(`donut ${viewport.label}`, async ({ page }) => {
      await page.setViewportSize(viewport);
      await login(page, "owner");
      await page.goto("/owner/dashboard");
      await expect(page.getByTestId("report-charts")).toBeVisible();

      const panel = page
        .locator('section[data-testid="report-chart-card"]')
        .filter({
          has: page.getByRole("heading", { name: /Komposisi pembayaran/i }),
        })
        .first();
      await expect(panel).toBeVisible();
      await panel.screenshot({
        path: path.join(outDir, `donut-${viewport.label}.png`),
      });
      await page.screenshot({
        path: path.join(outDir, `dashboard-${viewport.label}.png`),
        fullPage: true,
      });

      const metrics = await panel.evaluate((element) => {
        const panelEl = element as HTMLElement;
        const box = (el: Element) => {
          const r = el.getBoundingClientRect();
          return {
            left: Math.round(r.left * 10) / 10,
            top: Math.round(r.top * 10) / 10,
            right: Math.round(r.right * 10) / 10,
            bottom: Math.round(r.bottom * 10) / 10,
            width: Math.round(r.width * 10) / 10,
            height: Math.round(r.height * 10) / 10,
          };
        };
        const svg = panelEl.querySelector(
          'svg[aria-label*="Komposisi pembayaran" i]',
        );
        const textNodes = Array.from(panelEl.querySelectorAll("*")).filter(
          (node) => {
            const text = (node.textContent ?? "").replace(/\s+/g, " ").trim();
            return (
              text.length > 0 && text.length < 160 && node.children.length === 0
            );
          },
        );
        const text = textNodes
          .map((node) => ({
            tag: node.tagName.toLowerCase(),
            text: (node.textContent ?? "").replace(/\s+/g, " ").trim(),
            box: box(node),
            scrollWidth: node.scrollWidth,
            clientWidth: node.clientWidth,
          }))
          .filter((node) => node.text.length > 0);
        const textIssues = textNodes
          .filter((node) => {
            const style = getComputedStyle(node);
            return (
              (style.overflow === "hidden" ||
                style.textOverflow === "ellipsis") &&
              node.scrollWidth > node.clientWidth + 1
            );
          })
          .map((node) => (node.textContent ?? "").replace(/\s+/g, " ").trim());
        return {
          viewportWidth: window.innerWidth,
          panelText: (panelEl.textContent ?? "").replace(/\s+/g, " ").trim(),
          documentScrollWidth: document.documentElement.scrollWidth,
          documentClientWidth: document.documentElement.clientWidth,
          bodyScrollWidth: document.body.scrollWidth,
          panel: box(panelEl),
          panelScrollWidth: panelEl.scrollWidth,
          panelClientWidth: panelEl.clientWidth,
          panelScrollHeight: panelEl.scrollHeight,
          panelClientHeight: panelEl.clientHeight,
          svg: svg ? box(svg) : null,
          svgViewBox: svg?.getAttribute("viewBox") ?? null,
          text,
          textIssues,
          children: Array.from(panelEl.children).map((child) => ({
            tag: child.tagName.toLowerCase(),
            box: box(child),
            scrollWidth: child.scrollWidth,
            clientWidth: child.clientWidth,
          })),
        };
      });

      fs.writeFileSync(
        path.join(outDir, `donut-${viewport.label}-dom.json`),
        `${JSON.stringify(metrics, null, 2)}\n`,
      );
      if (phase === "after") {
        expect(metrics.panelScrollWidth).toBeLessThanOrEqual(
          metrics.panelClientWidth + 1,
        );
        expect(metrics.textIssues).toEqual([]);
        expect(metrics.documentScrollWidth).toBeLessThanOrEqual(
          metrics.documentClientWidth,
        );
        expect(metrics.bodyScrollWidth).toBeLessThanOrEqual(
          metrics.documentClientWidth,
        );
        expect(metrics.svg).not.toBeNull();
        expect(metrics.svg?.width).toBeGreaterThanOrEqual(220);
        expect(metrics.panelText).toContain("Tunai");
        expect(metrics.panelText).toContain("QRIS");
        expect(metrics.panelText).toContain("Total");
        if (metrics.viewportWidth >= 1024)
          expect(metrics.svg?.width).toBeGreaterThanOrEqual(240);
        if (metrics.viewportWidth >= 768) {
          expect(metrics.svg?.width).toBeLessThanOrEqual(
            metrics.panel.width * 0.6,
          );
        }
      }
    });
  }
});
