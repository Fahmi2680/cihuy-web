// R03: recovery frontend untuk hasil mutasi yang belum pasti.
// Semua skenario memakai fixture/support.ts (backend+DB+Vite milik tes, login nyata).
import type { Page, Route } from "@playwright/test";
import { expect, login, test } from "./support";

function bodyOf(route: Route): Record<string, unknown> {
  const raw = route.request().postData();
  if (!raw) return {};
  try {
    const parsed = JSON.parse(raw) as unknown;
    return parsed && typeof parsed === "object" && !Array.isArray(parsed)
      ? (parsed as Record<string, unknown>)
      : {};
  } catch {
    return {};
  }
}

async function dispatchFirstSubmit(page: Page) {
  await page
    .locator("form")
    .first()
    .evaluate((form: HTMLFormElement) => form.requestSubmit());
}

async function completeManual(
  page: Page,
  checkLabel: RegExp,
  outcome: "recorded" | "not_recorded",
  evidence: RegExp,
) {
  const complete = page.getByRole("button", {
    name: /Selesai — mulai dari formulir kosong/,
  });
  await page.getByRole("button", { name: checkLabel }).click();
  await expect(page.getByText(evidence)).toBeVisible();
  await expect(complete).toBeDisabled();
  const wrongLabel =
    outcome === "recorded"
      ? /Belum tercatat di server/
      : /Sudah tercatat di server/;
  await page.getByLabel(wrongLabel).check();
  await page.getByLabel(/Saya sudah memeriksa bukti/).check();
  await expect(
    page.getByText(/Pilihan hasil harus sesuai bukti/),
  ).toBeVisible();
  await expect(complete).toBeDisabled();
  await page
    .getByLabel(
      outcome === "recorded"
        ? /Sudah tercatat di server/
        : /Belum tercatat di server/,
    )
    .check();
  await expect(complete).toBeEnabled();
  await complete.click();
}

