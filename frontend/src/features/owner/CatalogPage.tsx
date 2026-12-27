// F3-C: Manajemen katalog & komposisi paket (SCR-O-04/05/06/07) — Owner.
import { stockModeLabel } from "@/utils/stockMode";
import { useCallback, useEffect, useId, useState } from "react";
import { useOutletContext } from "react-router-dom";
import {
  listCatalog,
  listCategories,
  addCatalog,
  updateCatalog,
  listPackageComposition,
  addPackageComposition,
  type CatalogItem,
  type PackageCompositionItem,
  type ProductCategoryItem,
} from "@/features/f3/api";
import {
  Button,
  FormField,
  IntegerInput,
  CurrencyInput,
  TextInput,
  Alert,
  LoadingSkeleton,
  StatusBadge,
  EmptyState,
  Modal,
  ConfirmationDialog,
} from "@/components/ui";
import { Header } from "@/components/layout/Header";
import { formatCurrency } from "@/types/index";
import {
  classifyMutationOutcome,
  clearPendingMutation,
  currentPendingOwner,
  freezeExactPayload,
  isSafeIntegerValue,
  mutationErrorMessage,
  readPendingMutation,
  writePendingMutation,
  type PendingMutation,
} from "@/features/f3/pendingMutation";
import {
  PendingMutationPanel,
  type ManualOutcome,
} from "@/features/f3/PendingMutationPanel";
import { ProductImage } from "@/features/f8/ProductImage";
import { CatalogPhotoManager } from "@/features/f8/CatalogPhotoManager";
import { DialogSurface } from "@/components/ui/DialogSurface";

type CatalogPendingPayload =
  | {
      operation: "add";
      name: string;
      price: number;
      type: string;
      unit: string;
      branch_id?: string;
      stock_mode?: string | null;
      category_id?: number | null;
    }
  | {
      operation: "update";
      id: number;
      name: string;
      price: number;
      is_active: number;
      stock_mode?: string | null;
      category_id?: number | null;
      type: string;
      unit: string;
    }
  | {
      operation: "composition";
      package_id: number;
      component_id: number;
      quantity: number;
    };

type CatalogStatusAction = {
  product: CatalogItem;
  action: "activate" | "deactivate";
};

function normalizeProductName(value: string): string {
  return value.trim().toLowerCase().replace(/\s+/g, " ");
}

const CATALOG_PAGE_SIZE = 20;

