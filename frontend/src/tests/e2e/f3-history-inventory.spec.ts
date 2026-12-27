// F-01: UI riwayat kiriman — owner melihat dan membuka detail multi-item;
// kasir tidak melihat kiriman milik owner (scoping role di server + UI).
import { expect, login, openLogout, test } from "./support";
import { mkdirSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const EVIDENCE = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "../../../../.local/playwright/screenshots/f9-remediation/modal",
);
mkdirSync(EVIDENCE, { recursive: true });

test.describe("F-01 riwayat kiriman UI", () => {
  test.use({ shift: "owner" });

  test("owner membuka daftar, detail multi-item, dan kasir tidak melihatnya", async ({
    page,
  }) => {
    await login(page, "owner");
    await page.goto("/owner/catalog");
    await page.getByTestId("catalog-name").fill("Bahan Riwayat E2E");
    await page.getByTestId("catalog-price").fill("1000");
    await page.getByTestId("catalog-unit").fill("pcs");
    await page.getByTestId("catalog-stock-mode").selectOption("independent");
    await page
      .getByTestId("catalog-category")
      .selectOption({ label: "Dimsum" });
    await page
      .getByRole("button", { name: "Tambah Produk", exact: true })
      .click();
    await expect(page.getByText(/ditambahkan/)).toBeVisible();

    await page.goto("/inventory/delivery");
    await expect(page.getByTestId("delivery-ref")).toHaveValue(
      /^KRM-\d{8}-\d{2,}$/,
    );
    const ref = (await page.getByTestId("delivery-ref").inputValue()) as string;
    const firstSelect = page.getByTestId("delivery-catalog-0");
    await page.getByRole("button", { name: /Tambah baris produk/ }).click();
    await firstSelect.selectOption({ label: "Bahan Riwayat E2E (pcs)" });
    await page.getByTestId("delivery-qty-0").fill("24");
    await page.getByTestId("delivery-catalog-1").selectOption("5");
    await page.getByTestId("delivery-qty-1").fill("100");
    await page.getByTestId("delivery-source").fill("Riwayat E2E");
    await page.getByTestId("delivery-note").fill("uji UI history");
    await page
      .getByRole("button", { name: "Terima Kiriman", exact: true })
      .click();
    await expect(page.getByText(/Kiriman diterima/)).toBeVisible();

    await page.goto("/inventory/history");
    await expect(
      page.getByRole("heading", { name: "Riwayat Kiriman", exact: true }),
    ).toBeVisible();
    const row = page.getByRole("row", {
      name: new RegExp(ref.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")),
    });
    await expect(row).toBeVisible();
    await expect(row).toContainText("Riwayat E2E");
    await row.getByRole("button", { name: "Detail", exact: true }).click();
    const dialog = page.getByRole("dialog", { name: "Detail Kiriman" });
    await expect(dialog).toBeVisible();
    await page.screenshot({
      path: path.join(EVIDENCE, "modal-detail-kiriman-desktop.png"),
    });
    await expect(
      dialog.getByRole("heading", { name: "Detail Kiriman", exact: true }),
    ).toBeVisible();
    await expect(dialog.getByTestId("delivery-detail-ref")).toHaveText(ref);
    await expect(dialog.getByText(/Bahan Riwayat E2E/)).toBeVisible();
    await expect(dialog.getByText("24", { exact: true })).toBeVisible();
    await expect(dialog.getByText("100", { exact: true })).toBeVisible();
    await expect(page.getByText(new RegExp(`Detail ${ref}`))).toHaveCount(0);

    // Escape, X, dan Tutup menutup modal tanpa mengubah halaman/pagination.
    await page.keyboard.press("Escape");
    await expect(dialog).toHaveCount(0);
    await expect(page.getByText(/Halaman 1 dari/)).toBeVisible();
    await row.getByRole("button", { name: "Detail", exact: true }).click();
    await expect(dialog).toBeVisible();
    await dialog.locator('[data-testid="modal-close-x"]').click();
    await expect(dialog).toHaveCount(0);
    await row.getByRole("button", { name: "Detail", exact: true }).click();
    await expect(dialog).toBeVisible();
    await dialog.getByRole("button", { name: "Tutup", exact: true }).click();
    await expect(dialog).toHaveCount(0);

    // Error state detail dapat dipulihkan dengan Coba lagi.
    await page.route("**/api/delivery", async (route) => {
      let body: { action?: string } = {};
      try {
        body = JSON.parse(route.request().postData() ?? "{}");
      } catch {
        body = {};
      }
      if (body.action === "detail")
        await route.fulfill({
          status: 500,
          contentType: "application/json",
          body: JSON.stringify({ ok: false, error: "Gagal" }),
        });
      else await route.continue();
    });
    await row.getByRole("button", { name: "Detail", exact: true }).click();
    await expect(
      dialog.getByText(/Detail kiriman tidak dapat dimuat/),
    ).toBeVisible();
    await page.unroute("**/api/delivery");
    await dialog
      .getByRole("button", { name: "Coba lagi", exact: true })
      .click();
    await expect(dialog.getByText(/Bahan Riwayat E2E/)).toBeVisible();
    await dialog.getByRole("button", { name: "Tutup", exact: true }).click();
    await expect(dialog).toHaveCount(0);

    // Mobile: modal tidak menyebabkan horizontal overflow.
    await page.setViewportSize({ width: 390, height: 844 });
    await row.getByRole("button", { name: "Detail", exact: true }).click();
    await expect(dialog).toBeVisible();
    await page.screenshot({
      path: path.join(EVIDENCE, "modal-detail-kiriman-mobile-390.png"),
    });
    const mobileOverflow = await page.evaluate(
      () =>
        document.documentElement.scrollWidth >
        document.documentElement.clientWidth,
    );
    expect(mobileOverflow).toBe(false);
    await dialog.getByRole("button", { name: "Tutup", exact: true }).click();
    await expect(dialog).toHaveCount(0);
    await page.setViewportSize({ width: 1280, height: 720 });

    await page.goto("/owner/inventory");
    await expect(
      page.getByRole("heading", {
        name: "Saldo & Ketersediaan Stok",
        exact: true,
      }),
    ).toBeVisible();
    const stockRow = page.getByRole("row", { name: /Stok Gabungan Dimsum/ });
    await expect(stockRow).toBeVisible();
    await expect(stockRow).toContainText("Stok Mandiri");
    await expect(stockRow).toContainText("Tidak");

    const confirm = await openLogout(page);
    await confirm.click();
    await login(page, "kasir");
    await page.goto("/inventory/history");
    await expect(
      page.getByRole("heading", { name: "Riwayat Kiriman", exact: true }),
    ).toBeVisible();
    await expect(page.getByText(ref)).toHaveCount(0);
  });
});
