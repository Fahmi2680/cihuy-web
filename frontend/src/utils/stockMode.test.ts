import { describe, expect, it } from "vitest";
import { STOCK_MODE_LABELS, stockModeLabel } from "./stockMode";

describe("stockModeLabel", () => {
  it("memetakan ketiga enum ke label manusiawi", () => {
    expect(stockModeLabel("independent")).toBe("Stok Mandiri");
    expect(stockModeLabel("shared_pool")).toBe("Stok Gabungan");
    expect(stockModeLabel("untracked")).toBe("Stok Tidak Dikelola");
  });

  it("tidak mengubah nilai enum yang dikirim ke API", () => {
    expect(Object.keys(STOCK_MODE_LABELS).sort()).toEqual([
      "independent",
      "shared_pool",
      "untracked",
    ]);
  });

  it("menangani null, undefined, dan nilai kosong", () => {
    expect(stockModeLabel(null)).toBe("—");
    expect(stockModeLabel(undefined)).toBe("—");
    expect(stockModeLabel("")).toBe("—");
  });

  it("menyediakan label fallback untuk nilai asing", () => {
    expect(stockModeLabel("mode_baru")).toBe("Stok Tidak Dikenal");
  });
});
