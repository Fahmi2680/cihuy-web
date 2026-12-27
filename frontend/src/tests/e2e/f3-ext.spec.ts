// F3-EXT: katalog stock_mode (#91), KRM multi-item termasuk ID 5 (#96),
// dan recovery unverifiable tanpa resubmit otomatis (#102).
import { expect, login, test } from "./support";

test.describe("F3-EXT katalog stock_mode", () => {
  test.use({ shift: "owner" });

  test("form create/edit menawarkan tiga mode; draft NULL tetap dapat dikelola; backend menolak aktivasi tanpa mode", async ({
    page,
  }) => {
    await login(page, "owner");
    await page.goto("/owner/catalog");
    await expect(
      page.getByRole("heading", { name: "Manajemen Katalog", exact: true }),
    ).toBeVisible();
    const modeSelect = page.getByTestId("catalog-stock-mode");
    await expect(modeSelect).toBeVisible();
    const optionTexts = await modeSelect.locator("option").allTextContents();
    expect(optionTexts).toContain("Stok Mandiri");
    expect(optionTexts).toContain("Stok Gabungan");
    expect(optionTexts).toContain("Stok Tidak Dikelola");

    // Buat produk eceran valid dengan mode untracked.
    await page.getByTestId("catalog-name").fill("Es Uji EXT");
    await page.getByTestId("catalog-price").fill("7000");
    await page.getByTestId("catalog-unit").fill("gelas");
    await modeSelect.selectOption("untracked");
    await page
      .getByTestId("catalog-category")
      .selectOption({ label: "Dimsum" });
    await page
      .getByRole("button", { name: "Tambah Produk", exact: true })
      .click();
    await expect(page.getByText(/ditambahkan/)).toBeVisible();
    const addedRow = page.getByRole("row", { name: /Es Uji EXT/ });
    await expect(
      addedRow.getByRole("cell", { name: "Es Uji EXT", exact: true }),
    ).toBeVisible();
    await expect(
      addedRow.getByRole("cell", { name: "Stok Tidak Dikelola", exact: true }),
    ).toBeVisible();
    // Nilai enum asi tidak boleh muncul sebagai label teks.
    await expect(
      addedRow.getByRole("cell", { name: "untracked", exact: true }),
    ).toHaveCount(0);

    // Buat paket draft tanpa mode (NULL) — tetap dapat dikelola.
    await page.getByTestId("catalog-type").selectOption("paket");
    await page.getByTestId("catalog-name").fill("Paket Draft EXT");
    await page.getByTestId("catalog-price").fill("24000");
    await page
      .getByTestId("catalog-category")
      .selectOption({ label: "Dimsum" });
    await page
      .getByRole("button", { name: "Tambah Produk", exact: true })
      .click();
    await expect(page.getByText(/ditambahkan/)).toBeVisible();
    // Draft tanpa mode aktif secara default nonaktif; pindah ke tab Semua
    // agar baris tetap dapat dikelola dan dicek melalui UI.
    await page.getByTestId("catalog-tab-semua").click();
    const draftRow = page.getByRole("row", { name: /Paket Draft EXT/ });
    await expect(draftRow).toBeVisible();
    await draftRow.getByRole("button", { name: "Edit", exact: true }).click();
    await expect(page.getByTestId("catalog-edit-stock-mode")).toBeVisible();
    // Aktivasi tanpa mode dicegah UI...
    await page.getByLabel("Aktif").selectOption("1");
    await page.getByRole("button", { name: "Simpan Perubahan" }).click();
    await expect(
      page.getByText(/Pilih jenis stok valid sebelum mengaktifkan produk/),
    ).toBeVisible();
    // ...dan backend menolak secara independen (bypass UI via API sesi yang sama).
    const draftId = await page.evaluate(() => {
      const row = Array.from(document.querySelectorAll("tr")).find((r) =>
        r.textContent?.includes("Paket Draft EXT"),
      );
      const cell = row?.querySelector("td");
      return cell ? Number(cell.textContent) : NaN;
    });
    expect(Number.isInteger(draftId)).toBe(true);
    const tokenRes = await page.request.get("/api/csrf-token");
    const { csrf_token } = (await tokenRes.json()) as { csrf_token: string };
    const res = await page.request.post("/api/catalog", {
      headers: {
        "X-CSRF-Token": csrf_token,
        Origin: new URL(page.url()).origin,
      },
      data: {
        action: "update",
        id: draftId,
        name: "Paket Draft EXT",
        price: 24000,
        is_active: 1,
      },
    });
    expect(res.status()).toBe(400);
  });
});