test.describe("R03 delivery: commit lalu respons hilang", () => {
  test.use({ shift: "kasir" });

  test("reload tetap terkunci, status recorded yang persis hanya yang menyelesaikan, tanpa duplikat", async ({
    page,
  }) => {
    await login(page, "kasir");
    await page.goto("/inventory/delivery");
    let mutations = 0;
    let lost = false;
    const statusBodies: Record<string, unknown>[] = [];
    const receiveBodies: Record<string, unknown>[] = [];
    await page.route("**/api/delivery", async (route) => {
      const body = bodyOf(route);
      if (body.action === "status") {
        statusBodies.push(body);
        await route.continue();
        return;
      }
      receiveBodies.push(body);
      if (lost) {
        await route.continue();
        return;
      }
      mutations += 1;
      lost = true;
      await route.fetch();
      await route.abort("failed");
    });

    await expect(page.getByTestId("delivery-ref")).toHaveValue(
      /^KRM-\d{8}-\d{2,}$/,
    );
    const ref1 = await page.getByTestId("delivery-ref").inputValue();
    await page.getByTestId("delivery-catalog-0").selectOption("5");
    await page.getByTestId("delivery-qty-0").fill("40");
    await page
      .getByRole("button", { name: "Terima Kiriman", exact: true })
      .click();

    await expect(page.getByText("Hasil kiriman belum pasti")).toBeVisible();
    await expect(
      page.getByText(new RegExp(`Shift #42 · ref ${ref1} · #5×40`)),
    ).toBeVisible();
    await expect(page.getByTestId("delivery-ref")).toHaveValue(ref1);
    await expect(page.getByTestId("delivery-ref")).toBeDisabled();
    await expect(page.getByTestId("delivery-qty-0")).toBeDisabled();
    await expect(
      page.getByRole("button", { name: "Terima Kiriman", exact: true }),
    ).toBeDisabled();
    await dispatchFirstSubmit(page);
    expect(mutations).toBe(1);

    await page.reload();
    await expect(page.getByText("Hasil kiriman belum pasti")).toBeVisible();
    await expect(page.getByTestId("delivery-ref")).toHaveValue(ref1);
    await expect(page.getByTestId("delivery-ref")).toBeDisabled();
    await dispatchFirstSubmit(page);
    expect(mutations).toBe(1);
    expect(statusBodies).toHaveLength(0);

    await page
      .getByRole("button", { name: "Periksa status kiriman asli" })
      .click();
    await expect(
      page.getByText(/Kiriman asli tercatat di server/),
    ).toBeVisible();
    expect(statusBodies).toHaveLength(1);
    expect(receiveBodies).toHaveLength(1);
    expect(statusBodies[0]).toEqual({
      action: "status",
      shift: 42,
      ref: ref1,
      operation_id: receiveBodies[0].operation_id,
    });
    await page.getByLabel("Sudah tercatat di server").check();
    await page.getByLabel(/Saya sudah memeriksa bukti/).check();
    await expect(
      page.getByRole("button", { name: "Selesai — kiriman asli tercatat" }),
    ).toBeEnabled();
    await page
      .getByRole("button", { name: "Selesai — kiriman asli tercatat" })
      .click();

    await expect(page.getByTestId("delivery-ref")).toHaveValue(
      /^KRM-\d{8}-\d{2,}$/,
    );
    await expect(page.getByTestId("delivery-ref")).not.toHaveValue(ref1);
    await expect(page.getByTestId("delivery-qty-0")).toHaveValue("");
    await expect(
      page.getByRole("button", { name: "Terima Kiriman", exact: true }),
    ).toBeEnabled();
    await expect(
      page.getByText(new RegExp(`40 pcs · e2e\\.kasir · ref ${ref1}`)),
    ).toHaveCount(1);
    expect(mutations).toBe(1);
  });

  test("abort sebelum commit dan not_recorded tidak membuka kunci atau memberi izin kirim ulang", async ({
    page,
  }) => {
    await login(page, "kasir");
    await page.goto("/inventory/delivery");
    let mutations = 0;
    let aborted = false;
    await page.route("**/api/delivery", async (route) => {
      const body = bodyOf(route);
      if (body.action !== "status" && !aborted) {
        mutations += 1;
        aborted = true;
        await route.abort("failed");
        return;
      }
      await route.continue();
    });

    await expect(page.getByTestId("delivery-ref")).toHaveValue(
      /^KRM-\d{8}-\d{2,}$/,
    );
    const ref2 = await page.getByTestId("delivery-ref").inputValue();
    await page.getByTestId("delivery-catalog-0").selectOption("5");
    await page.getByTestId("delivery-qty-0").fill("25");
    await page
      .getByRole("button", { name: "Terima Kiriman", exact: true })
      .click();
    await expect(page.getByText("Hasil kiriman belum pasti")).toBeVisible();

    await page
      .getByRole("button", { name: "Periksa status kiriman asli" })
      .click();
    await expect(
      page.getByText(/Belum tercatat menurut status server/),
    ).toBeVisible();
    await expect(page.getByText(/bukan izin mengirim ulang/)).toBeVisible();
    await expect(
      page.getByRole("button", { name: "Selesai — kiriman asli tercatat" }),
    ).toHaveCount(0);
    await page.reload();
    await expect(page.getByText("Hasil kiriman belum pasti")).toBeVisible();
    await expect(page.getByTestId("delivery-ref")).toBeDisabled();
    await dispatchFirstSubmit(page);
    expect(mutations).toBe(1);
    await expect(
      page.getByText(new RegExp(`25 pcs · e2e\\.kasir · ref ${ref2}`)),
    ).toHaveCount(0);
  });

  test("status malformed tidak menyelesaikan; pemeriksaan berikutnya yang recorded menyelesaikan", async ({
    page,
  }) => {
    await login(page, "kasir");
    await page.goto("/inventory/delivery");
    let statusMode: "malformed" | "abort" | "real" = "malformed";
    let lost = false;
    await page.route("**/api/delivery", async (route) => {
      const body = bodyOf(route);
      if (body.action === "status") {
        if (statusMode === "malformed") {
          await route.fulfill({
            status: 200,
            contentType: "application/json",
            body: JSON.stringify({ ok: true, state: "recorded" }),
          });
          return;
        }
        if (statusMode === "abort") {
          await route.abort("failed");
          return;
        }
        await route.continue();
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
    await expect(
      page.getByText(/Pemeriksaan status kiriman gagal/),
    ).toBeVisible();
    await expect(
      page.getByRole("button", { name: "Selesai — kiriman asli tercatat" }),
    ).toBeDisabled();

    statusMode = "abort";
    await page
      .getByRole("button", { name: "Periksa status kiriman asli" })
      .click();
    await expect(
      page.getByText(/Pemeriksaan status kiriman gagal/),
    ).toBeVisible();
    await expect(
      page.getByRole("button", { name: "Selesai — kiriman asli tercatat" }),
    ).toBeDisabled();

    statusMode = "real";
    await page
      .getByRole("button", { name: "Periksa status kiriman asli" })
      .click();
    await expect(
      page.getByText(/Kiriman asli tercatat di server/),
    ).toBeVisible();
    await page.getByLabel("Sudah tercatat di server").check();
    await page.getByLabel(/Saya sudah memeriksa bukti/).check();
    await expect(
      page.getByRole("button", { name: "Selesai — kiriman asli tercatat" }),
    ).toBeEnabled();
    await page
      .getByRole("button", { name: "Selesai — kiriman asli tercatat" })
      .click();
    await expect(
      page.getByRole("button", { name: "Terima Kiriman", exact: true }),
    ).toBeEnabled();
  });

  test("HTTP validation definitif membuka kunci dan respons sukses malformed tetap mengunci", async ({
    page,
  }) => {
    await login(page, "kasir");
    await page.goto("/inventory/delivery");
    let mode: "definitive" | "malformed" = "definitive";
    await page.route("**/api/delivery", async (route) => {
      const body = bodyOf(route);
      if (body.action === "status") {
        await route.continue();
        return;
      }
      if (mode === "definitive") {
        await route.fulfill({
          status: 400,
          contentType: "application/json",
          body: JSON.stringify({
            ok: false,
            error: "Data kiriman ditolak server uji.",
          }),
        });
        return;
      }
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ ok: true }),
      });
    });

    await expect(page.getByTestId("delivery-ref")).toHaveValue(
      /^KRM-\d{8}-\d{2,}$/,
    );
    await page.getByTestId("delivery-catalog-0").selectOption("5");
    await page.getByTestId("delivery-qty-0").fill("10");
    await page
      .getByRole("button", { name: "Terima Kiriman", exact: true })
      .click();
    await expect(
      page.getByText(/Data kiriman ditolak server uji/),
    ).toBeVisible();
    await expect(page.getByTestId("delivery-ref")).toBeEnabled();
    await expect(page.getByTestId("delivery-qty-0")).toBeEnabled();

    mode = "malformed";
    await page
      .getByRole("button", { name: "Terima Kiriman", exact: true })
      .click();
    await expect(page.getByText("Hasil kiriman belum pasti")).toBeVisible();
    await expect(page.getByTestId("delivery-ref")).toBeDisabled();
    await page.reload();
    await expect(page.getByText("Hasil kiriman belum pasti")).toBeVisible();
    expect(page.getByTestId("delivery-ref")).toBeTruthy();
  });

  test("pending shift lama tetap memakai tuple lama setelah shift berganti", async ({
    page,
  }) => {
    await login(page, "kasir");
    await page.goto("/inventory/delivery");
    let lost = false;
    const statusBodies: Record<string, unknown>[] = [];
    const receiveBodies: Record<string, unknown>[] = [];
    await page.route("**/api/delivery", async (route) => {
      const body = bodyOf(route);
      if (body.action === "status") {
        statusBodies.push(body);
        await route.continue();
        return;
      }
      receiveBodies.push(body);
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
    const refX = await page.getByTestId("delivery-ref").inputValue();
    await page.getByTestId("delivery-catalog-0").selectOption("5");
    await page.getByTestId("delivery-qty-0").fill("15");
    await page
      .getByRole("button", { name: "Terima Kiriman", exact: true })
      .click();
    await expect(page.getByText("Hasil kiriman belum pasti")).toBeVisible();

    await page.goto("/inventory/close");
    await expect(
      page.getByRole("heading", { name: "Pratinjau Penutupan" }),
    ).toBeVisible();
    await page.getByTestId("close-physical").fill("151");
    await page.getByTestId("close-expenses").fill("0");
    await page.getByRole("button", { name: "Perbarui Pratinjau" }).click();
    await page.getByTestId("close-deposit").fill("165000");
    await page
      .getByRole("button", { name: "Tutup Shift", exact: true })
      .click();
    await expect(page.getByTestId("confirm-close-dialog")).toBeVisible();
    await page.getByRole("button", { name: "Confirm", exact: true }).click();
    await expect(page.getByText("Shift ditutup")).toBeVisible();

    await page.goto("/inventory/open");
    await page
      .getByRole("combobox", { name: "Slot shift" })
      .selectOption("Sore");
    await page.getByTestId("open-incoming").fill("0");
    await page.getByTestId("open-physical").fill("151");
    await page.getByTestId("open-float").fill("0");
    await page.getByRole("button", { name: "Buka Shift", exact: true }).click();
    await expect(page.getByText("Shift berhasil dibuka")).toBeVisible();

    await page.goto("/inventory/delivery");
    await expect(page.getByText("Hasil kiriman belum pasti")).toBeVisible();
    await expect(
      page.getByText(new RegExp(`Shift #42 · ref ${refX} · #5×15`)),
    ).toBeVisible();
    await expect(page.getByTestId("delivery-ref")).toHaveValue(refX);
    await expect(page.getByTestId("delivery-qty-0")).toBeDisabled();
    await page
      .getByRole("button", { name: "Periksa status kiriman asli" })
      .click();
    await expect(
      page.getByText(/Kiriman asli tercatat di server/),
    ).toBeVisible();
    expect(statusBodies).toHaveLength(1);
    expect(receiveBodies).toHaveLength(1);
    expect(statusBodies[0]).toEqual({
      action: "status",
      shift: 42,
      ref: refX,
      operation_id: receiveBodies[0].operation_id,
    });
  });
});

test.describe("R03 open shift", () => {
  test.use({ shift: "none" });

  test("commit lalu hilang: state own hasil reload tidak membuka kunci; rekonsiliasi manual tuntas", async ({
    page,
  }) => {
    await login(page, "kasir");
    await page.goto("/inventory/open");
    let mutations = 0;
    let lost = false;
    await page.route("**/api/open", async (route) => {
      if (!lost) {
        mutations += 1;
        lost = true;
        await route.fetch();
        await route.abort("failed");
        return;
      }
      await route.continue();
    });

    await page
      .getByRole("combobox", { name: "Slot shift" })
      .selectOption("Pagi");
    await page.getByTestId("open-incoming").fill("0");
    await page.getByTestId("open-physical").fill("100");
    await page.getByTestId("open-float").fill("50000");
    await page.getByRole("button", { name: "Buka Shift", exact: true }).click();
    await expect(
      page.getByText("Hasil pembukaan shift belum pasti"),
    ).toBeVisible();
    await expect(
      page.getByText(
        /Slot Pagi · kiriman 0 pcs · fisik 100 pcs \(1 holder\) · kas Rp50\.000/,
      ),
    ).toBeVisible();
    await expect(page.getByTestId("open-physical")).toHaveValue("100");
    await expect(page.getByTestId("open-physical")).toBeDisabled();
    await expect(
      page.getByRole("button", { name: "Buka Shift", exact: true }),
    ).toBeDisabled();
    await dispatchFirstSubmit(page);
    expect(mutations).toBe(1);

    await page.reload();
    await expect(
      page.getByText("Hasil pembukaan shift belum pasti"),
    ).toBeVisible();
    await expect(page.getByTestId("open-physical")).toHaveValue("100");
    await dispatchFirstSubmit(page);
    expect(mutations).toBe(1);

    await completeManual(
      page,
      /Periksa bukti pembukaan/,
      "recorded",
      /Shift milik Anda sudah aktif/,
    );
    await expect(page.getByText("Masih ada shift aktif")).toBeVisible();
    expect(mutations).toBe(1);
  });

  test("gagal sebelum commit: bukti manual tidak ditemukan membersihkan ke formulir kosong", async ({
    page,
  }) => {
    await login(page, "kasir");
    await page.goto("/inventory/open");
    await page.route("**/api/open", async (route) => {
      await route.abort("failed");
    });

    await page
      .getByRole("combobox", { name: "Slot shift" })
      .selectOption("Sore");
    await page.getByTestId("open-incoming").fill("12");
    await page.getByTestId("open-physical").fill("88");
    await page.getByTestId("open-float").fill("75000");
    await page.getByRole("button", { name: "Buka Shift", exact: true }).click();
    await expect(
      page.getByText("Hasil pembukaan shift belum pasti"),
    ).toBeVisible();

    await completeManual(
      page,
      /Periksa bukti pembukaan/,
      "not_recorded",
      /Tidak ada shift aktif milik Anda/,
    );
    await expect(
      page.getByRole("combobox", { name: "Slot shift" }),
    ).toHaveValue("Pagi");
    await expect(page.getByTestId("open-incoming")).toHaveValue("0");
    await expect(page.getByTestId("open-physical")).toHaveValue("");
    await expect(page.getByTestId("open-float")).toHaveValue("0");
    await expect(
      page.getByRole("button", { name: "Buka Shift", exact: true }),
    ).toBeEnabled();
  });

  test("pemeriksaan bukti gagal tetap mengunci; HTTP definitif dan sukses malformed dibedakan", async ({
    page,
  }) => {
    await login(page, "kasir");
    await page.goto("/inventory/open");
    let mode: "definitive" | "lost" | "malformed" = "definitive";
    await page.route("**/api/open", async (route) => {
      if (mode === "definitive") {
        await route.fulfill({
          status: 400,
          contentType: "application/json",
          body: JSON.stringify({
            ok: false,
            error: "Data pembukaan ditolak server uji.",
          }),
        });
        return;
      }
      if (mode === "malformed") {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({ ok: true }),
        });
        return;
      }
      await route.fetch();
      await route.abort("failed");
    });

    await page.getByTestId("open-incoming").fill("0");
    await page.getByTestId("open-physical").fill("136");
    await page.getByTestId("open-float").fill("0");
    await page.getByRole("button", { name: "Buka Shift", exact: true }).click();
    await expect(
      page.getByText(/Data pembukaan ditolak server uji/),
    ).toBeVisible();
    await expect(page.getByTestId("open-physical")).toBeEnabled();

    mode = "malformed";
    await page.getByRole("button", { name: "Buka Shift", exact: true }).click();
    await expect(
      page.getByText("Hasil pembukaan shift belum pasti"),
    ).toBeVisible();
    await page.reload();
    await expect(
      page.getByText("Hasil pembukaan shift belum pasti"),
    ).toBeVisible();

    await page.unroute("**/api/open");
    await page.route("**/api/state", async (route) => {
      await route.abort("failed");
    });
    await page.getByRole("button", { name: "Periksa bukti pembukaan" }).click();
    await expect(page.getByText(/Pemeriksaan bukti gagal/)).toBeVisible();
    await expect(
      page.getByRole("button", {
        name: /Selesai — mulai dari formulir kosong/,
      }),
    ).toBeDisabled();
    await page.reload();
    await expect(
      page.getByText("Hasil pembukaan shift belum pasti"),
    ).toBeVisible();
  });
});

