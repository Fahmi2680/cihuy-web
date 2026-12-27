// F3 evidence: real fixture forms and submitted states; captures precede mutations where required.
import type { Page } from "@playwright/test";
import { expect, login, test, openLogout } from "./support";
import { captureF3 } from "./f3-evidence";

const okApi = (page: Page, path: string) =>
  page.waitForResponse(
    (r) =>
      new URL(r.url()).pathname === path &&
      r.request().method() === "POST" &&
      r.ok(),
  );
const cell = (page: Page, text: string) =>
  page.getByRole("cell", { name: text, exact: true });

test.describe("SCR-K-04 Buka Shift", () => {
  test.use({ shift: "none" });
  test("captures the live form, submitted state, and already-active state", async ({
    page,
  }) => {
    await login(page, "kasir");
    await page.goto("/inventory/open");
    const submit = page.getByRole("button", {
      name: "Buka Shift",
      exact: true,
    });
    await expect(
      page.getByRole("heading", { name: "Buka Shift", exact: true }),
    ).toBeVisible();
    await expect(
      page.getByRole("combobox", { name: "Slot shift" }),
    ).toHaveValue("Pagi");
    for (const [id, value, shown] of [
      ["open-incoming", "0", "0"],
      ["open-physical", "100", "100"],
      ["open-float", "50000", "50.000"],
    ] as const) {
      const field = page.getByTestId(id);
      await expect(field).toBeInViewport();
      await field.fill(value);
      await expect(field).toHaveValue(shown);
    }
    await captureF3(page, "stitch", "k04-form-1440", page.locator("form"));
    const opened = page.waitForResponse(
      (r) =>
        new URL(r.url()).pathname === "/api/open" &&
        r.request().method() === "POST",
    );
    await submit.click();
    expect(await (await opened).json()).toMatchObject({ ok: true, stock: 136 });
    await expect(page.getByText("Shift berhasil dibuka")).toBeVisible();
    await expect(
      page.getByText("Stok sistem setelah pembukaan: 136 pcs."),
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Shift Aktif" }),
    ).toBeVisible();
    await expect(page.getByText(/Shift Anda sudah aktif/)).toBeVisible();
    await captureF3(
      page,
      "stitch",
      "k04-already-active-1440",
      page.getByText(/Masih ada shift aktif/),
    );
    await page.goto("/dashboard");
    await expect(
      page.getByRole("heading", { name: "Shift Pagi" }),
    ).toBeVisible();
    await expect(page.getByText(/Kasir:/)).toContainText("e2e.kasir");
    test.info().annotations.push({
      type: "design-mapping",
      description:
        "K04 states captured: form-filled 1440; already-active after real open 1440.",
    });
  });
});

test.describe("SCR-K-17 Terima Kiriman", () => {
  test.use({ shift: "kasir" });
  test("captures the live form, first receipt, and next automatic reference", async ({
    page,
  }) => {
    await login(page, "kasir");
    await page.goto("/inventory/delivery");
    await expect(
      page.getByRole("heading", { name: "Terima Kiriman Stok", exact: true }),
    ).toBeVisible();
    const refInput = page.getByTestId("delivery-ref");
    await expect(refInput).toHaveValue(/^KRM-\d{8}-\d{2,}$/);
    await expect(
      page.getByText("Nomor kiriman dibuat otomatis oleh sistem."),
    ).toBeVisible();
    const firstRef = await refInput.inputValue();
    await page.getByTestId("delivery-catalog-0").selectOption("5");
    await page.getByTestId("delivery-qty-0").fill("40");
    await captureF3(
      page,
      "stitch",
      "k17-form-filled-1440",
      page.locator("form"),
    );
    const first = okApi(page, "/api/delivery");
    await page
      .getByRole("button", { name: "Terima Kiriman", exact: true })
      .click();
    expect(await (await first).json()).toMatchObject({ ok: true, stock: 176 });
    await expect(page.getByText("Kiriman diterima")).toBeVisible();
    await expect(
      page.getByText("Stok sistem sekarang: 176 pcs."),
    ).toBeVisible();
    await expect(
      page.getByText(new RegExp(`40 pcs · e2e\.kasir · ref ${firstRef}`)),
    ).toBeVisible();
    await captureF3(page, "stitch", "k17-received-1440", page.locator("form"));
    await expect(refInput).toHaveValue(/^KRM-\d{8}-\d{2,}$/);
    const secondRef = await refInput.inputValue();
    expect(secondRef).not.toBe(firstRef);
    await page.getByTestId("delivery-catalog-0").selectOption("5");
    await page.getByTestId("delivery-qty-0").fill("40");
    const duplicate = okApi(page, "/api/delivery");
    await page
      .getByRole("button", { name: "Terima Kiriman", exact: true })
      .click();
    expect(await (await duplicate).json()).toMatchObject({
      ok: true,
      stock: 216,
    });
    await expect(page.getByText("Kiriman diterima")).toBeVisible();
    await expect(
      page.getByText("Stok sistem sekarang: 216 pcs."),
    ).toBeVisible();
    await captureF3(page, "stitch", "k17-duplicate-1440", page.locator("form"));
    test.info().annotations.push({
      type: "design-mapping",
      description:
        "K17 captured after real delivery, including the next automatic reference state.",
    });
  });
});