test.describe("F3-EXT KRM multi-item", () => {
  test.use({ shift: "owner" });

  test("picker memuat ID 5 internal dan produk independent; kiriman dua item diterima atomik", async ({
    page,
  }) => {
    await login(page, "owner");
    await page.goto("/owner/catalog");
    await page.getByTestId("catalog-name").fill("Bahan E2E EXT");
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
    const firstSelect = page.getByTestId("delivery-catalog-0");
    await expect(
      firstSelect.getByRole("option", {
        name: /Stok Gabungan Dimsum.*internal/,
      }),
    ).toBeAttached();
    await page.getByRole("button", { name: /Tambah baris produk/ }).click();
    await firstSelect.selectOption({ label: "Bahan E2E EXT (pcs)" });
    await page.getByTestId("delivery-qty-0").fill("24");
    await page.getByTestId("delivery-catalog-1").selectOption("5");
    await page.getByTestId("delivery-qty-1").fill("100");
    await page.getByTestId("delivery-source").fill("Kiriman owner");
    await page.getByTestId("delivery-note").fill("uji e2e ext");
    await page
      .getByRole("button", { name: "Terima Kiriman", exact: true })
      .click();
    await expect(page.getByText(/Kiriman diterima/)).toBeVisible();
    await expect(page.getByText(/24 pcs/)).toBeVisible();
  });
});

test.describe("F3-EXT recovery unverifiable", () => {
  test.use({ shift: "kasir" });

  test("status unverifiable mempertahankan kunci tanpa tombol selesai/kirim ulang", async ({
    page,
  }) => {
    await login(page, "kasir");
    await page.goto("/inventory/delivery");
    let lost = false;
    await page.route("**/api/delivery", async (route) => {
      const raw = route.request().postData() ?? "";
      const body = raw ? (JSON.parse(raw) as Record<string, unknown>) : {};
      if (body.action === "status") {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            ok: true,
            action: "status",
            state: "unverifiable",
            ref: body.ref,
            fingerprint: null,
            items: [],
          }),
        });
        return;
      }
      if (!lost) {
        lost = true;
        await route.fetch();
        await route.abort("failed");
        return;
      }
      await route.continue();
    });
    await expect(page.getByTestId("delivery-ref")).toHaveValue(
      /^KRM-\d{8}-\d{2,}$/,
    );
    await page.getByTestId("delivery-catalog-0").selectOption("5");
    await page.getByTestId("delivery-qty-0").fill("10");
    await page
      .getByRole("button", { name: "Terima Kiriman", exact: true })
      .click();
    await expect(page.getByText("Hasil kiriman belum pasti")).toBeVisible();
    await page
      .getByRole("button", { name: "Periksa status kiriman asli" })
      .click();
    await expect(page.getByText(/tidak dapat dibuktikan/)).toBeVisible();
    await expect(page.getByRole("button", { name: /Selesai/ })).toBeDisabled();
    await expect(page.getByRole("button", { name: /Kirim ulang/ })).toHaveCount(
      0,
    );
    await page.reload();
    await expect(page.getByText("Hasil kiriman belum pasti")).toBeVisible();
  });
});

test.describe("F3-EXT buka shift per holder", () => {
  test.use({ shift: "none" });

  test("input fisik dinamis per holder; kosong memblokir submit; lengkap membuka shift", async ({
    page,
  }) => {
    await login(page, "owner");
    await page.goto("/owner/catalog");
    await page.getByTestId("catalog-name").fill("Bahan Buka EXT");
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
    await expect(page.locator("tr", { hasText: "Bahan Buka EXT" })).toHaveCount(
      1,
    );
    const holderId = await page.evaluate(() => {
      const row = Array.from(document.querySelectorAll("tr")).find((r) =>
        r.textContent?.includes("Bahan Buka EXT"),
      );
      const cell = row?.querySelector("td");
      return cell ? Number(cell.textContent) : NaN;
    });
    expect(Number.isInteger(holderId)).toBe(true);

    await page.goto("/inventory/open");
    await expect(
      page.getByRole("heading", { name: "Buka Shift", exact: true }),
    ).toBeVisible();
    await expect(page.getByTestId("open-physical")).toBeVisible();
    const second = page.getByTestId(`open-physical-${holderId}`);
    await expect(second).toBeVisible();
    await expect(second).toHaveValue("");
    await page.getByTestId("open-incoming").fill("0");
    await page.getByTestId("open-physical").fill("136");
    await page.getByTestId("open-float").fill("0");
    await page.getByRole("button", { name: "Buka Shift", exact: true }).click();
    // Input kosong ditandai tidak valid oleh browser (required) sehingga
    // submit tidak berjalan; backend menolaknya pula bila dipanggil langsung.
    expect(
      await second.evaluate((el: HTMLInputElement) => el.validity.valueMissing),
    ).toBe(true);
    await expect(page.getByText("Shift berhasil dibuka")).toHaveCount(0);
    await second.fill("3");
    await page.getByRole("button", { name: "Buka Shift", exact: true }).click();
    await expect(page.getByText("Shift berhasil dibuka")).toBeVisible();
  });
});
