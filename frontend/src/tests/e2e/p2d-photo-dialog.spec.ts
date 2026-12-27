import { expect, login, test } from "./support";

test.describe("P2-D photo dialog accessibility", () => {
  test.use({ shift: "owner" });

  test("Foto Produk dialog has focus containment, Escape, and focus restoration", async ({
    page,
  }) => {
    await login(page, "owner");
    await page.goto("/owner/catalog");
    await expect(page.getByRole("heading", { name: /Katalog/ })).toBeVisible();

    const row = page.locator("tbody tr").first();
    const trigger = row.getByRole("button", { name: "Foto" });
    await expect(trigger).toBeVisible();
    await trigger.click();

    const dialog = page
      .getByTestId("catalog-photo-dialog")
      .locator('[role="dialog"]');
    await expect(dialog).toBeVisible();
    await expect(dialog).toHaveAttribute("role", "dialog");

    const inDialog = await page.evaluate(() => {
      const active = document.activeElement;
      const dialog = document.querySelector('[role="dialog"]');
      return Boolean(active && dialog?.contains(active));
    });
    expect(inDialog).toBe(true);

    const backgroundInert = await page.evaluate(() => {
      const root = document.querySelector(
        '[data-testid="catalog-photo-dialog"]',
      );
      if (!root) return false;
      return Array.from(document.body.children)
        .filter((node) => node !== root)
        .every((node) => (node as HTMLElement).inert);
    });
    expect(backgroundInert).toBe(true);

    await page.keyboard.press("Escape");
    await expect(dialog).toBeHidden();
    await expect(trigger).toBeFocused();
  });
});
