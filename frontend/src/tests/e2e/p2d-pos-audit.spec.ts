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

test.describe("P2-D POS audit", () => {
  test.use({ shift: "kasir" });

  for (const viewport of viewports) {
    test(`pos ${viewport.label}`, async ({ page }) => {
      await page.setViewportSize(viewport);
      await login(page, "kasir");
      await page.goto("/pos");
      await expect(
        page.getByRole("heading", { name: "Katalog produk" }),
      ).toBeVisible();

      await page.screenshot({
        path: path.join(outDir, `pos-empty-${viewport.label}.png`),
        fullPage: true,
      });
      const empty = await page.locator("main").evaluate((main) => {
        const mainEl = main as HTMLElement;
        const grid = mainEl.querySelector(
          'section[aria-label="Katalog produk"]',
        );
        const aside = mainEl.querySelector(
          'aside[aria-label="Keranjang dan pembayaran"]',
        );
        const box = (el: Element | null) => {
          if (!el) return null;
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
        const cards = grid ? Array.from(grid.querySelectorAll("button")) : [];
        return {
          main: box(mainEl),
          grid: box(grid),
          aside: box(aside),
          documentScrollWidth: document.documentElement.scrollWidth,
          documentClientWidth: document.documentElement.clientWidth,
          cardCount: cards.length,
          cards: cards.slice(0, 4).map((card) => ({
            text: (card.textContent ?? "")
              .replace(/\s+/g, " ")
              .trim()
              .slice(0, 180),
            box: box(card),
            scrollWidth: card.scrollWidth,
            clientWidth: card.clientWidth,
          })),
          cartEmpty: aside?.textContent?.includes("Keranjang kosong") ?? false,
        };
      });
      fs.writeFileSync(
        path.join(outDir, `pos-empty-${viewport.label}-dom.json`),
        `${JSON.stringify(empty, null, 2)}\n`,
      );

      const firstCard = page
        .locator('section[aria-label="Katalog produk"] button')
        .first();
      await expect(firstCard).toBeVisible();
      await firstCard.click();
      await expect(page.getByText("Subtotal (estimasi)")).toBeVisible();

      const secondCard = page
        .locator('section[aria-label="Katalog produk"] button')
        .nth(1);
      if (await secondCard.isVisible().catch(() => false)) {
        await secondCard.click();
        await expect(page.getByText("Subtotal (estimasi)")).toBeVisible();
      }

      const firstItemPlus = page
        .getByRole("button", { name: "Tambah Dimsum Mentai" })
        .first();
      await expect(firstItemPlus).toBeVisible();
      await firstItemPlus.click();
      await firstItemPlus.click();
      await expect(
        page.locator('aside[aria-label="Keranjang dan pembayaran"]'),
      ).toContainText(/×\s*3/);
      await page.screenshot({
        path: path.join(outDir, `pos-filled-${viewport.label}.png`),
        fullPage: true,
      });

      const cartAside = page.locator(
        'aside[aria-label="Keranjang dan pembayaran"]',
      );
      const totalFromAside = async () => {
        const text = await cartAside
          .getByText("Total server nanti")
          .locator("xpath=following-sibling::span")
          .first()
          .innerText();
        return Number(text.replace(/[^\d]/g, ""));
      };
      const changeFromAside = async () => {
        const text = await cartAside
          .getByText("Kembalian")
          .locator("xpath=following-sibling::span")
          .first()
          .innerText();
        return Number(text.replace(/[^\d]/g, ""));
      };

      const total = await totalFromAside();
      await page.getByLabel("Uang diterima").fill("10000000");
      await expect(page.getByLabel("Uang diterima")).toHaveValue("10.000.000");
      expect(await changeFromAside()).toBe(10_000_000 - total);

      const payButton = page.getByRole("button", { name: /Bayar & simpan/ });
      await page.getByRole("button", { name: "QRIS", exact: true }).click();
      await expect(
        page.getByText("Konfirmasi QRIS melalui merchant"),
      ).toBeVisible();
      await expect(payButton).toBeDisabled();
      await page.getByRole("checkbox").check();
      await expect(payButton).toBeEnabled();
      expect(await changeFromAside()).toBe(0);

      const half = Math.floor(total / 2);
      await page
        .getByRole("button", { name: "Kombinasi", exact: true })
        .click();
      await page.getByLabel("Nominal QRIS kombinasi").fill(String(half));
      await page.getByLabel("Uang tunai kombinasi").fill(String(total - half));
      await expect(page.getByText("Total pembayaran kurang")).toHaveCount(0);
      await expect(payButton).toBeDisabled();
      await page.getByRole("checkbox").check();
      await expect(payButton).toBeEnabled();
      expect(await changeFromAside()).toBe(0);

      await page.screenshot({
        path: path.join(outDir, `pos-payment-${viewport.label}.png`),
        fullPage: true,
      });
      const filled = await page.locator("main").evaluate((main) => {
        const mainEl = main as HTMLElement;
        const grid = mainEl.querySelector(
          'section[aria-label="Katalog produk"]',
        );
        const aside = mainEl.querySelector(
          'aside[aria-label="Keranjang dan pembayaran"]',
        );
        const box = (el: Element | null) => {
          if (!el) return null;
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
        const cards = grid ? Array.from(grid.querySelectorAll("button")) : [];
        const cartItems = aside
          ? Array.from(
              aside.querySelectorAll("div.flex.items-start.justify-between"),
            ).slice(0, 8)
          : [];
        const issues: string[] = [];
        for (const card of cards) {
          if (card.scrollWidth > card.clientWidth + 1)
            issues.push(`card ${card.scrollWidth}>${card.clientWidth}`);
        }
        return {
          main: box(mainEl),
          grid: box(grid),
          aside: box(aside),
          documentScrollWidth: document.documentElement.scrollWidth,
          documentClientWidth: document.documentElement.clientWidth,
          cardCount: cards.length,
          cards: cards.slice(0, 4).map((card) => ({
            text: (card.textContent ?? "")
              .replace(/\s+/g, " ")
              .trim()
              .slice(0, 220),
            box: box(card),
            scrollWidth: card.scrollWidth,
            clientWidth: card.clientWidth,
          })),
          cartItems: cartItems.map((item) => ({
            text: (item.textContent ?? "")
              .replace(/\s+/g, " ")
              .trim()
              .slice(0, 200),
            box: box(item),
          })),
          cardIssues: issues,
          cartEmpty: aside?.textContent?.includes("Keranjang kosong") ?? false,
        };
      });
      fs.writeFileSync(
        path.join(outDir, `pos-filled-${viewport.label}-dom.json`),
        `${JSON.stringify(filled, null, 2)}\n`,
      );

      const cashBox = await page
        .getByLabel("Uang tunai kombinasi")
        .evaluate((el) => {
          const r = el.getBoundingClientRect();
          return {
            left: Math.round(r.left * 10) / 10,
            top: Math.round(r.top * 10) / 10,
            right: Math.round(r.right * 10) / 10,
            bottom: Math.round(r.bottom * 10) / 10,
            width: Math.round(r.width * 10) / 10,
            height: Math.round(r.height * 10) / 10,
          };
        });
      const qrisBox = await page
        .getByLabel("Nominal QRIS kombinasi")
        .evaluate((el) => {
          const r = el.getBoundingClientRect();
          return {
            left: Math.round(r.left * 10) / 10,
            top: Math.round(r.top * 10) / 10,
            right: Math.round(r.right * 10) / 10,
            bottom: Math.round(r.bottom * 10) / 10,
            width: Math.round(r.width * 10) / 10,
            height: Math.round(r.height * 10) / 10,
          };
        });
      const payBox = await page
        .getByRole("button", { name: /Bayar & simpan/ })
        .evaluate((el) => {
          const r = el.getBoundingClientRect();
          return {
            left: Math.round(r.left * 10) / 10,
            top: Math.round(r.top * 10) / 10,
            right: Math.round(r.right * 10) / 10,
            bottom: Math.round(r.bottom * 10) / 10,
            width: Math.round(r.width * 10) / 10,
            height: Math.round(r.height * 10) / 10,
          };
        });

      await page.getByRole("button", { name: /Bayar & simpan/ }).click();
      await expect(
        page.getByRole("heading", { name: "Struk Digital" }),
      ).toBeVisible();
      await page.screenshot({
        path: path.join(outDir, `pos-modal-${viewport.label}.png`),
        fullPage: true,
      });
      const modal = page.getByRole("dialog");
      const modalMetrics = await modal.evaluate((dialog) => {
        const dialogEl = dialog as HTMLElement;
        const r = dialogEl.getBoundingClientRect();
        const root = dialogEl.parentElement;
        return {
          box: {
            left: Math.round(r.left * 10) / 10,
            top: Math.round(r.top * 10) / 10,
            right: Math.round(r.right * 10) / 10,
            bottom: Math.round(r.bottom * 10) / 10,
            width: Math.round(r.width * 10) / 10,
            height: Math.round(r.height * 10) / 10,
          },
          scrollWidth: dialogEl.scrollWidth,
          clientWidth: dialogEl.clientWidth,
          scrollHeight: dialogEl.scrollHeight,
          clientHeight: dialogEl.clientHeight,
          activeElement: document.activeElement?.tagName ?? null,
          activeInside: Boolean(
            document.activeElement && dialogEl.contains(document.activeElement),
          ),
          backgroundInert: root
            ? Array.from(document.body.children)
                .filter((node) => node !== root)
                .every((node) => (node as HTMLElement).inert)
            : false,
          documentScrollWidth: document.documentElement.scrollWidth,
          documentClientWidth: document.documentElement.clientWidth,
        };
      });
      fs.writeFileSync(
        path.join(outDir, `pos-modal-${viewport.label}-dom.json`),
        `${JSON.stringify({ cashBox, payBox, modal: modalMetrics }, null, 2)}\n`,
      );
      await page.keyboard.press("Escape");
      await expect(page.getByRole("dialog")).toHaveCount(0);

      if (phase === "after") {
        expect(empty.documentScrollWidth).toBeLessThanOrEqual(
          empty.documentClientWidth,
        );
        expect(filled.documentScrollWidth).toBeLessThanOrEqual(
          filled.documentClientWidth,
        );
        expect(filled.cardIssues).toEqual([]);
        expect(modalMetrics.documentScrollWidth).toBeLessThanOrEqual(
          modalMetrics.documentClientWidth,
        );
        expect(modalMetrics.activeInside).toBe(true);
        expect(modalMetrics.backgroundInert).toBe(true);
        expect(cashBox.width).toBeGreaterThan(0);
        expect(qrisBox.width).toBeGreaterThan(0);
        expect(payBox.width).toBeGreaterThan(0);
        await expect(
          page.getByRole("heading", { name: "Katalog produk" }),
        ).toBeFocused();
      }
    });
  }
});