test.describe("R03 close shift", () => {
  test.use({ shift: "kasir" });

  async function fillClose(page: Page) {
    await page.getByTestId("close-physical").fill("133");
    await page.getByTestId("close-expenses").fill("0");
    await page.getByRole("button", { name: "Perbarui Pratinjau" }).click();
    await expect(page.getByText("Expected kas")).toBeVisible();
    await page.getByTestId("close-deposit").fill("165000");
    await page.getByTestId("close-reason").fill("Selisih stok uji R03");
  }

  test("commit lalu hilang: snapshot preview dan payload asli terkunci lintas reload", async ({
    page,
  }) => {
    await login(page, "kasir");
    await page.goto("/inventory/close");
    let mutations = 0;
    let lost = false;
    await page.route("**/api/close", async (route) => {
      if (!lost) {
        mutations += 1;
        lost = true;
        await route.fetch();
        await route.abort("failed");
        return;
      }
      await route.continue();
    });

    await fillClose(page);
    await page
      .getByRole("button", { name: "Tutup Shift", exact: true })
      .click();
    await expect(page.getByTestId("confirm-close-dialog")).toBeVisible();
    await page.getByRole("button", { name: "Confirm", exact: true }).click();
    await expect(
      page.getByText("Hasil penutupan shift belum pasti"),
    ).toBeVisible();
    await expect(page.getByText(/Shift #42/)).toBeVisible();
    await expect(page.getByTestId("close-physical")).toHaveValue("133");
    await expect(page.getByTestId("close-physical")).toBeDisabled();
    await expect(
      page.getByRole("button", { name: "Tutup Shift", exact: true }),
    ).toBeDisabled();
    await expect(
      page.getByRole("button", { name: "Perbarui Pratinjau" }),
    ).toBeDisabled();
    await dispatchFirstSubmit(page);
    expect(mutations).toBe(1);

    await page.reload();
    await expect(
      page.getByText("Hasil penutupan shift belum pasti"),
    ).toBeVisible();
    await expect(page.getByTestId("close-physical")).toHaveValue("133");
    await expect(page.getByTestId("close-deposit")).toHaveValue("165.000");
    await expect(page.getByTestId("close-reason")).toHaveValue(
      "Selisih stok uji R03",
    );
    await expect(page.getByText("Rp165.000").first()).toBeVisible();
    await dispatchFirstSubmit(page);
    expect(mutations).toBe(1);

    await completeManual(
      page,
      /Periksa bukti penutupan/,
      "recorded",
      /Bukti penutupan: Tidak ada shift aktif/,
    );
    await expect(page.getByText("Tidak ada shift aktif")).toBeVisible();
    expect(mutations).toBe(1);
  });

  test("abort sebelum commit: bukti own-active dan atestasi manual membuka formulir kosong", async ({
    page,
  }) => {
    await login(page, "kasir");
    await page.goto("/inventory/close");
    await page.route("**/api/close", async (route) => {
      await route.abort("failed");
    });
    await fillClose(page);
    await page
      .getByRole("button", { name: "Tutup Shift", exact: true })
      .click();
    await page.getByRole("button", { name: "Confirm", exact: true }).click();
    await expect(
      page.getByText("Hasil penutupan shift belum pasti"),
    ).toBeVisible();

    await completeManual(
      page,
      /Periksa bukti penutupan/,
      "not_recorded",
      /Shift #42 masih aktif/,
    );
    await expect(page.getByTestId("close-physical")).toHaveValue("0");
    await expect(page.getByTestId("close-expenses")).toHaveValue("0");
    await expect(page.getByTestId("close-deposit")).toHaveValue("0");
    await expect(
      page.getByRole("button", { name: "Tutup Shift", exact: true }),
    ).toBeEnabled();
  });

  test("sukses malformed mengunci dan HTTP definitif membuka kunci", async ({
    page,
  }) => {
    await login(page, "kasir");
    await page.goto("/inventory/close");
    let mode: "malformed" | "definitive" = "malformed";
    await page.route("**/api/close", async (route) => {
      if (mode === "malformed") {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({ ok: true }),
        });
      } else {
        await route.fulfill({
          status: 409,
          contentType: "application/json",
          body: JSON.stringify({
            ok: false,
            error: "Pratinjau kedaluwarsa pada server uji.",
          }),
        });
      }
    });
    await fillClose(page);
    await page
      .getByRole("button", { name: "Tutup Shift", exact: true })
      .click();
    await page.getByRole("button", { name: "Confirm", exact: true }).click();
    await expect(
      page.getByText("Hasil penutupan shift belum pasti"),
    ).toBeVisible();
    await page.reload();
    await expect(
      page.getByText("Hasil penutupan shift belum pasti"),
    ).toBeVisible();

    await completeManual(
      page,
      /Periksa bukti penutupan/,
      "not_recorded",
      /Shift #42 masih aktif/,
    );
    mode = "definitive";
    await fillClose(page);
    await page
      .getByRole("button", { name: "Tutup Shift", exact: true })
      .click();
    await page.getByRole("button", { name: "Confirm", exact: true }).click();
    await expect(
      page.getByText(/Pratinjau kedaluwarsa pada server uji/),
    ).toBeVisible();
    await expect(page.getByTestId("close-physical")).toBeEnabled();
  });
});