export function CatalogPage() {
  const context = useOutletContext<{ toggleDrawer: () => void }>();
  const toggleDrawer = context?.toggleDrawer ?? (() => {});
  const modalTitleId = useId();
  const photoTitleId = useId();
  const [products, setProducts] = useState<CatalogItem[]>([]);
  const [photoProduct, setPhotoProduct] = useState<CatalogItem | null>(null);
  const [photoNotice, setPhotoNotice] = useState<string | null>(null);
  const [categories, setCategories] = useState<ProductCategoryItem[]>([]);
  const [compositions, setCompositions] = useState<PackageCompositionItem[]>(
    [],
  );
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [tab, setTab] = useState<"aktif" | "nonaktif" | "semua">("aktif");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [statusAction, setStatusAction] = useState<CatalogStatusAction | null>(
    null,
  );
  const [statusSubmitting, setStatusSubmitting] = useState(false);

  // add form
  const [name, setName] = useState("");
  const [price, setPrice] = useState<number | null>(0);
  const [type, setType] = useState("eceran");
  const [unit, setUnit] = useState("pcs");
  const [stockMode, setStockMode] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [submitting, setSubmitting] = useState(false);

  // edit form
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editName, setEditName] = useState("");
  const [editPrice, setEditPrice] = useState<number | null>(0);
  const [editActive, setEditActive] = useState(1);
  const [editStockMode, setEditStockMode] = useState("");
  const [editCategoryId, setEditCategoryId] = useState("");
  const [editType, setEditType] = useState("eceran");
  const [editUnit, setEditUnit] = useState("pcs");

  // composition add form
  const [pkgId, setPkgId] = useState<number | null>(null);
  const [compId, setCompId] = useState<number | null>(null);
  const [compQty, setCompQty] = useState<number | null>(8);
  const [pending, setPending] =
    useState<PendingMutation<CatalogPendingPayload> | null>(null);
  const [checkingEvidence, setCheckingEvidence] = useState(false);
  const [evidenceText, setEvidenceText] = useState<string | null>(null);
  const [evidenceFailed, setEvidenceFailed] = useState(false);
  const [manualOutcome, setManualOutcome] = useState<ManualOutcome | null>(
    null,
  );
  const [evidenceOutcome, setEvidenceOutcome] = useState<ManualOutcome | null>(
    null,
  );
  const [attested, setAttested] = useState(false);
  const locked = pending !== null;

  const applyPendingFields = useCallback((payload: CatalogPendingPayload) => {
    if (payload.operation === "add") {
      setName(payload.name);
      setPrice(payload.price);
      setType(payload.type);
      setUnit(payload.unit);
      setStockMode(payload.stock_mode ?? "");
      setCategoryId(
        payload.category_id != null ? String(payload.category_id) : "",
      );
    } else if (payload.operation === "update") {
      setEditingId(payload.id);
      setEditName(payload.name);
      setEditPrice(payload.price);
      setEditActive(payload.is_active);
      setEditStockMode(payload.stock_mode ?? "");
      setEditCategoryId(
        payload.category_id != null ? String(payload.category_id) : "",
      );
      setEditType(payload.type);
      setEditUnit(payload.unit);
    } else {
      setPkgId(payload.package_id);
      setCompId(payload.component_id);
      setCompQty(payload.quantity);
    }
  }, []);

  const resetAllForms = useCallback(() => {
    setName("");
    setPrice(0);
    setType("eceran");
    setUnit("pcs");
    setStockMode("");
    setCategoryId("");
    setEditingId(null);
    setEditName("");
    setEditPrice(0);
    setEditActive(1);
    setEditStockMode("");
    setEditCategoryId("");
    setEditType("eceran");
    setEditUnit("pcs");
    setPkgId(null);
    setCompId(null);
    setCompQty(8);
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    const owner = currentPendingOwner();
    const existing = owner
      ? readPendingMutation<CatalogPendingPayload>(owner, "catalog")
      : null;
    if (existing) {
      setPending(existing);
      applyPendingFields(existing.payload);
    }
    try {
      const [catR, compR, catsR] = await Promise.allSettled([
        listCatalog(),
        listPackageComposition(),
        listCategories(),
      ]);
      if (catR.status !== "fulfilled") throw new Error("katalog");
      setProducts(catR.value?.catalog ?? []);
      if (compR.status === "fulfilled")
        setCompositions(compR.value?.package_composition ?? []);
      if (catsR.status === "fulfilled" && catsR.value) {
        setCategories(catsR.value.categories.filter((c) => c.is_active === 1));
      } else {
        setCategories([]);
        setError(
          "Gagal memuat kategori produk. Produk baru tidak dapat ditambahkan sampai kategori tersedia.",
        );
        return;
      }
      setError(null);
    } catch {
      setError("Gagal memuat katalog.");
    } finally {
      setLoading(false);
    }
  }, [applyPendingFields]);

  useEffect(() => {
    void load();
  }, [load]);

  const beginMutation = (
    payload: CatalogPendingPayload,
  ): PendingMutation<CatalogPendingPayload> | null => {
    const owner = currentPendingOwner();
    if (!owner) {
      setError("Sesi tidak berlaku. Silakan masuk kembali.");
      return null;
    }
    const record = writePendingMutation(owner, {
      kind: "catalog",
      owner,
      payload: freezeExactPayload(payload),
    });
    if (record.storageFailed) {
      setError(
        "Penyimpanan pengaman hasil tidak tersedia, jadi operasi katalog tidak dikirim. Muat ulang tab lalu coba lagi.",
      );
      return null;
    }
    setPending(record);
    setEvidenceText(null);
    setEvidenceFailed(false);
    setManualOutcome(null);
    setEvidenceOutcome(null);
    setAttested(false);
    setError(null);
    setNotice(null);
    return record;
  };

  const clearLockedMutation = () => {
    if (pending) clearPendingMutation(pending.owner, "catalog");
    setPending(null);
    setEvidenceText(null);
    setEvidenceFailed(false);
    setManualOutcome(null);
    setEvidenceOutcome(null);
    setAttested(false);
  };

  const clearMutationRecord = (
    record: PendingMutation<CatalogPendingPayload>,
  ) => {
    clearPendingMutation(record.owner, "catalog");
    setPending(null);
    setEvidenceText(null);
    setEvidenceFailed(false);
    setManualOutcome(null);
    setEvidenceOutcome(null);
    setAttested(false);
  };

  const finishDefinitive = (record: PendingMutation<CatalogPendingPayload>) =>
    clearMutationRecord(record);

  const productNameById = new Map(products.map((p) => [p.id, p.name]));
  const pendingSummary = pending
    ? (() => {
        const p = pending.payload;
        if (p.operation === "add")
          return `Tambah produk: ${p.name} · ${formatCurrency(p.price)} · ${p.type} · ${p.unit}${p.category_id != null ? ` · kategori #${p.category_id}` : ""}.`;
        if (p.operation === "update")
          return `Ubah produk ID #${p.id}: ${p.name} · ${formatCurrency(p.price)} · aktif ${p.is_active ? "ya" : "tidak"}${p.category_id != null ? ` · kategori #${p.category_id}` : ""}.`;
        return `Komposisi paket ${productNameById.get(p.package_id) ?? `#${p.package_id}`} → komponen ${productNameById.get(p.component_id) ?? `#${p.component_id}`} × ${p.quantity} pcs.`;
      })()
    : "";

  const checkEvidence = async () => {
    if (!pending || checkingEvidence) return;
    setCheckingEvidence(true);
    setEvidenceText(null);
    setEvidenceFailed(false);
    setManualOutcome(null);
    setEvidenceOutcome(null);
    setAttested(false);
    try {
      const p = pending.payload;
      if (p.operation === "composition") {
        const res = await listPackageComposition();
        if (!res || !Array.isArray(res.package_composition))
          throw new Error("Respons bukti komposisi tidak lengkap.");
        setCompositions(res.package_composition);
        const found = res.package_composition.some(
          (c) =>
            c.package_id === p.package_id &&
            c.component_id === p.component_id &&
            c.quantity === p.quantity,
        );
        setEvidenceOutcome(found ? "recorded" : "not_recorded");
        setEvidenceText(
          found
            ? "Bukti katalog: Komposisi dengan ID persis ditemukan pada daftar server."
            : "Bukti katalog: Komposisi dengan ID persis tidak ditemukan pada daftar server.",
        );
      } else {
        const res = await listCatalog();
        if (!res || !Array.isArray(res.catalog))
          throw new Error("Respons bukti katalog tidak lengkap.");
        setProducts(res.catalog);
        const found =
          p.operation === "add"
            ? res.catalog.some(
                (item) =>
                  item.name === p.name &&
                  item.price === p.price &&
                  item.type === p.type &&
                  item.unit === p.unit &&
                  (!p.branch_id || item.branch_id === p.branch_id) &&
                  (p.category_id == null || item.category_id === p.category_id),
              )
            : res.catalog.some(
                (item) =>
                  item.id === p.id &&
                  item.name === p.name &&
                  item.price === p.price &&
                  item.is_active === p.is_active &&
                  (p.category_id == null || item.category_id === p.category_id),
              );
        setEvidenceOutcome(found ? "recorded" : "not_recorded");
        setEvidenceText(
          found
            ? "Bukti katalog: Produk dengan data persis ditemukan pada daftar server."
            : "Bukti katalog: Produk dengan data persis tidak ditemukan pada daftar server.",
        );
      }
    } catch {
      setEvidenceFailed(true);
      setEvidenceText(
        "Pemeriksaan bukti gagal atau responsnya tidak lengkap. Kunci tetap aktif; periksa kembali.",
      );
    } finally {
      setCheckingEvidence(false);
    }
  };

  const completeManualReconciliation = () => {
    if (
      !pending ||
      checkingEvidence ||
      evidenceFailed ||
      !evidenceText ||
      evidenceOutcome === null ||
      manualOutcome === null ||
      manualOutcome !== evidenceOutcome ||
      !attested
    )
      return;
    clearLockedMutation();
    resetAllForms();
    setNotice(
      "Rekonsiliasi manual selesai. Formulir kosong aktif kembali; tidak ada pengiriman ulang operasi lama.",
    );
    void load();
  };

  const pendingPanel = pending ? (
    <PendingMutationPanel
      title="Hasil katalog belum pasti"
      summary={pendingSummary}
      checkLabel="Periksa bukti katalog"
      onCheck={() => void checkEvidence()}
      checking={checkingEvidence}
      evidenceText={evidenceText}
      evidenceFailed={evidenceFailed}
      outcome={manualOutcome}
      onOutcomeChange={setManualOutcome}
      attested={attested}
      onAttestedChange={setAttested}
      onComplete={completeManualReconciliation}
      completeDisabled={checkingEvidence}
      expectedOutcome={evidenceOutcome}
    />
  ) : null;

  const handleAdd = async (event: React.FormEvent) => {
    event.preventDefault();
    if (locked || submitting) return;
    if (price === null || !name.trim() || !unit.trim()) {
      setError("Nama, harga, dan unit wajib diisi; harga harus > 0.");
      return;
    }
    if (!categoryId) {
      setError("Pilih kategori aktif untuk produk baru.");
      return;
    }
    if (type === "eceran" && !stockMode) {
      setError(
        "Pilih jenis stok untuk produk aktif (eceran). Produk draft (paket) boleh tanpa jenis stok.",
      );
      return;
    }
    if (type === "eceran" && stockMode === "shared_pool") {
      setError(
        "Kombinasi tipe Eceran dan mode Stok Gabungan tidak valid. Pilih tipe Paket untuk mode Stok Gabungan.",
      );
      return;
    }
    const trimmedName = name.trim();
    if (
      products.some(
        (p) =>
          normalizeProductName(p.name) === normalizeProductName(trimmedName),
      )
    ) {
      setError("Nama produk sudah digunakan. Gunakan nama lain.");
      return;
    }
    const payload: CatalogPendingPayload = {
      operation: "add",
      name: trimmedName,
      price,
      type,
      unit: unit.trim(),
      stock_mode: stockMode || null,
      category_id: Number(categoryId),
    };
    const record = beginMutation(payload);
    if (!record) return;
    setSubmitting(true);
    try {
      const res = await addCatalog({
        name: payload.name,
        price: payload.price,
        type: payload.type,
        unit: payload.unit,
        branch_id: payload.branch_id,
        stock_mode: payload.stock_mode,
        category_id: payload.category_id,
      });
      if (!res) {
        finishDefinitive(record);
        setError("Sesi tidak berlaku.");
        return;
      }
      if (!isSafeIntegerValue(res.id) || res.id <= 0)
        throw new Error("Respons server tidak lengkap untuk tambah produk.");
      finishDefinitive(record);
      setNotice(`Produk "${payload.name}" ditambahkan (id ${res.id}).`);
      setName("");
      setPrice(0);
      setStockMode("");
      setCategoryId("");
      await load();
    } catch (e) {
      if (classifyMutationOutcome(e) === "definitive") {
        finishDefinitive(record);
        setError(mutationErrorMessage(e, "Gagal menambah produk."));
      } else {
        setError(
          "Hasil tambah produk belum pasti. Operasi asli tetap terkunci sampai direkonsiliasi.",
        );
      }
    } finally {
      setSubmitting(false);
    }
  };

  const startEdit = (p: CatalogItem) => {
    if (locked || submitting) return;
    setEditingId(p.id);
    setEditName(p.name);
    setEditPrice(p.price);
    setEditActive(p.is_active);
    setEditStockMode(p.stock_mode ?? "");
    setEditCategoryId(p.category_id != null ? String(p.category_id) : "");
    setEditType(p.type);
    setEditUnit(p.unit);
  };

  const closeEditModal = () => {
    if (locked || submitting) return;
    setEditingId(null);
  };

  const handleUpdate = async (event: React.FormEvent) => {
    event.preventDefault();
    if (locked || submitting) return;
    if (
      editingId === null ||
      editPrice === null ||
      !editName.trim() ||
      !editUnit.trim()
    ) {
      setError("Lengkapi data edit.");
      return;
    }
    if (editActive === 1 && !editStockMode) {
      setError("Pilih jenis stok valid sebelum mengaktifkan produk.");
      return;
    }
    if (!editCategoryId) {
      setError("Pilih kategori aktif untuk produk.");
      return;
    }
    const trimmedEditName = editName.trim();
    const current = products.find((p) => p.id === editingId);
    if (!current) {
      setError("Produk tidak ditemukan. Muat ulang daftar.");
      return;
    }
    if (
      editType === "eceran" &&
      editStockMode === "shared_pool" &&
      (current.type !== "eceran" ||
        current.stock_mode !== "shared_pool" ||
        editActive === 1)
    ) {
      setError(
        "Kombinasi tipe Eceran dan mode Stok Gabungan tidak valid. Pilih tipe Paket untuk mode Stok Gabungan.",
      );
      return;
    }
    const nameChanged =
      normalizeProductName(trimmedEditName) !==
      normalizeProductName(current.name);
    if (
      nameChanged &&
      products.some(
        (p) =>
          p.id !== editingId &&
          normalizeProductName(p.name) ===
            normalizeProductName(trimmedEditName),
      )
    ) {
      setError("Nama produk sudah digunakan. Gunakan nama lain.");
      return;
    }
    const payload: CatalogPendingPayload = {
      operation: "update",
      id: editingId,
      name: trimmedEditName,
      price: editPrice,
      is_active: editActive,
      stock_mode: editStockMode || null,
      category_id: Number(editCategoryId),
      type: editType,
      unit: editUnit.trim(),
    };
    const record = beginMutation(payload);
    if (!record) return;
    setSubmitting(true);
    try {
      const res = await updateCatalog({
        id: payload.id,
        name: payload.name,
        price: payload.price,
        is_active: payload.is_active,
        stock_mode: payload.stock_mode,
        category_id: payload.category_id,
        type: payload.type,
        unit: payload.unit,
      });
      if (!res) {
        finishDefinitive(record);
        setError("Sesi tidak berlaku.");
        return;
      }
      if (res.ok !== true)
        throw new Error("Respons server tidak lengkap untuk ubah produk.");
      finishDefinitive(record);
      setNotice("Produk diperbarui.");
      setEditingId(null);
      await load();
    } catch (e) {
      if (classifyMutationOutcome(e) === "definitive") {
        finishDefinitive(record);
        setError(mutationErrorMessage(e, "Gagal memperbarui produk."));
      } else {
        setError(
          "Hasil ubah produk belum pasti. Operasi asli tetap terkunci sampai direkonsiliasi.",
        );
      }
    } finally {
      setSubmitting(false);
    }
  };

  const handleToggleStatus = async () => {
    if (!statusAction || statusSubmitting) return;
    const product = statusAction.product;
    const nextActive = statusAction.action === "activate" ? 1 : 0;
    const payload: CatalogPendingPayload = {
      operation: "update",
      id: product.id,
      name: product.name,
      price: product.price,
      is_active: nextActive,
      stock_mode: product.stock_mode ?? null,
      category_id: product.category_id ?? null,
      type: product.type,
      unit: product.unit,
    };
    const record = beginMutation(payload);
    if (!record) return;
    setStatusSubmitting(true);
    try {
      const res = await updateCatalog({
        id: payload.id,
        name: payload.name,
        price: payload.price,
        is_active: payload.is_active,
        stock_mode: payload.stock_mode,
        category_id: payload.category_id,
        type: payload.type,
        unit: payload.unit,
      });
      if (!res) {
        finishDefinitive(record);
        setStatusAction(null);
        setError("Sesi tidak berlaku.");
        return;
      }
      if (res.ok !== true)
        throw new Error(
          "Respons server tidak lengkap untuk ubah status produk.",
        );
      finishDefinitive(record);
      setStatusAction(null);
      setNotice(
        nextActive === 1
          ? `Produk "${product.name}" diaktifkan kembali.`
          : `Produk "${product.name}" dinonaktifkan.`,
      );
      await load();
    } catch (e) {
      if (classifyMutationOutcome(e) === "definitive") {
        finishDefinitive(record);
        setStatusAction(null);
        setError(mutationErrorMessage(e, "Gagal mengubah status produk."));
      } else {
        setStatusAction(null);
        setError(
          "Hasil perubahan status belum pasti. Operasi asli tetap terkunci sampai direkonsiliasi.",
        );
      }
    } finally {
      setStatusSubmitting(false);
    }
  };

  const handleAddComposition = async (event: React.FormEvent) => {
    event.preventDefault();
    if (locked || submitting) return;
    if (pkgId === null || compId === null || compQty === null) {
      setError("Pilih paket, komponen, dan jumlah.");
      return;
    }
    if (compId !== 5 || compQty !== 8) {
      setError(
        "Komponen paket hanya stok internal gabungan dengan jumlah 8 pcs per paket.",
      );
      return;
    }
    const payload: CatalogPendingPayload = {
      operation: "composition",
      package_id: pkgId,
      component_id: compId,
      quantity: compQty,
    };
    const record = beginMutation(payload);
    if (!record) return;
    setSubmitting(true);
    try {
      const res = await addPackageComposition({
        package_id: payload.package_id,
        component_id: payload.component_id,
        quantity: payload.quantity,
      });
      if (!res) {
        finishDefinitive(record);
        setError("Sesi tidak berlaku.");
        return;
      }
      if (res.ok !== true)
        throw new Error("Respons server tidak lengkap untuk komposisi paket.");
      finishDefinitive(record);
      setNotice("Komposisi paket ditambahkan.");
      await load();
    } catch (e) {
      if (classifyMutationOutcome(e) === "definitive") {
        finishDefinitive(record);
        setError(mutationErrorMessage(e, "Gagal menambahkan komposisi."));
      } else {
        setError(
          "Hasil tambah komposisi belum pasti. Operasi asli tetap terkunci sampai direkonsiliasi.",
        );
      }
    } finally {
      setSubmitting(false);
    }
  };

  const tabCounts = {
    aktif: products.filter((p) => p.is_active === 1).length,
    nonaktif: products.filter((p) => p.is_active === 0).length,
    semua: products.length,
  };
  const normalizedSearch = normalizeProductName(search);
  const filteredProducts = products.filter((p) => {
    const matchesTab =
      tab === "semua" ||
      (tab === "aktif" ? p.is_active === 1 : p.is_active === 0);
    return (
      matchesTab &&
      (!normalizedSearch ||
        normalizeProductName(p.name).includes(normalizedSearch))
    );
  });
  const totalPages = Math.max(
    1,
    Math.ceil(filteredProducts.length / CATALOG_PAGE_SIZE),
  );
  const currentPage = Math.min(page, totalPages);
  const pageProducts = filteredProducts.slice(
    (currentPage - 1) * CATALOG_PAGE_SIZE,
    currentPage * CATALOG_PAGE_SIZE,
  );
  useEffect(() => {
    setPage((previous) =>
      Math.min(
        previous,
        Math.max(1, Math.ceil(filteredProducts.length / CATALOG_PAGE_SIZE)),
      ),
    );
  }, [filteredProducts.length]);
  const changeTab = (next: "aktif" | "nonaktif" | "semua") => {
    setTab(next);
    setPage(1);
  };
  const changeSearch = (value: string) => {
    setSearch(value);
    setPage(1);
  };
  const tabOptions = [
    { key: "aktif" as const, label: "Aktif", count: tabCounts.aktif },
    { key: "nonaktif" as const, label: "Nonaktif", count: tabCounts.nonaktif },
    { key: "semua" as const, label: "Semua", count: tabCounts.semua },
  ];

  if (loading && products.length === 0) return <LoadingSkeleton rows={8} />;

  const packages = products.filter((p) => p.type === "paket");
  const components = products.filter((p) => p.is_internal === 1);
  const activePhotoProduct = photoProduct
    ? (products.find((p) => p.id === photoProduct.id) ?? photoProduct)
    : null;

  return (
    <div>
      <Header title="Manajemen Katalog" onMenuToggle={toggleDrawer} />
      <main className="p-gutter-lg flex flex-col gap-gutter-lg max-w-4xl">
        {error && (
          <Alert
            title="Tidak dapat memproses"
            variant="error"
            message={error}
            dismissible
            onDismiss={() => setError(null)}
          />
        )}
        {notice && (
          <Alert
            title="Selesai"
            variant="success"
            message={notice}
            dismissible
            onDismiss={() => setNotice(null)}
          />
        )}
        {pending && editingId === null && pendingPanel}

        <section className="flex flex-col gap-gutter-md rounded border border-border-outline-variant p-gutter-md">
          <h2 className="font-title text-title-lg">Tambah Produk</h2>
          <form
            onSubmit={handleAdd}
            className="grid grid-cols-1 sm:grid-cols-2 gap-gutter-md"
          >
            <fieldset disabled={locked || submitting} className="contents">
              <FormField label="Nama produk" required>
                <TextInput
                  label=""
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  required
                  aria-label="Nama produk"
                  data-testid="catalog-name"
                  disabled={locked || submitting}
                />
              </FormField>
              <FormField label="Harga (Rp)" required>
                <CurrencyInput
                  label=""
                  value={price}
                  onChange={setPrice}
                  min={1}
                  placeholder="0"
                  required
                  aria-label="Harga"
                  data-testid="catalog-price"
                />
              </FormField>
              <FormField label="Tipe">
                <select
                  value={type}
                  onChange={(e) => setType(e.target.value)}
                  className="input-field min-h-[44px]"
                  aria-label="Tipe produk"
                  data-testid="catalog-type"
                  disabled={locked || submitting}
                >
                  <option value="eceran">Eceran</option>
                  <option value="paket">Paket</option>
                </select>
              </FormField>
              <FormField label="Unit" required>
                <TextInput
                  label=""
                  value={unit}
                  onChange={(e) => setUnit(e.target.value)}
                  required
                  aria-label="Unit"
                  data-testid="catalog-unit"
                  disabled={locked || submitting}
                />
              </FormField>
              <FormField label="Mode stok">
                <select
                  value={stockMode}
                  onChange={(e) => setStockMode(e.target.value)}
                  className="input-field min-h-[44px]"
                  aria-label="Mode stok"
                  data-testid="catalog-stock-mode"
                  disabled={locked || submitting}
                >
                  <option value="">Belum dipilih</option>
                  <option value="independent">
                    {stockModeLabel("independent")}
                  </option>
                  <option value="shared_pool">
                    {stockModeLabel("shared_pool")}
                  </option>
                  <option value="untracked">
                    {stockModeLabel("untracked")}
                  </option>
                </select>
              </FormField>
              <FormField label="Kategori" required>
                <select
                  value={categoryId}
                  onChange={(e) => setCategoryId(e.target.value)}
                  className="input-field min-h-[44px] w-full min-w-0"
                  aria-label="Kategori produk"
                  data-testid="catalog-category"
                  disabled={locked || submitting}
                >
                  <option value="">Pilih kategori</option>
                  {categories.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </FormField>
              <div className="sm:col-span-2 flex gap-gutter-sm">
                <Button
                  type="submit"
                  variant="primary"
                  loading={submitting}
                  disabled={submitting || locked}
                >
                  Tambah Produk
                </Button>
              </div>
            </fieldset>
          </form>
        </section>

        <section className="flex flex-col gap-gutter-md rounded border border-border-outline-variant p-gutter-md">
          <div className="flex flex-col gap-gutter-sm sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h2 className="font-title text-title-lg">Daftar Produk</h2>
              <p className="font-body text-body-sm text-on-surface-variant">
                {filteredProducts.length} produk ditampilkan · {products.length}{" "}
                total
              </p>
            </div>
            <TextInput
              label="Cari produk"
              value={search}
              onChange={(e) => changeSearch(e.target.value)}
              placeholder="Cari nama produk"
              data-testid="catalog-search"
            />
          </div>
          <div
            role="tablist"
            aria-label="Status produk"
            className="flex flex-wrap gap-gutter-sm border-b border-border-outline-variant"
          >
            {tabOptions.map((option) => (
              <button
                key={option.key}
                type="button"
                role="tab"
                aria-selected={tab === option.key}
                data-testid={`catalog-tab-${option.key}`}
                onClick={() => changeTab(option.key)}
                className={`min-h-[44px] border-b-2 px-gutter-md font-label text-label-md ${tab === option.key ? "border-primary text-primary" : "border-transparent text-on-surface-variant hover:text-on-surface"}`}
              >
                {option.label}{" "}
                <span className="tabular-nums">({option.count})</span>
              </button>
            ))}
          </div>
          {filteredProducts.length === 0 ? (
            <EmptyState
              icon={products.length === 0 ? "restaurant_menu" : "search_off"}
              title={
                products.length === 0
                  ? "Belum ada produk"
                  : "Tidak ada produk yang cocok"
              }
              description={
                products.length === 0
                  ? "Tambah produk di atas."
                  : "Coba kata kunci lain atau ubah tab."
              }
            />
          ) : (
            <div
              className="flex flex-col gap-gutter-md"
              role="tabpanel"
              aria-label="Daftar produk"
            >
              <div className="overflow-x-auto">
                <table className="w-full text-body-sm">
                  <thead>
                    <tr className="text-left font-label text-label-md text-on-surface-variant">
                      <th className="py-gutter-xs">ID</th>
                      <th className="py-gutter-xs">Nama</th>
                      <th className="py-gutter-xs">Harga</th>
                      <th className="py-gutter-xs">Tipe</th>
                      <th className="py-gutter-xs">Mode stok</th>
                      <th className="py-gutter-xs">Aktif</th>
                      <th className="py-gutter-xs">Foto</th>
                      <th className="py-gutter-xs">Aksi</th>
                    </tr>
                  </thead>
                  <tbody>
                    {pageProducts.map((p) => (
                      <tr
                        key={p.id}
                        className="border-t border-border-outline-variant"
                      >
                        <td className="py-gutter-sm tabular-nums">{p.id}</td>
                        <td className="py-gutter-sm">{p.name}</td>
                        <td className="py-gutter-sm tabular-nums">
                          {formatCurrency(p.price)}
                        </td>
                        <td className="py-gutter-sm">
                          {p.type === "paket" ? "Paket" : "Eceran"}
                        </td>
                        <td className="py-gutter-sm">
                          {stockModeLabel(p.stock_mode)}
                        </td>
                        <td className="py-gutter-sm">
                          <StatusBadge
                            variant={p.is_active ? "success" : "neutral"}
                          >
                            {p.is_active ? "Aktif" : "Nonaktif"}
                          </StatusBadge>
                        </td>
                        <td className="py-gutter-sm">
                          {p.is_internal === 1 ? (
                            <StatusBadge variant="neutral">
                              Internal
                            </StatusBadge>
                          ) : (
                            <div className="flex items-center gap-gutter-sm">
                              <ProductImage
                                product={p}
                                className="h-10 w-10 rounded border border-border-outline-variant object-cover"
                              />
                              <Button
                                variant="outline"
                                size="sm"
                                onClick={() => {
                                  setPhotoProduct(p);
                                  setPhotoNotice(null);
                                }}
                                disabled={locked || submitting}
                              >
                                Foto
                              </Button>
                            </div>
                          )}
                        </td>
                        <td className="py-gutter-sm">
                          {p.is_internal === 1 ? (
                            <StatusBadge variant="neutral">
                              Internal
                            </StatusBadge>
                          ) : (
                            <div className="flex flex-wrap items-center gap-gutter-sm">
                              <Button
                                variant="outline"
                                size="sm"
                                onClick={() => startEdit(p)}
                                disabled={locked || submitting}
                              >
                                Edit
                              </Button>
                              {p.is_active === 1 ? (
                                <Button
                                  variant="danger"
                                  size="sm"
                                  onClick={() =>
                                    setStatusAction({
                                      product: p,
                                      action: "deactivate",
                                    })
                                  }
                                  disabled={
                                    locked || submitting || statusSubmitting
                                  }
                                >
                                  Nonaktifkan
                                </Button>
                              ) : (
                                <Button
                                  variant="primary"
                                  size="sm"
                                  onClick={() =>
                                    setStatusAction({
                                      product: p,
                                      action: "activate",
                                    })
                                  }
                                  disabled={
                                    locked || submitting || statusSubmitting
                                  }
                                >
                                  Aktifkan Kembali
                                </Button>
                              )}
                            </div>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="flex flex-col gap-gutter-sm sm:flex-row sm:items-center sm:justify-between">
                <p className="font-body text-body-sm text-on-surface-variant">
                  Halaman {currentPage} dari {totalPages} ·{" "}
                  {filteredProducts.length} produk
                </p>
                <div className="flex gap-gutter-sm">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => setPage(Math.max(1, currentPage - 1))}
                    disabled={
                      currentPage === 1 ||
                      locked ||
                      submitting ||
                      statusSubmitting
                    }
                  >
                    Sebelumnya
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() =>
                      setPage(Math.min(totalPages, currentPage + 1))
                    }
                    disabled={
                      currentPage >= totalPages ||
                      locked ||
                      submitting ||
                      statusSubmitting
                    }
                  >
                    Berikutnya
                  </Button>
                </div>
              </div>
            </div>
          )}
        </section>
        {editingId !== null && (
          <Modal
            isOpen
            onClose={closeEditModal}
            title={`Edit Produk #${editingId ?? ""}`}
            titleId={modalTitleId}
            describedBy="catalog-edit-form"
            showCloseButton
            data-testid="catalog-edit-modal"
          >
            {pending && pendingPanel}
            <form
              id="catalog-edit-form"
              onSubmit={handleUpdate}
              className="grid grid-cols-1 sm:grid-cols-3 gap-gutter-md"
            >
              <fieldset disabled={locked || submitting} className="contents">
                <FormField label="Nama" required>
                  <TextInput
                    label=""
                    value={editName}
                    onChange={(e) => setEditName(e.target.value)}
                    required
                    aria-label="Nama produk"
                    disabled={locked || submitting}
                  />
                </FormField>
                <FormField label="Harga (Rp)" required>
                  <CurrencyInput
                    label=""
                    value={editPrice}
                    onChange={setEditPrice}
                    min={1}
                    required
                    aria-label="Harga"
                  />
                </FormField>
                <FormField label="Tipe">
                  <select
                    value={editType}
                    onChange={(e) => setEditType(e.target.value)}
                    className="input-field min-h-[44px]"
                    aria-label="Tipe produk edit"
                    data-testid="catalog-edit-type"
                    disabled={locked || submitting}
                  >
                    <option value="eceran">Eceran</option>
                    <option value="paket">Paket</option>
                  </select>
                </FormField>
                <FormField label="Unit produk" required>
                  <TextInput
                    label=""
                    value={editUnit}
                    onChange={(e) => setEditUnit(e.target.value)}
                    required
                    aria-label="Unit produk"
                    data-testid="catalog-edit-unit"
                    disabled={locked || submitting}
                  />
                </FormField>
                <FormField label="Aktif">
                  <select
                    value={editActive}
                    onChange={(e) => setEditActive(Number(e.target.value))}
                    className="input-field min-h-[44px]"
                    aria-label="Aktif"
                    disabled={locked || submitting}
                  >
                    <option value={1}>Aktif</option>
                    <option value={0}>Nonaktif</option>
                  </select>
                </FormField>
                <FormField label="Mode stok">
                  <select
                    value={editStockMode}
                    onChange={(e) => setEditStockMode(e.target.value)}
                    className="input-field min-h-[44px]"
                    aria-label="Mode stok edit"
                    data-testid="catalog-edit-stock-mode"
                    disabled={locked || submitting}
                  >
                    <option value="">Belum dipilih</option>
                    <option value="independent">
                      {stockModeLabel("independent")}
                    </option>
                    <option value="shared_pool">
                      {stockModeLabel("shared_pool")}
                    </option>
                    <option value="untracked">
                      {stockModeLabel("untracked")}
                    </option>
                  </select>
                </FormField>
                <FormField label="Kategori" required>
                  <select
                    value={editCategoryId}
                    onChange={(e) => setEditCategoryId(e.target.value)}
                    className="input-field min-h-[44px] w-full min-w-0"
                    aria-label="Kategori produk edit"
                    data-testid="catalog-edit-category"
                    disabled={locked || submitting}
                  >
                    <option value="">Pilih kategori</option>
                    {categories.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                </FormField>
                <div className="sm:col-span-3 flex gap-gutter-sm">
                  <Button
                    type="submit"
                    variant="primary"
                    loading={submitting}
                    disabled={submitting || locked}
                    data-testid="catalog-edit-save"
                  >
                    Simpan Perubahan
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    onClick={closeEditModal}
                    disabled={locked || submitting}
                  >
                    Batal
                  </Button>
                </div>
              </fieldset>
            </form>
          </Modal>
        )}

        {statusAction && (
          <ConfirmationDialog
            data-testid="catalog-status-dialog"
            isOpen
            onConfirm={() => void handleToggleStatus()}
            onCancel={() => {
              if (!statusSubmitting) setStatusAction(null);
            }}
            title={
              statusAction.action === "activate"
                ? "Aktifkan Kembali Produk"
                : "Nonaktifkan Produk"
            }
            message={
              statusAction.action === "activate"
                ? `Produk "${statusAction.product.name}" akan menjadi aktif dan dapat ditampilkan di POS. Pastikan komposisi paket sudah lengkap jika ini paket.`
                : `Produk "${statusAction.product.name}" akan dinonaktifkan. Riwayat transaksi, stok, koreksi, dan foto tetap dipertahankan; produk tidak akan muncul di katalog aktif.`
            }
            confirmLabel={
              statusAction.action === "activate"
                ? "Aktifkan Kembali"
                : "Nonaktifkan"
            }
            cancelLabel="Batal"
            confirmVariant={
              statusAction.action === "deactivate" ? "danger" : "primary"
            }
            pending={statusSubmitting}
          />
        )}

        <section className="flex flex-col gap-gutter-md rounded border border-border-outline-variant p-gutter-md">
          <h2 className="font-title text-title-lg">Komposisi Paket</h2>
          <form
            onSubmit={handleAddComposition}
            className="grid grid-cols-1 items-end gap-gutter-md sm:grid-cols-2 xl:grid-cols-[minmax(0,1.35fr)_minmax(0,1.35fr)_minmax(7rem,0.65fr)_auto]"
          >
            <fieldset disabled={locked || submitting} className="contents">
              <FormField label="Paket" required>
                <select
                  value={pkgId ?? ""}
                  onChange={(e) => setPkgId(Number(e.target.value))}
                  className="input-field min-h-[44px] w-full min-w-0"
                  aria-label="Paket"
                  disabled={locked || submitting}
                >
                  <option value="">Pilih paket</option>
                  {/* R01: paket draft/nonaktif tetap tampil dan dapat dipilih untuk komposisi 5×8. */}
                  {packages.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                      {p.is_active ? "" : " (draft)"}
                    </option>
                  ))}
                </select>
              </FormField>
              <FormField label="Komponen" required>
                <select
                  value={compId ?? ""}
                  onChange={(e) => setCompId(Number(e.target.value))}
                  className="input-field min-h-[44px] w-full min-w-0"
                  aria-label="Komponen"
                  disabled={locked || submitting}
                >
                  <option value="">Pilih komponen</option>
                  {components.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </select>
              </FormField>
              <FormField label="Jumlah (pcs)" required>
                <IntegerInput
                  label=""
                  value={compQty}
                  onChange={setCompQty}
                  min={1}
                  required
                  aria-label="Jumlah komponen"
                />
              </FormField>
              <div className="flex min-w-0">
                <Button
                  type="submit"
                  variant="secondary"
                  className="w-full whitespace-nowrap xl:w-auto"
                  loading={submitting}
                  disabled={submitting || locked}
                >
                  Tambah Komposisi
                </Button>
              </div>
            </fieldset>
          </form>
          {compositions.length === 0 ? (
            <EmptyState
              icon="share"
              title="Belum ada komposisi"
              description="Tambahkan komposisi paket di atas."
            />
          ) : (
            <ul className="flex flex-col gap-gutter-xs">
              {compositions.map((c) => (
                <li
                  key={`${c.package_id}-${c.component_id}`}
                  className="min-w-0 font-body text-body-sm break-words"
                >
                  {productNameById.get(c.package_id) ??
                    `Paket #${c.package_id}`}{" "}
                  → {productNameById.get(c.component_id) ?? c.component_name} ×{" "}
                  {c.quantity} pcs
                </li>
              ))}
            </ul>
          )}
        </section>
        {activePhotoProduct && (
          <DialogSurface
            onClose={() => {
              setPhotoProduct(null);
              setPhotoNotice(null);
            }}
            labelledBy={photoTitleId}
            className="max-w-2xl"
            data-testid="catalog-photo-dialog"
          >
            <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
              <h2 id={photoTitleId} className="font-title text-title-lg">
                Foto Produk
              </h2>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={() => {
                  setPhotoProduct(null);
                  setPhotoNotice(null);
                }}
              >
                Tutup
              </Button>
            </div>
            <CatalogPhotoManager
              product={activePhotoProduct}
              onUpdated={() => void load()}
              notice={photoNotice}
              onNotice={setPhotoNotice}
            />
          </DialogSurface>
        )}
      </main>
    </div>
  );
}
