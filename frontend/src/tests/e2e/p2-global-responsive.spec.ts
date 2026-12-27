import { test, expect, login } from "./support";
import { mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";

// Audit responsif global: setiap route Owner/Kasir pada 8 viewport.
// Bukti: PNG per route+viewport dan summary JSON berukuran metrik.
const VIEWPORTS = [
  { width: 1920, height: 1080 },
  { width: 1440, height: 900 },
  { width: 1366, height: 768 },
  { width: 1024, height: 768 },
  { width: 768, height: 1024 },
  { width: 430, height: 932 },
  { width: 390, height: 844 },
  { width: 360, height: 740 },
  { width: 320, height: 700 },
];

const LANDSCAPE = { width: 844, height: 390 };

const OWNER_ROUTES = [
  "/owner/dashboard",
  "/owner/catalog",
  "/owner/inventory",
  "/owner/accounts",
  "/owner/corrections",
  "/owner/reports",
  "/owner/qris-reconciliation",
  "/owner/backup",
];

const CASHIER_ROUTES = [
  "/dashboard",
  "/pos",
  "/inventory/open",
  "/inventory/delivery",
  "/inventory/history",
  "/inventory/close",
  "/history",
  "/shift-history",
  "/transactions/VIS-042",
];

const PHASE = process.env.RESP_PHASE ?? "before"
const RUN_ID = process.env.EVIDENCE_RUN_ID ?? "ux-p2-final"
const OUT = path.resolve("../.local/final-review", RUN_ID, "responsive", PHASE);

type Metrics = {
  viewport: { width: number; height: number };
  route: string;
  pageOverflowX: number;
  scrollWidth: number;
  clientWidth: number;
  scrollHeight: number;
  innerHeight: number;
  smallTargets: Array<{
    tag: string;
    text: string;
    cls: string;
    width: number;
    height: number;
  }>;
  clippedText: Array<{ tag: string; text: string; cls: string }>;
  tables: Array<{ cols: number; internalScroll: boolean }>;
  sidebar: { visible: boolean; width: number; overflowX: number };
  drawerToggleVisible: boolean;
  engine: string;
  emulation: string;
  dpr: number;
  ua: string;
  platform: string;
  touch: boolean;
};

async function measure(
  page: import("@playwright/test").Page,
  route: string,
  viewport: { width: number; height: number },
): Promise<Metrics> {
  await page.setViewportSize(viewport);
  await page.goto(route, { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(350);
  return page.evaluate(
    ({ route, viewport }) => {
      const doc = document.documentElement;
      const small = Array.from(
        document.querySelectorAll("button, a, input, select, textarea"),
      )
        .filter((el) => {
          const r = el.getBoundingClientRect();
          const s = getComputedStyle(el);
          if (s.display === "none" || s.visibility === "hidden") return false;
          return r.width > 0 && r.height > 0 && (r.width < 44 || r.height < 44);
        })
        .map((el) => {
          const r = el.getBoundingClientRect();
          return {
            tag: el.tagName,
            text: (
              el.getAttribute("aria-label") ??
              el.textContent ??
              ""
            )
              .trim()
              .replace(/\s+/g, " ")
              .slice(0, 50),
            cls: String(el.className ?? "").slice(0, 80),
            width: Math.round(r.width),
            height: Math.round(r.height),
          };
        });
      const clipped = Array.from(
        document.querySelectorAll("h1,h2,h3,p,span,td,th,label,a,button"),
      )
        .filter((el) => {
          if (!el.textContent?.trim()) return false;
          // Ikon material bukan teks; overflow di kontainer
          // ikon bukan temuan teks terpotong.
          if (
            el.classList.contains("material-symbols-outlined") ||
            el.closest(".material-symbols-outlined")
          )
            return false;
          const r = el.getBoundingClientRect();
          if (r.width === 0 || r.height === 0) return false;
          const s = getComputedStyle(el);
          if (s.overflow !== "hidden" && s.overflowX !== "hidden") return false;
          return el.scrollWidth > el.clientWidth + 1;
        })
        .slice(0, 8)
        .map((el) => ({
          tag: el.tagName,
          text: (el.textContent ?? "").trim().slice(0, 60),
          cls: String(el.className ?? "").slice(0, 80),
        }));
      const tables = Array.from(document.querySelectorAll("table")).map((t) => {
        const wrap = t.closest(".overflow-x-auto") ?? t.parentElement;
        return {
          cols: t.querySelectorAll("thead th").length,
          internalScroll: Boolean(
            wrap && wrap.scrollWidth > wrap.clientWidth + 1,
          ),
        };
      });
      const sidebar = document.querySelector(
        'aside, nav[aria-label], [data-testid="sidebar"]',
      ) as HTMLElement | null;
      const sidebarRect = sidebar?.getBoundingClientRect();
      const drawerToggle = document.querySelector(
        'button[aria-label*="menu navigasi" i], button[aria-label*="Buka menu" i]',
      );
      return {
        viewport,
        route,
        pageOverflowX: doc.scrollWidth - doc.clientWidth,
        scrollWidth: doc.scrollWidth,
        clientWidth: doc.clientWidth,
        scrollHeight: doc.scrollHeight,
        innerHeight: window.innerHeight,
        smallTargets: small,
        clippedText: clipped,
        tables,
        sidebar: sidebarRect
          ? {
              visible: sidebarRect.width > 0,
              width: Math.round(sidebarRect.width),
              overflowX: sidebar
                ? sidebar.scrollWidth - sidebar.clientWidth
                : 0,
            }
          : { visible: false, width: 0, overflowX: 0 },
        drawerToggleVisible: Boolean(drawerToggle),
        dpr: window.devicePixelRatio,
        ua: navigator.userAgent,
        platform: navigator.platform,
        touch: navigator.maxTouchPoints > 0,
      };
    },
    { route, viewport },
  );
}

async function runMatrix(
  page: import("@playwright/test").Page,
  role: "owner" | "kasir",
  routes: string[],
) {
  const results: Metrics[] = [];
  const context = page.context();
  for (const route of routes) {
    // Satu halaman baru per route: mencegah state/navigasi tertinggal dari
    // route sebelumnya (dialog, redirect) mengganggu pengukuran viewport.
    const routePage = await context.newPage();
    for (const viewport of VIEWPORTS) {
      console.log(`NAV ${role} ${route} @${viewport.width}x${viewport.height}`)
      const m: Metrics = {
        ...(await measure(routePage, route, viewport)),
        engine: "chromium",
        emulation: "viewport-only",
      }
      results.push(m)
      const dir = path.join(OUT, role, route.replace(/\//g, "_"));
      mkdirSync(dir, { recursive: true });
      await routePage.screenshot({
        path: path.join(dir, `${viewport.width}x${viewport.height}.png`),
        fullPage: false,
      });
    }
    await routePage.close();
  }
  writeFileSync(
    path.join(OUT, `${role}.json`),
    JSON.stringify(results, null, 2),
  );
  const bad = results.filter((r) => r.pageOverflowX !== 0);
  const clipped = results.filter((r) => r.clippedText.length > 0);
  const tooSmall = results
    .map((r) => ({
      route: r.route,
      viewport: r.viewport,
      targets: r.smallTargets.filter(
        (t) => t.width < 24 || t.height < 24,
      ),
    }))
    .filter((r) => r.targets.length > 0);
  const sidebarBad = results.filter((r) => {
    if (r.viewport.width >= 1024) {
      return !r.sidebar.visible || r.sidebar.overflowX !== 0;
    }
    return !r.drawerToggleVisible;
  });
  const tableScrollWide = results.filter(
    (r) =>
      r.viewport.width >= 1366 &&
      r.tables.some((t) => t.internalScroll),
  );
  console.log(
    `\n=== ${role.toUpperCase()} ${routes.length} routes x ${VIEWPORTS.length} viewports = ${results.length} ===`,
  );
  console.log(`page overflow X: ${bad.length}/${results.length}`);
  for (const r of bad.slice(0, 12))
    console.log(
      `  OVERFLOW ${r.route} @${r.viewport.width}x${r.viewport.height}: +${r.pageOverflowX}px`,
    );
  console.log(`clipped text rows: ${clipped.length}/${results.length}`);
  for (const r of clipped.slice(0, 12))
    console.log(
      `  CLIP ${r.route} @${r.viewport.width}x${r.viewport.height}: ${JSON.stringify(r.clippedText.slice(0, 3))}`,
    );
  console.log(
    `targets <24px: ${tooSmall.length}/${results.length} (${tooSmall.reduce((n, r) => n + r.targets.length, 0)} elemen)`,
  );
  for (const r of tooSmall.slice(0, 8))
    console.log(
      `  SMALL ${r.route} @${r.viewport.width}x${r.viewport.height}: ${JSON.stringify(r.targets.slice(0, 4))}`,
    );
  console.log(
    `sidebar desktop/drawer issues: ${sidebarBad.length}/${results.length}`,
  );
  for (const r of sidebarBad.slice(0, 8))
    console.log(
      `  SIDEBAR ${r.route} @${r.viewport.width}x${r.viewport.height}: ${JSON.stringify(r.sidebar)} drawer=${r.drawerToggleVisible}`,
    );
  console.log(
    `table internal scroll >=1366: ${tableScrollWide.length}/${results.length}`,
  );
  for (const r of tableScrollWide.slice(0, 8))
    console.log(
      `  TABLESCOLLIDE ${r.route} @${r.viewport.width}x${r.viewport.height}: ${JSON.stringify(r.tables)}`,
    );
  expect(bad, "tidak boleh ada horizontal overflow di level halaman").toEqual(
    [],
  );
  expect(clipped, "tidak boleh ada teks terpotong di level halaman").toEqual(
    [],
  );
  expect(tooSmall, "tombol/input tidak boleh di bawah 24x24 px (WCAG AA)").toEqual(
    [],
  );
  expect(
    sidebarBad,
    "sidebar harus tampil tanpa overflow di desktop, drawer toggle di mobile",
  ).toEqual([]);
  expect(
    tableScrollWide,
    "tabel tidak boleh scroll internal di lebar >=1366",
  ).toEqual([]);
}

test("global responsive matrix owner: 8 route x 9 viewport", async ({
  page,
}) => {
  test.setTimeout(300_000)
  await login(page, "owner")
  await runMatrix(page, "owner", OWNER_ROUTES)
})

test("global responsive matrix kasir: 9 route x 9 viewport", async ({
  page,
}) => {
  test.setTimeout(300_000)
  await page.goto("/login")
  await login(page, "kasir")
  await runMatrix(page, "kasir", CASHIER_ROUTES)
})

test.describe("landscape short POS and catalog dialog", () => {
  test.use({ shift: "kasir" })

  test("landscape short POS and catalog dialog: 844x390", async ({
    page,
    browser,
  }) => {
  test.setTimeout(120_000)
  await login(page, "owner")
  await page.setViewportSize(LANDSCAPE)
  await page.goto("/owner/catalog")
  await expect(
    page.getByRole("heading", { name: "Manajemen Katalog", exact: true }),
  ).toBeVisible()

  // The add form is inline on the catalog page; check its submit is reachable.
  const addHeading = page.getByRole("heading", { name: "Tambah Produk", level: 2 })
  await expect(addHeading).toBeVisible()
  const addSubmit = page
    .getByRole("button", { name: "Tambah Produk", exact: true })
    .last()
  await expect(addSubmit).toBeVisible()
  await addSubmit.scrollIntoViewIfNeeded()
  await expect(addSubmit).toBeVisible()

  // The catalog dialog is the Foto Produk dialog; the add form is inline above.
  const row = page.locator("tbody tr").first()
  const fotoTrigger = row.getByRole("button", { name: "Foto" })
  await expect(fotoTrigger).toBeVisible()
  await fotoTrigger.click()
  const dialog = page
    .getByTestId("catalog-photo-dialog")
    .locator('[role="dialog"]')
  await expect(dialog).toBeVisible()
  const dialogMetrics = await dialog.evaluate((el) => {
    const d = el as HTMLElement
    return { scrollHeight: d.scrollHeight, clientHeight: d.clientHeight }
  })
  expect(dialogMetrics.scrollHeight).toBeGreaterThanOrEqual(dialogMetrics.clientHeight)
  const close = dialog.getByRole("button", { name: /Tutup/ })
  await expect(close).toBeVisible()
  await close.scrollIntoViewIfNeeded()
  await expect(close).toBeVisible()
  await page.keyboard.press("Escape")
  await expect(dialog).toBeHidden()
  await expect(fotoTrigger).toBeFocused()

  // Use a fresh context for the kasir POS so the owner session cannot
  // change the login form mid-fill.
  const context = await browser.newContext({ viewport: LANDSCAPE })
  const kasirPage = await context.newPage()
  try {
    await login(kasirPage, "kasir")
    await kasirPage.goto("/pos")
    await expect(
      kasirPage.getByRole("heading", { name: "Katalog produk" }),
    ).toBeVisible()
    const catalog = kasirPage.locator('section[aria-label="Katalog produk"]')
    const cart = kasirPage.locator(
      'aside[aria-label="Keranjang dan pembayaran"]',
    )
    await expect(catalog).toBeVisible()
    await expect(cart).toBeVisible()
    const overflow = await kasirPage.evaluate(
      () =>
        document.documentElement.scrollWidth -
        document.documentElement.clientWidth,
    )
    expect(overflow).toBe(0)
  } finally {
    await context.close()
  }
  })
})

test("mobile touch primary action: Catalog Tambah Produk at 390/320", async ({
  browser,
}) => {
  for (const viewport of [
    { width: 390, height: 844 },
    { width: 320, height: 700 },
  ]) {
    const context = await browser.newContext({
      viewport,
      hasTouch: true,
      isMobile: true,
      deviceScaleFactor: 2,
    })
    const page = await context.newPage()
    await login(page, "owner")
    await page.goto("/owner/catalog")
    const trigger = page.getByRole("button", {
      name: "Tambah Produk",
      exact: true,
    })
    await expect(trigger).toBeVisible()
    const box = await trigger.boundingBox()
    expect(box).not.toBeNull()
    expect(box!.width).toBeGreaterThanOrEqual(44)
    expect(box!.height).toBeGreaterThanOrEqual(44)
    await context.close()
  }
})