test.describe("SCR-K-18/K-19/K-20 Tutup dan selisih", () => {
  test.use({ shift: "kasir" });
  test("captures the form and preview before submission, then the pending discrepancy", async ({
    page,
  }) => {
    await login(page, "kasir");
    await page.goto("/inventory/close");
    const previewSection = page.getByRole("heading", {
      name: "Pratinjau Penutupan",
    });
    await expect(previewSection).toBeVisible();
    for (const [label, value] of [
      ["Kas pembuka", "Rp150.000"],
      ["Penjualan tunai", "Rp15.000"],
      ["Penjualan QRIS", "Rp25.000"],
      ["Expected kas", "Rp165.000"],
      ["Stok sistem", "136 pcs"],
    ] as const) {
      await expect(page.getByText(label, { exact: true })).toBeVisible();
      await expect(page.getByText(value, { exact: true })).toBeVisible();
    }
    await captureF3(
      page,
      "stitch",
      "k19-preview-1440",
      previewSection.locator("xpath=ancestor::section[1]"),
    );
    const physical = page.getByTestId("close-physical");
    const expenses = page.getByTestId("close-expenses");
    const deposit = page.getByTestId("close-deposit");
    await physical.fill("133");
    await expenses.fill("0");
    await page.getByRole("button", { name: "Perbarui Pratinjau" }).click();
    await deposit.fill("165000");
    await page.getByTestId("close-reason").fill("Selisih stok uji E2E");
    await expect(physical).toHaveValue("133");
    await expect(expenses).toHaveValue("0");
    await expect(deposit).toHaveValue("165.000");
    await captureF3(
      page,
      "stitch",
      "k18-form-filled-1440",
      page.locator("form"),
    );
    const closing = okApi(page, "/api/close");
    await page
      .getByRole("button", { name: "Tutup Shift", exact: true })
      .click();
    await expect(page.getByTestId("confirm-close-dialog")).toBeVisible();
    await page.getByRole("button", { name: "Confirm", exact: true }).click();
    expect(await (await closing).json()).toMatchObject({
      ok: true,
      expected: 165000,
      cash_diff: 0,
      phys_diff: -3,
    });
    await expect(page.getByText("Shift ditutup")).toBeVisible();
    await expect(page.getByText(/discrepancy pending/)).toBeVisible();
    await expect(page.getByText(/stok sistem tidak diubah/)).toBeVisible();
    const state = await page.evaluate(async () => {
      const csrfRes = await fetch("/api/csrf-token", {
        credentials: "same-origin",
      });
      const csrf = await csrfRes.json();
      const res = await fetch("/api/state", {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": csrf.csrf_token,
        },
        body: JSON.stringify({}),
      });
      return { ok: res.ok, body: await res.json() };
    });
    expect(state.ok).toBe(true);
    await page.reload();
    expect(state.body).toMatchObject({
      ok: true,
      stock: 136,
      shift_state: "none",
    });
    await expect(
      page.getByRole("heading", { name: "Tutup Shift", exact: true }),
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Pratinjau Penutupan" }),
    ).toHaveCount(0);
    test.info().annotations.push({
      type: "design-mapping",
      description:
        "K18 form and K19 preview with confirmation captured before submit; K20 pending result after real close with required reason. No approval UI in F3.",
    });
  });
});

