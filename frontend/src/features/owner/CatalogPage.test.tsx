// F3-EXT #91/R1: CatalogPage menyediakan pilihan stock_mode pada form
// create/edit; aktivasi tanpa mode valid dicegah UI (backend tetap otoritas).
import { describe, it, expect, beforeEach, vi } from "vitest";
import {
  render,
  screen,
  waitFor,
  fireEvent,
  within,
} from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

vi.mock("@/auth/store", () => ({
  getAuthState: () => ({ user: "owner", role: "owner" }),
}));

vi.mock("@/features/f3/api", () => ({
  listCatalog: vi.fn(),
  listCategories: vi.fn(),
  addCatalog: vi.fn(),
  updateCatalog: vi.fn(),
  listPackageComposition: vi.fn(),
}));

import { CatalogPage } from "./CatalogPage";
import {
  listCatalog,
  listCategories,
  addCatalog,
  updateCatalog,
  listPackageComposition,
} from "@/features/f3/api";

const mockedList = vi.mocked(listCatalog);
const mockedCats = vi.mocked(listCategories);
const mockedAdd = vi.mocked(addCatalog);
const mockedUpdate = vi.mocked(updateCatalog);
const mockedComp = vi.mocked(listPackageComposition);

const PRODUCTS = [
  {
    id: 5,
    name: "Stok Gabungan Dimsum",
    price: 0,
    type: "eceran",
    unit: "buah",
    branch_id: "PLAJU",
    is_active: 1,
    stock_mode: "independent",
    is_internal: 1,
    category_id: null,
  },
  {
    id: 20,
    name: "Paket Draft",
    price: 24000,
    type: "paket",
    unit: "pcs",
    branch_id: "PLAJU",
    is_active: 0,
    stock_mode: null,
    is_internal: 0,
    category_id: 1,
  },
  {
    id: 21,
    name: "Es Teh",
    price: 5000,
    type: "eceran",
    unit: "gelas",
    branch_id: "PLAJU",
    is_active: 1,
    stock_mode: "untracked",
    is_internal: 0,
    category_id: 2,
  },
];

function renderPage() {
  return render(
    <MemoryRouter initialEntries={["/catalog"]}>
      <CatalogPage />
    </MemoryRouter>,
  );
}

