import { expect, login, test } from "./support"

// WebKit smoke: jangkauan browser selain Chromium untuk empat titik paling penting.
// Dijalankan terpisah: npx playwright test src/tests/e2e/p2-webkit-smoke.spec.ts --browser=webkit
test.describe("WebKit smoke", () => {
  test.use({ shift: "kasir" })
  test("login form usable", async ({ page }) => {
    await page.goto("/login")
    await expect(page.getByLabel(/username/i)).toBeVisible()
    await expect(page.getByLabel(/^kata sandi/i)).toBeVisible()
    await expect(page.getByRole("button", { name: /^masuk$/i })).toBeEnabled()
  })

  test("owner catalog renders", async ({ page }) => {
    await login(page, "owner")
    await page.goto("/owner/catalog")
    await expect(
      page.getByRole("heading", { name: "Manajemen Katalog", exact: true }),
    ).toBeVisible()
  })

  test("kasir POS renders", async ({ page }) => {
    await login(page, "kasir")
    await page.goto("/pos")
    await expect(
      page.getByRole("heading", { name: "Katalog produk" }),
    ).toBeVisible()
  })

  test("transaction detail renders", async ({ page }) => {
    await login(page, "owner")
    await page.goto("/transactions/VIS-042")
    await expect(page.locator("main")).toContainText("VIS-042")
  })
})