test.describe("R03 catalog", () => {
  test.use({ shift: "owner" });

  test("add commit lalu hilang: reload terkunci, bukti katalog menyelesaikan tanpa duplikat", async ({
    page,
  }) => {
    await login(page, "owner");
    await page.goto("/owner/catalog");
    await expect(
      page.getByRole("heading", { name: "Manajemen Katalog", exact: true }),
    ).toBeVisible();
    let mutations = 0;
    let lost = false;
    await page.route("**/api/catalog", async (route) => {
      const body = bodyOf(route);
      if (body.action === "add" && !lost) {
        mutations += 1;
        lost = true;
        await route.fetch();
        await route.abort("failed");
        return;
      }
      await route.continue();
    });

    await page.getByTestId("catalog-name").fill("Produk R03 Hilang");
    await page.getByTestId("catalog-price").fill("11000");
    await page.getByTestId("catalog-type").selectOption("eceran");
    await page.getByTestId("catalog-unit").fill("porsi");
    await page.getByTestId("catalog-stock-mode").selectOption("untracked");
    await page
      .getByTestId("catalog-category")
      .selectOption({ label: "Dimsum" });
    await page
      .getByRole("button", { name: "Tambah Produk", exact: true })
      .click();
    await expect(page.getByText("Hasil katalog belum pasti")).toBeVisible();
    await expect(page.getByText(/Produk R03 Hilang/)).toBeVisible();
    await expect(page.getByTestId("catalog-name")).toBeDisabled();
    await expect(
      page.getByRole("button", { name: "Tambah Produk", exact: true }),
    ).toBeDisabled();
    await dispatchFirstSubmit(page);
    expect(mutations).toBe(1);

    await page.reload();
    await expect(page.getByText("Hasil katalog belum pasti")).toBeVisible();
    await expect(page.getByTestId("catalog-name")).toHaveValue(
      "Produk R03 Hilang",
    );
    await dispatchFirstSubmit(page);
    expect(mutations).toBe(1);

    await completeManual(
      page,
      /Periksa bukti katalog/,
      "recorded",
      /Produk dengan data persis ditemukan/,
    );
    await expect(page.getByTestId("catalog-name")).toHaveValue("");
    const addedRow = page.getByRole("row", { name: /Produk R03 Hilang/ });
    await expect(
      addedRow.getByRole("cell", { name: "Produk R03 Hilang", exact: true }),
    ).toHaveCount(1);
    expect(mutations).toBe(1);
  });

  test("add abort sebelum commit: bukti tidak ditemukan lalu formulir kosong, tanpa produk baru", async ({
    page,
  }) => {
    await login(page, "owner");
    await page.goto("/owner/catalog");
    await page.route("**/api/catalog", async (route) => {
      if (bodyOf(route).action === "add") {
        await route.abort("failed");
        return;
      }
      await route.continue();
    });
    await page.getByTestId("catalog-name").fill("Produk R03 BelumCommit");
    await page.getByTestId("catalog-price").fill("9000");
    await page.getByTestId("catalog-unit").fill("pcs");
    await page.getByTestId("catalog-stock-mode").selectOption("untracked");
    await page
      .getByTestId("catalog-category")
      .selectOption({ label: "Dimsum" });
    await page
      .getByRole("button", { name: "Tambah Produk", exact: true })
      .click();
    await expect(page.getByText("Hasil katalog belum pasti")).toBeVisible();
    await completeManual(
      page,
      /Periksa bukti katalog/,
      "not_recorded",
      /Produk dengan data persis tidak ditemukan/,
    );
    await expect(page.getByTestId("catalog-name")).toHaveValue("");
    await expect(
      page.getByRole("cell", { name: "Produk R03 BelumCommit" }),
    ).toHaveCount(0);
  });

  test("update commit lalu hilang: bukti field persis menyelesaikan tanpa perubahan ganda", async ({
    page,
  }) => {
    await login(page, "owner");
    await page.goto("/owner/catalog");
    await page.getByTestId("catalog-name").fill("Produk R03 Update");
    await page.getByTestId("catalog-price").fill("10000");
    await page.getByTestId("catalog-unit").fill("pcs");
    await page.getByTestId("catalog-stock-mode").selectOption("untracked");
    await page
      .getByTestId("catalog-category")
      .selectOption({ label: "Dimsum" });
    await page
      .getByRole("button", { name: "Tambah Produk", exact: true })
      .click();
    const addedRow = page.getByRole("row", { name: /Produk R03 Update/ });
    await expect(
      addedRow.getByRole("cell", { name: "Produk R03 Update", exact: true }),
    ).toBeVisible();

    let lost = false;
    await page.route("**/api/catalog", async (route) => {
      if (bodyOf(route).action === "update" && !lost) {
        lost = true;
        await route.fetch();
        await route.abort("failed");
        return;
      }
      await route.continue();
    });
    const row = page.getByRole("row", { name: /Produk R03 Update/ });
    await row.getByRole("button", { name: "Edit", exact: true }).click();
    const editDialog = page.getByRole("dialog", { name: /Edit Produk #\d+/ });
    await expect(editDialog).toBeVisible();
    const editForm = editDialog;
    await editForm
      .getByRole("textbox", { name: "Nama produk" })
      .fill("Produk R03 Revisi");
    await editForm.getByRole("textbox", { name: "Harga" }).fill("12500");
    await page
      .getByRole("button", { name: "Simpan Perubahan", exact: true })
      .click();
    await expect(page.getByText("Hasil katalog belum pasti")).toBeVisible();
    await expect(page.getByText(/ID #|Produk R03 Revisi/)).toBeVisible();
    await page.reload();
    await expect(page.getByText("Hasil katalog belum pasti")).toBeVisible();
    await expect(page.getByRole("dialog", { name: /Edit Produk #\d+/ })).toBeVisible();
    await completeManual(
      page,
      /Periksa bukti katalog/,
      "recorded",
      /Produk dengan data persis ditemukan/,
    );
    const revisedRow = page.getByRole("row", { name: /Produk R03 Revisi/ });
    await expect(
      revisedRow.getByRole("cell", { name: "Produk R03 Revisi", exact: true }),
    ).toHaveCount(1);
    const oldRow = page.getByRole("row", { name: /Produk R03 Update/ });
    await expect(
      oldRow.getByRole("cell", { name: "Produk R03 Update", exact: true }),
    ).toHaveCount(0);
  });

  test("composition commit lalu hilang dan draft paket tetap dapat dipilih untuk komponen 5x8", async ({
    page,
  }) => {
    await login(page, "owner");
    await page.goto("/owner/catalog");

    await page.getByTestId("catalog-name").fill("Paket R03 Draft");
    await page.getByTestId("catalog-price").fill("30000");
    await page.getByTestId("catalog-type").selectOption("paket");
    await page.getByTestId("catalog-unit").fill("pcs");
    await page.getByTestId("catalog-stock-mode").selectOption("shared_pool");
    await page
      .getByTestId("catalog-category")
      .selectOption({ label: "Dimsum" });
    await page
      .getByRole("button", { name: "Tambah Produk", exact: true })
      .click();
    await expect(page.getByText(/ditambahkan/)).toBeVisible();
    // Paket baru tanpa komposisi tersimpan sebagai draft nonaktif; tab Semua
    // wajib dipakai agar baris tetap terlihat dan dapat diedit.
    await page.getByTestId("catalog-tab-semua").click();
    const draftRow = page.getByRole("row", { name: /Paket R03 Draft/ });
    await expect(draftRow).toBeVisible();
    const draftId = (
      await draftRow.getByRole("cell").first().innerText()
    ).trim();
    await draftRow.getByRole("button", { name: "Edit", exact: true }).click();
    const editForm = page.getByTestId("catalog-edit-modal").locator("form");
    await editForm.getByRole("combobox", { name: "Aktif" }).selectOption("0");
    await page
      .getByRole("button", { name: "Simpan Perubahan", exact: true })
      .click();
    // Setelah menyimpan, tab Semua sudah aktif; baris draft tetap tampil.
    await expect(
      page.getByRole("row", { name: /Paket R03 Draft/ }).getByText("Nonaktif"),
    ).toBeVisible();

    const packageSelect = page.getByRole("combobox", { name: "Paket" });
    const componentSelect = page.getByRole("combobox", { name: "Komponen" });
    await expect(
      packageSelect.locator("option").filter({ hasText: "Paket R03 Draft" }),
    ).toHaveCount(1);
    await packageSelect.selectOption(draftId);
    const shared = componentSelect
      .locator("option")
      .filter({ hasText: "Stok Gabungan Dimsum" })
      .first();
    await expect(shared).toHaveCount(1);
    await componentSelect.selectOption(
      (await shared.getAttribute("value")) ?? "",
    );
    await expect(packageSelect).toHaveValue(draftId);
    await expect(page.getByLabel(/Jumlah komponen/)).toHaveValue("8");
  });

  test("composition aktif commit lalu hilang: bukti komposisi menyelesaikan satu baris", async ({
    page,
  }) => {
    await login(page, "owner");
    await page.goto("/owner/catalog");
    await page.getByTestId("catalog-name").fill("Paket R03 Komposisi");
    await page.getByTestId("catalog-price").fill("31000");
    await page.getByTestId("catalog-type").selectOption("paket");
    await page.getByTestId("catalog-unit").fill("pcs");
    await page.getByTestId("catalog-stock-mode").selectOption("shared_pool");
    await page
      .getByTestId("catalog-category")
      .selectOption({ label: "Dimsum" });
    await page
      .getByRole("button", { name: "Tambah Produk", exact: true })
      .click();
    await expect(page.getByText(/ditambahkan/)).toBeVisible();
    // Paket baru tanpa komposisi tersimpan sebagai draft nonaktif; tampilkan
    // tab Semua sebelum mengambil ID dan membuat komposisi.
    await page.getByTestId("catalog-tab-semua").click();
    const row = page.getByRole("row", { name: /Paket R03 Komposisi/ });
    const pkgId = (await row.getByRole("cell").first().innerText()).trim();

    let mutations = 0;
    let lost = false;
    await page.route("**/api/package-composition", async (route) => {
      if (bodyOf(route).action === "add" && !lost) {
        mutations += 1;
        lost = true;
        await route.fetch();
        await route.abort("failed");
        return;
      }
      await route.continue();
    });
    await page.getByRole("combobox", { name: "Paket" }).selectOption(pkgId);
    const componentSelect = page.getByRole("combobox", { name: "Komponen" });
    const sharedValue = await componentSelect
      .locator("option")
      .filter({ hasText: "Stok Gabungan Dimsum" })
      .first()
      .getAttribute("value");
    if (!sharedValue) throw new Error("komponen bersama tidak tersedia");
    await componentSelect.selectOption(sharedValue);
    await page
      .getByRole("button", { name: "Tambah Komposisi", exact: true })
      .click();
    await expect(page.getByText("Hasil katalog belum pasti")).toBeVisible();
    await page.reload();
    await expect(page.getByText("Hasil katalog belum pasti")).toBeVisible();
    await completeManual(
      page,
      /Periksa bukti katalog/,
      "recorded",
      /Komposisi dengan ID persis ditemukan/,
    );
    await expect(
      page.getByText(/Paket R03 Komposisi → Stok Gabungan Dimsum × 8 pcs/),
    ).toHaveCount(1);
    expect(mutations).toBe(1);
  });

  test("catalog HTTP definitif membuka kunci dan sukses malformed mengunci", async ({
    page,
  }) => {
    await login(page, "owner");
    await page.goto("/owner/catalog");
    let mode: "definitive" | "malformed" = "definitive";
    await page.route("**/api/catalog", async (route) => {
      if (bodyOf(route).action !== "add") {
        await route.continue();
        return;
      }
      if (mode === "definitive") {
        await route.fulfill({
          status: 400,
          contentType: "application/json",
          body: JSON.stringify({
            ok: false,
            error: "Produk ditolak server uji.",
          }),
        });
      } else {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({ ok: true }),
        });
      }
    });
    await page.getByTestId("catalog-name").fill("Produk R03 Malformed");
    await page.getByTestId("catalog-price").fill("10000");
    await page.getByTestId("catalog-unit").fill("pcs");
    await page.getByTestId("catalog-stock-mode").selectOption("untracked");
    await page
      .getByTestId("catalog-category")
      .selectOption({ label: "Dimsum" });
    await page
      .getByRole("button", { name: "Tambah Produk", exact: true })
      .click();
    await expect(page.getByText(/Produk ditolak server uji/)).toBeVisible();
    await expect(page.getByTestId("catalog-name")).toBeEnabled();

    mode = "malformed";
    await page
      .getByRole("button", { name: "Tambah Produk", exact: true })
      .click();
    await expect(page.getByText("Hasil katalog belum pasti")).toBeVisible();
    await page.reload();
    await expect(page.getByText("Hasil katalog belum pasti")).toBeVisible();
    await expect(page.getByTestId("catalog-name")).toBeDisabled();
  });
});