describe("CatalogPage stock_mode (F3-EXT #91)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.sessionStorage.clear();
    mockedList.mockResolvedValue({ ok: true, catalog: PRODUCTS } as never);
    mockedCats.mockResolvedValue({
      ok: true,
      categories: [
        { id: 1, name: "Dimsum", is_active: 1 },
        { id: 2, name: "Lainnya", is_active: 1 },
      ],
    } as never);
    mockedComp.mockResolvedValue({
      ok: true,
      package_composition: [],
    } as never);
    mockedAdd.mockResolvedValue({ ok: true, id: 99 } as never);
    mockedUpdate.mockResolvedValue({ ok: true } as never);
  });

  it("shows all three stock_mode choices on create form without a default", async () => {
    renderPage();
    const select = await screen.findByTestId("catalog-stock-mode");
    const labels = Array.from(select.querySelectorAll("option")).map(
      (o) => o.textContent,
    );
    expect(labels).toContain("Stok Mandiri");
    expect(labels).toContain("Stok Gabungan");
    expect(labels).toContain("Stok Tidak Dikelola");
    expect((select as HTMLSelectElement).value).toBe("");
    for (const option of Array.from(select.querySelectorAll("option"))) {
      if (option.value) {
        expect(option.textContent).not.toBe(option.value);
      }
    }
    expect(
      labels.some((label) =>
        ["shared_pool", "independent", "untracked"].includes(label ?? ""),
      ),
    ).toBe(false);
    const catSelect = await screen.findByTestId("catalog-category");
    const catLabels = Array.from(catSelect.querySelectorAll("option")).map(
      (o) => o.textContent,
    );
    expect(catLabels).toContain("Dimsum");
    expect(catLabels).toContain("Lainnya");
    expect((catSelect as HTMLSelectElement).value).toBe("");
  });

  it("blocks create without category at UI level", async () => {
    renderPage();
    await screen.findByTestId("catalog-category");
    fireEvent.change(screen.getByTestId("catalog-name"), {
      target: { value: "Produk Baru" },
    });
    fireEvent.change(screen.getByTestId("catalog-price"), {
      target: { value: "3000" },
    });
    fireEvent.change(screen.getByTestId("catalog-stock-mode"), {
      target: { value: "untracked" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Tambah Produk/ }));
    await screen.findByText(/Pilih kategori aktif untuk produk baru/);
    expect(mockedAdd).not.toHaveBeenCalled();
  });

  it("blocks active eceran create without stock_mode at UI level", async () => {
    renderPage();
    await screen.findByTestId("catalog-stock-mode");
    fireEvent.change(screen.getByTestId("catalog-name"), {
      target: { value: "Produk Baru" },
    });
    fireEvent.change(screen.getByTestId("catalog-price"), {
      target: { value: "3000" },
    });
    fireEvent.change(screen.getByTestId("catalog-category"), {
      target: { value: "2" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Tambah Produk/ }));
    await screen.findByText(/Pilih jenis stok untuk produk aktif/);
    expect(mockedAdd).not.toHaveBeenCalled();
  });

  it("sends chosen stock_mode and category on create", async () => {
    renderPage();
    await screen.findByTestId("catalog-stock-mode");
    fireEvent.change(screen.getByTestId("catalog-name"), {
      target: { value: "Produk Baru" },
    });
    fireEvent.change(screen.getByTestId("catalog-price"), {
      target: { value: "3000" },
    });
    fireEvent.change(screen.getByTestId("catalog-stock-mode"), {
      target: { value: "untracked" },
    });
    fireEvent.change(screen.getByTestId("catalog-category"), {
      target: { value: "2" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Tambah Produk/ }));
    await waitFor(() => expect(mockedAdd).toHaveBeenCalledTimes(1));
    expect(mockedAdd.mock.calls[0][0]).toMatchObject({
      name: "Produk Baru",
      stock_mode: "untracked",
      category_id: 2,
    });
  });

  it("blocks duplicate product name on create before calling API", async () => {
    renderPage();
    await screen.findByText("Es Teh");
    fireEvent.change(screen.getByTestId("catalog-name"), {
      target: { value: "  es   teh " },
    });
    fireEvent.change(screen.getByTestId("catalog-price"), {
      target: { value: "5000" },
    });
    fireEvent.change(screen.getByTestId("catalog-stock-mode"), {
      target: { value: "untracked" },
    });
    fireEvent.change(screen.getByTestId("catalog-category"), {
      target: { value: "2" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Tambah Produk/ }));
    await screen.findByText(/Nama produk sudah digunakan/);
    expect(mockedAdd).not.toHaveBeenCalled();
  });

  it("blocks duplicate product name when editing another product", async () => {
    renderPage();
    await screen.findByText("Es Teh");
    const editButtons = screen.getAllByRole("button", { name: /Edit/ });
    fireEvent.click(
      editButtons.find((b) =>
        b.closest("tr")?.textContent?.includes("Es Teh"),
      ) as HTMLElement,
    );
    const nameInputs = await screen.findAllByLabelText("Nama produk");
    fireEvent.change(nameInputs[1], { target: { value: "PAKET   DRAFT" } });
    fireEvent.click(screen.getByRole("button", { name: /Simpan Perubahan/ }));
    await screen.findByText(/Nama produk sudah digunakan/);
    expect(mockedUpdate).not.toHaveBeenCalled();
  });

  it("blocks eceran + shared_pool combination on create", async () => {
    renderPage();
    await screen.findByText("Es Teh");
    fireEvent.change(screen.getByTestId("catalog-name"), {
      target: { value: "Produk Kombinasi Salah" },
    });
    fireEvent.change(screen.getByTestId("catalog-price"), {
      target: { value: "5000" },
    });
    fireEvent.change(screen.getByTestId("catalog-stock-mode"), {
      target: { value: "shared_pool" },
    });
    fireEvent.change(screen.getByTestId("catalog-category"), {
      target: { value: "2" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Tambah Produk/ }));
    await screen.findByText(
      /Kombinasi tipe Eceran dan mode Stok Gabungan tidak valid/,
    );
    expect(mockedAdd).not.toHaveBeenCalled();
  });

  it("draft NULL-mode product remains editable; activation without mode is blocked at UI", async () => {
    renderPage();
    await screen.findByText("Es Teh");
    await screen.getByTestId("catalog-tab-nonaktif").click();
    await screen.findByText("Paket Draft");
    const editButtons = screen.getAllByRole("button", { name: /Edit/ });
    fireEvent.click(
      editButtons.find((b) =>
        b.closest("tr")?.textContent?.includes("Paket Draft"),
      ) as HTMLElement,
    );
    await screen.findByTestId("catalog-edit-stock-mode");
    fireEvent.change(screen.getByLabelText("Aktif"), {
      target: { value: "1" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Simpan Perubahan/ }));
    await screen.findByText(/Pilih jenis stok valid sebelum mengaktifkan/);
    expect(mockedUpdate).not.toHaveBeenCalled();
  });

  it("filters by status tabs and shows counts", async () => {
    renderPage();
    await screen.findByText("Es Teh");
    expect(screen.getByTestId("catalog-tab-aktif")).toHaveTextContent(
      /Aktif\s*\(2\)/,
    );
    expect(screen.getByTestId("catalog-tab-nonaktif")).toHaveTextContent(
      /Nonaktif\s*\(1\)/,
    );
    expect(screen.getByTestId("catalog-tab-semua")).toHaveTextContent(
      /Semua\s*\(3\)/,
    );
    expect(screen.queryByText("Paket Draft")).not.toBeInTheDocument();

    fireEvent.click(screen.getByTestId("catalog-tab-nonaktif"));
    expect(await screen.findByText("Paket Draft")).toBeInTheDocument();
    expect(screen.queryByText("Es Teh")).not.toBeInTheDocument();

    fireEvent.click(screen.getByTestId("catalog-tab-semua"));
    expect(await screen.findByText("Paket Draft")).toBeInTheDocument();
    expect(screen.getByText("Es Teh")).toBeInTheDocument();
  });

  it("searches by normalized name on every tab", async () => {
    renderPage();
    await screen.findByText("Es Teh");
    fireEvent.change(screen.getByTestId("catalog-search"), {
      target: { value: "  ES   TEH " },
    });
    expect(await screen.findByText("Es Teh")).toBeInTheDocument();
    expect(screen.queryByText("Paket Draft")).not.toBeInTheDocument();

    fireEvent.click(screen.getByTestId("catalog-tab-nonaktif"));
    fireEvent.change(screen.getByTestId("catalog-search"), {
      target: { value: "draft" },
    });
    expect(await screen.findByText("Paket Draft")).toBeInTheDocument();
    expect(screen.queryByText("Es Teh")).not.toBeInTheDocument();
  });

  it("paginates and returns to page 1 when search changes", async () => {
    const many = Array.from({ length: 25 }, (_, index) => ({
      id: 100 + index,
      name: `Produk ${String(index).padStart(2, "0")}`,
      price: 1000,
      type: "eceran",
      unit: "pcs",
      branch_id: "PLAJU",
      is_active: 1,
      stock_mode: "untracked",
      is_internal: 0,
      category_id: 1,
    }));
    mockedList.mockResolvedValue({ ok: true, catalog: many } as never);
    renderPage();
    expect(
      await screen.findByRole("row", { name: /Produk 00/ }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("row", { name: /Produk 24/ }),
    ).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Berikutnya" }));
    expect(
      await screen.findByRole("row", { name: /Produk 24/ }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("row", { name: /Produk 00/ }),
    ).not.toBeInTheDocument();

    fireEvent.change(screen.getByTestId("catalog-search"), {
      target: { value: "Produk" },
    });
    expect(
      await screen.findByRole("row", { name: /Produk 00/ }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("row", { name: /Produk 24/ }),
    ).not.toBeInTheDocument();
  });

  it("opens edit modal prefilled with type/unit and saves without losing tab", async () => {
    renderPage();
    await screen.findByText("Es Teh");
    const row = screen.getByRole("row", { name: /Es Teh/ });
    fireEvent.click(within(row).getByRole("button", { name: "Edit" }));
    const dialog = await screen.findByTestId("catalog-edit-modal");
    expect(within(dialog).getByLabelText("Nama produk")).toHaveValue("Es Teh");
    expect(within(dialog).getByTestId("catalog-edit-type")).toHaveValue(
      "eceran",
    );
    expect(within(dialog).getByTestId("catalog-edit-unit")).toHaveValue(
      "gelas",
    );
    expect(within(dialog).getByTestId("catalog-edit-category")).toHaveValue(
      "2",
    );

    fireEvent.change(within(dialog).getByLabelText("Nama produk"), {
      target: { value: "Es Teh Revisi" },
    });
    fireEvent.change(within(dialog).getByTestId("catalog-edit-unit"), {
      target: { value: "pcs" },
    });
    fireEvent.click(within(dialog).getByTestId("catalog-edit-save"));

    await waitFor(() => expect(mockedUpdate).toHaveBeenCalledTimes(1));
    expect(mockedUpdate.mock.calls[0][0]).toMatchObject({
      id: 21,
      name: "Es Teh Revisi",
      type: "eceran",
      unit: "pcs",
      is_active: 1,
      stock_mode: "untracked",
      category_id: 2,
    });
    await waitFor(() =>
      expect(
        screen.queryByTestId("catalog-edit-modal"),
      ).not.toBeInTheDocument(),
    );
    expect(screen.getByText(/Produk diperbarui/)).toBeVisible();
    expect(screen.getByTestId("catalog-tab-aktif")).toHaveAttribute(
      "aria-selected",
      "true",
    );
  });

  it("deactivates a product after confirmation and keeps the active tab", async () => {
    renderPage();
    await screen.findByText("Es Teh");
    const row = screen.getByRole("row", { name: /Es Teh/ });
    fireEvent.click(within(row).getByRole("button", { name: "Nonaktifkan" }));
    const dialog = await screen.findByTestId("catalog-status-dialog");
    expect(within(dialog).getByText(/Riwayat transaksi/)).toBeVisible();
    fireEvent.click(
      within(dialog).getByRole("button", { name: "Nonaktifkan" }),
    );

    await waitFor(() => expect(mockedUpdate).toHaveBeenCalledTimes(1));
    expect(mockedUpdate.mock.calls[0][0]).toMatchObject({
      id: 21,
      name: "Es Teh",
      is_active: 0,
      type: "eceran",
      unit: "gelas",
      stock_mode: "untracked",
      category_id: 2,
    });
    await waitFor(() =>
      expect(
        screen.queryByTestId("catalog-status-dialog"),
      ).not.toBeInTheDocument(),
    );
    expect(screen.getByText(/dinonaktifkan/)).toBeVisible();
    expect(screen.getByTestId("catalog-tab-aktif")).toHaveAttribute(
      "aria-selected",
      "true",
    );
  });

  it("reactivates a valid inactive product after confirmation", async () => {
    mockedList.mockResolvedValue({
      ok: true,
      catalog: [
        ...PRODUCTS,
        {
          id: 23,
          name: "Es Teh Nonaktif Valid",
          price: 6000,
          type: "eceran",
          unit: "gelas",
          branch_id: "PLAJU",
          is_active: 0,
          stock_mode: "untracked",
          is_internal: 0,
          category_id: 2,
        },
      ],
    } as never);
    renderPage();
    await screen.findByText("Es Teh");
    await screen.getByTestId("catalog-tab-nonaktif").click();
    await screen.findByText("Es Teh Nonaktif Valid");
    const row = screen.getByRole("row", { name: /Es Teh Nonaktif Valid/ });
    fireEvent.click(
      within(row).getByRole("button", { name: "Aktifkan Kembali" }),
    );
    const dialog = await screen.findByTestId("catalog-status-dialog");
    fireEvent.click(
      within(dialog).getByRole("button", { name: "Aktifkan Kembali" }),
    );

    await waitFor(() => expect(mockedUpdate).toHaveBeenCalledTimes(1));
    expect(mockedUpdate.mock.calls[0][0]).toMatchObject({
      id: 23,
      is_active: 1,
      type: "eceran",
      unit: "gelas",
      stock_mode: "untracked",
    });
    await waitFor(() =>
      expect(
        screen.queryByTestId("catalog-status-dialog"),
      ).not.toBeInTheDocument(),
    );
    expect(screen.getByText(/diaktifkan kembali/)).toBeVisible();
  });

  it("shows backend error when activating an invalid legacy product", async () => {
    mockedList.mockResolvedValue({
      ok: true,
      catalog: [
        ...PRODUCTS,
        {
          id: 24,
          name: "Legacy Eceran Shared UI",
          price: 12000,
          type: "eceran",
          unit: "pcs",
          branch_id: "PLAJU",
          is_active: 0,
          stock_mode: "shared_pool",
          is_internal: 0,
          category_id: 1,
        },
      ],
    } as never);
    mockedUpdate.mockRejectedValueOnce({
      type: "UNKNOWN",
      message: "Kombinasi tipe Eceran dan mode Stok Gabungan tidak valid",
      status: 400,
      retryable: false,
    });
    renderPage();
    await screen.findByText("Es Teh");
    await screen.getByTestId("catalog-tab-nonaktif").click();
    await screen.findByText("Legacy Eceran Shared UI");
    const row = screen.getByRole("row", { name: /Legacy Eceran Shared UI/ });
    fireEvent.click(
      within(row).getByRole("button", { name: "Aktifkan Kembali" }),
    );
    const dialog = await screen.findByTestId("catalog-status-dialog");
    fireEvent.click(
      within(dialog).getByRole("button", { name: "Aktifkan Kembali" }),
    );

    await waitFor(() =>
      expect(
        screen.getByText(
          /Kombinasi tipe Eceran dan mode Stok Gabungan tidak valid/,
        ),
      ).toBeVisible(),
    );
    expect(
      screen.queryByTestId("catalog-status-dialog"),
    ).not.toBeInTheDocument();
  });

  it("keeps the edit modal open and shows the backend error when save fails", async () => {
    renderPage();
    await screen.findByText("Es Teh");
    const row = screen.getByRole("row", { name: /Es Teh/ });
    fireEvent.click(within(row).getByRole("button", { name: "Edit" }));
    const dialog = await screen.findByTestId("catalog-edit-modal");
    fireEvent.change(within(dialog).getByLabelText("Nama produk"), {
      target: { value: "Es Teh Gagal" },
    });
    mockedUpdate.mockRejectedValueOnce({
      type: "UNKNOWN",
      message: "Backend menolak permintaan",
      status: 400,
      retryable: false,
    });
    fireEvent.click(within(dialog).getByTestId("catalog-edit-save"));

    await waitFor(() => expect(mockedUpdate).toHaveBeenCalledTimes(1));
    expect(await screen.findByText(/Backend menolak permintaan/)).toBeVisible();
    expect(screen.getByTestId("catalog-edit-modal")).toBeVisible();
  });

  it("keeps the current page after editing a product on page 2", async () => {
    const many = Array.from({ length: 25 }, (_, index) => ({
      id: 1000 + index,
      name: `Produk ${String(index).padStart(2, "0")}`,
      price: 1000,
      type: "eceran",
      unit: "pcs",
      branch_id: "PLAJU",
      is_active: 1,
      stock_mode: "untracked",
      is_internal: 0,
      category_id: 1,
    }));
    mockedList.mockResolvedValue({ ok: true, catalog: many } as never);
    renderPage();
    expect(
      await screen.findByRole("row", { name: /Produk 00/ }),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Berikutnya" }));
    const row = screen.getByRole("row", { name: /Produk 24/ });
    fireEvent.click(within(row).getByRole("button", { name: "Edit" }));
    const dialog = await screen.findByTestId("catalog-edit-modal");
    fireEvent.change(within(dialog).getByLabelText("Nama produk"), {
      target: { value: "Produk 24 Revisi" },
    });
    mockedList.mockResolvedValue({
      ok: true,
      catalog: many.map((product) =>
        product.id === 1024
          ? { ...product, name: "Produk 24 Revisi" }
          : product,
      ),
    } as never);
    fireEvent.click(within(dialog).getByTestId("catalog-edit-save"));

    await waitFor(() => expect(mockedUpdate).toHaveBeenCalledTimes(1));
    await waitFor(() =>
      expect(
        screen.queryByTestId("catalog-edit-modal"),
      ).not.toBeInTheDocument(),
    );
    expect(
      screen.getByRole("row", { name: /Produk 24 Revisi/ }),
    ).toBeInTheDocument();
    expect(screen.getByText(/Halaman 2 dari 2/)).toBeVisible();
  });
});
