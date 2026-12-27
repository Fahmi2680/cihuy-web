// BUG-UAT-002: duplicate Dimsum Mentai rows must not produce multiple active POS cards.
import { expect, login, test } from "./support";

test.use({ shift: "kasir" });

test("BUG-UAT-002: POS hanya menampilkan satu Dimsum Mentai aktif", async ({
  page,
  control,
}) => {
  // Active legacy duplicate without composition (must be hidden by backend/frontend)
  await control("db-query", {
    sql: "insert into catalog(name,price,type,unit,branch_id,is_active,stock_mode,category_id) values('Dimsum Mentai',22000,'eceran','pcs','PLAJU',1,'shared_pool',1)",
  });
  // Inactive historical duplicate (must stay hidden from POS)
  await control("db-query", {
    sql: "insert into catalog(name,price,type,unit,branch_id,is_active,stock_mode,category_id) values('Dimsum Mentai',22000,'paket','pcs','PLAJU',0,'shared_pool',1)",
  });

  await login(page, "kasir");
  await page.goto("/pos");
  await expect(page.getByText("POS • Shift Pagi")).toBeVisible();

  const dimsumMentaiCards = page.getByRole("button", {
    name: /Dimsum Mentai Rp20\.000 \/ pcs Stok Gabungan$/,
  });
  await expect(dimsumMentaiCards).toHaveCount(1);
  await dimsumMentaiCards.click();
  await expect(page.getByText("Subtotal (estimasi)")).toBeVisible();
});