test.describe("SCR-O-04/O-05/O-06/O-07 Katalog", () => {
  test.use({ shift: "owner" });
  test("captures management, add form, edit form, and package composition", async ({
    page,
  }) => {
    await login(page, "owner");
    await page.goto("/owner/catalog");
    await expect(
      page.getByRole("heading", { name: "Manajemen Katalog", exact: true }),
    ).toBeVisible();
    await expect(
      page.getByText(/Dimsum Mentai → Stok Gabungan Dimsum/),
    ).toBeVisible();
    await captureF3(page, "stitch", "o04-management-1440");
    await expect(
      page.getByRole("heading", { name: "Tambah Produk" }),
    ).toBeVisible();
    const name = page.getByTestId("catalog-name");
    const price = page.getByTestId("catalog-price");
    const unit = page.getByTestId("catalog-unit");
    await name.fill("Es Campur Uji");
    await price.fill("12000");
    await page.getByTestId("catalog-type").selectOption("eceran");
    await unit.fill("porsi");
    await page.getByTestId("catalog-stock-mode").selectOption("untracked");
    await page
      .getByTestId("catalog-category")
      .selectOption({ label: "Dimsum" });
    await expect(name).toHaveValue("Es Campur Uji");
    await expect(price).toHaveValue("12.000");
    await expect(page.getByTestId("catalog-type")).toHaveValue("eceran");
    await expect(unit).toHaveValue("porsi");
    await captureF3(
      page,
      "stitch",
      "o05-add-form-filled-1440",
      page.locator("form").first(),
    );
    const added = okApi(page, "/api/catalog");
    await page
      .getByRole("button", { name: "Tambah Produk", exact: true })
      .click();
    expect(await (await added).json()).toMatchObject({ ok: true });
    await expect(page.getByText("Selesai")).toBeVisible();
    await expect(
      page.getByText(/Produk "Es Campur Uji" ditambahkan/),
    ).toBeVisible();
    await expect(cell(page, "Es Campur Uji")).toBeVisible();
    await expect(cell(page, "Rp12.000")).toBeVisible();
    await captureF3(
      page,
      "stitch",
      "o04-after-add-1440",
      page.getByRole("row", { name: /Es Campur Uji/ }),
    );
    const row = page.getByRole("row", { name: /Es Campur Uji/ });
    await row.getByRole("button", { name: "Edit", exact: true }).click();
    const editDialog = page.getByRole("dialog", { name: /^Edit Produk #\d+$/ });
    await expect(editDialog).toBeVisible();
    const editForm = editDialog;
    const editName = editForm.getByRole("textbox", { name: "Nama produk" });
    await editName.fill("Es Campur Uji Revisi");
    const editPrice = editForm.getByRole("textbox", { name: "Harga" });
    await editPrice.fill("13000");
    await expect(editName).toHaveValue("Es Campur Uji Revisi");
    await expect(editPrice).not.toHaveValue("");
    await captureF3(
      page,
      "stitch",
      "o06-edit-form-filled-1440",
      page.locator("form").nth(1),
    );
    const updated = okApi(page, "/api/catalog");
    await page
      .getByRole("button", { name: "Simpan Perubahan", exact: true })
      .click();
    expect(await (await updated).json()).toMatchObject({ ok: true });
    await expect(page.getByText(/Produk diperbarui/)).toBeVisible();
    await expect(cell(page, "Es Campur Uji Revisi")).toBeVisible();
    await expect(cell(page, "Rp13.000")).toBeVisible();
    await captureF3(
      page,
      "stitch",
      "o06-after-edit-1440",
      page.getByRole("row", { name: /Es Campur Uji Revisi/ }),
    );
    // AUD-05: only shared-stock composition (component id 5 x8) is supported.
    // Create a fresh paket product, then compose it with Stok Gabungan Dimsum.
    await name.fill("Paket Uji Komposisi");
    await price.fill("30000");
    await page.getByTestId("catalog-type").selectOption("paket");
    await unit.fill("pcs");
    await page
      .getByTestId("catalog-category")
      .selectOption({ label: "Dimsum" });
    const addedPkg = okApi(page, "/api/catalog");
    await page
      .getByRole("button", { name: "Tambah Produk", exact: true })
      .click();
    const addedPkgBody = await (await addedPkg).json();
    expect(addedPkgBody).toMatchObject({ ok: true });
    const newPkgId = addedPkgBody.id;
    const packageSelect = page.getByRole("combobox", { name: "Paket" });
    const componentSelect = page.getByRole("combobox", { name: "Komponen" });
    await packageSelect
      .locator("option")
      .filter({ hasText: "Paket Uji Komposisi" })
      .first()
      .waitFor({ state: "attached" });
    await packageSelect.selectOption(String(newPkgId));
    await componentSelect
      .locator("option")
      .filter({ hasText: "Stok Gabungan Dimsum" })
      .first()
      .waitFor({ state: "attached" });
    const componentOption = componentSelect
      .locator("option")
      .filter({ hasText: "Stok Gabungan Dimsum" })
      .first();
    const sharedValue = await componentOption.getAttribute("value");
    if (!sharedValue)
      throw new Error("O07 component must be the shared stock.");
    await componentSelect.selectOption(sharedValue);
    const composed = okApi(page, "/api/package-composition");
    await page
      .getByRole("button", { name: "Tambah Komposisi", exact: true })
      .click();
    expect(await (await composed).json()).toMatchObject({ ok: true });
    await expect(page.getByText(/Komposisi paket ditambahkan/)).toBeVisible();
    await expect(
      page.getByText(/Paket Uji Komposisi → Stok Gabungan Dimsum × 8 pcs/),
    ).toBeVisible();
    await captureF3(
      page,
      "stitch",
      "o07-composition-after-add-1440",
      page.getByText(/Paket Uji Komposisi → Stok Gabungan Dimsum × 8 pcs/),
    );
    test.info().annotations.push({
      type: "design-mapping",
      description:
        "O04 management, O05 add form, O06 edit form, and O07 composition state after a real add.",
    });
  });
});

test.describe("SCR-O-08 Inventori (owner)", () => {
  test.use({ shift: "owner" });
  test("captures seeded mutations and an empty pending discrepancy list", async ({
    page,
  }) => {
    await login(page, "owner");
    await page.goto("/owner/inventory");
    await expect(
      page.getByRole("heading", {
        name: "Inventori & Mutasi Stok",
        exact: true,
      }),
    ).toBeVisible();
    await page.getByRole("tab", { name: /Riwayat Mutasi/ }).click();
    await expect(
      page.getByRole("heading", { name: "Riwayat Mutasi Stok", exact: true }),
    ).toBeVisible();
    await expect(cell(page, "Stok awal")).toBeVisible();
    await expect(cell(page, "77")).toBeVisible();
    await expect(cell(page, "Masuk")).toBeVisible();
    await expect(cell(page, "16")).toBeVisible();
    await expect(cell(page, "VIS-042")).toBeVisible();
    await page.getByRole("tab", { name: /Selisih Stok/ }).click();
    await expect(page.getByText("Belum ada temuan")).toBeVisible();
    await captureF3(page, "stitch", "o08-inventory-1440");
    test.info().annotations.push({
      type: "design-mapping",
      description:
        "O08 uses seeded movements; K20 pending detail is not present in this owner fixture run and no approval UI exists in F3.",
    });
  });
});

test.describe("SCR-K-20 Selisih pending (owner)", () => {
  test.use({ shift: "kasir" });
  test("captures the pending discrepancy list after owner login", async ({
    page,
  }) => {
    await login(page, "kasir");
    await page.goto("/inventory/close");
    await expect(
      page.getByRole("heading", { name: "Pratinjau Penutupan" }),
    ).toBeVisible();
    await page.getByTestId("close-physical").fill("133");
    await page.getByTestId("close-expenses").fill("0");
    await page.getByRole("button", { name: "Perbarui Pratinjau" }).click();
    await page.getByTestId("close-deposit").fill("165000");
    await page.getByTestId("close-reason").fill("Selisih stok uji E2E");
    const closing = okApi(page, "/api/close");
    await page
      .getByRole("button", { name: "Tutup Shift", exact: true })
      .click();
    await expect(page.getByTestId("confirm-close-dialog")).toBeVisible();
    await page.getByRole("button", { name: "Confirm", exact: true }).click();
    expect(await (await closing).json()).toMatchObject({
      ok: true,
      phys_diff: -3,
    });
    await expect(page.getByText(/discrepancy pending/)).toBeVisible();
    await expect(page.getByText(/stok sistem tidak diubah/)).toBeVisible();
    const confirm = await openLogout(page);
    await confirm.click();
    await expect(page).toHaveURL(/\/login$/);
    await login(page, "owner");
    await page.goto("/owner/inventory");
    await expect(
      page.getByRole("heading", {
        name: "Inventori & Mutasi Stok",
        exact: true,
      }),
    ).toBeVisible();
    await page.getByRole("tab", { name: /Selisih Stok/ }).click();
    await expect(
      page.getByRole("heading", { name: /^Temuan Selisih Stok/ }),
    ).toBeVisible();
    const pendingRow = page.getByRole("row", { name: /136 133 -3/ });
    await expect(pendingRow).toBeVisible();
    await expect(pendingRow).toContainText("Menunggu");
    await captureF3(
      page,
      "stitch",
      "k20-pending-list-1440",
      page
        .getByRole("heading", { name: /^Temuan Selisih Stok/ })
        .locator("xpath=ancestor::section[1]"),
    );
    test.info().annotations.push({
      type: "design-mapping",
      description:
        "K20 pending list captured after a real kasir close with physical mismatch and owner login; approval/adjustment remain F5.",
    });
  });
});
