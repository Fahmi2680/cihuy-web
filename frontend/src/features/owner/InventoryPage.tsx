// F3-C: Inventori & mutasi stok + selisih (SCR-O-08) — Owner.
// F5-01..03: detail selisih, book/projected/pending/safe, approve/reject/recount.
import { useCallback, useEffect, useRef, useState } from "react";
import { useOutletContext } from "react-router-dom";
import {
  listStockMovements,
  listStockDiscrepancies,
  listInventory,
  getStockDiscrepancy,
  approveStockDiscrepancy,
  rejectStockDiscrepancy,
  recountStockDiscrepancy,
  type StockMovementItem,
  type StockDiscrepancyItem,
  type InventoryRow,
  type DiscrepancyDetailResponse,
  type InitialInventoryResponse,
  type InitialInventoryStatus,
} from "@/features/f3/api";
import { stockModeLabel } from "@/utils/stockMode";
import { InitialInventoryModal } from "@/features/owner/InitialInventoryModal";
import { getState, isApiError, type StateResponse } from "@/api/client";
import {
  Button,
  Alert,
  LoadingSkeleton,
  StatusBadge,
  EmptyState,
  SummaryCard,
} from "@/components/ui";
import { Header } from "@/components/layout/Header";
import {
  stockMovementLabel,
  stockMovementVariant,
} from "@/features/f3/stockMovement";

const STATUS_LABEL: Record<string, string> = {
  pending: "Menunggu",
  recount_required: "Perlu hitung ulang",
  approved: "Disetujui",
  rejected: "Ditolak",
  reconciled_without_adjustment: "Reconciled tanpa penyesuaian",
  superseded: "Ditimpa",
};

function isStaleError(error: unknown): boolean {
  return (
    isApiError(error) &&
    ["STALE_CASE_VERSION", "ANCHOR_MISMATCH", "RECOUNT_NOT_REQUIRED"].includes(
      error.code ?? "",
    )
  );
}

const STATUS_VARIANT: Record<
  string,
  "warning" | "success" | "error" | "neutral"
> = {
  pending: "warning",
  recount_required: "warning",
  approved: "success",
  rejected: "error",
  reconciled_without_adjustment: "neutral",
  superseded: "neutral",
};

const formatQty = (value: number | null | undefined): string =>
  value === null || value === undefined ? "—" : String(value);

const formatWib = (value?: string): string => {
  if (!value) return "—";
  const date = new Date(
    value.includes("T") ? value : value.replace(" ", "T") + "Z",
  );
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("id-ID", {
    timeZone: "Asia/Jakarta",
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
};

const formatWibLong = (value?: string): string => {
  if (!value) return "—";
  const date = new Date(
    value.includes("T") ? value : value.replace(" ", "T") + "Z",
  );
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("id-ID", {
    timeZone: "Asia/Jakarta",
    day: "2-digit",
    month: "long",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
};

const errorMessage = (error: unknown): string => {
  if (error && typeof error === "object" && "message" in error) {
    const message = (error as { message?: unknown }).message;
    if (typeof message === "string" && message) return message;
  }
  return "Permintaan gagal. Coba kembali.";
};

const MOVEMENT_PAGE_SIZE = 50;

type DetailMode = "approve" | "reject" | "recount" | null;

export function InventoryPage() {
  const context = useOutletContext<{ toggleDrawer: () => void }>();
  const toggleDrawer = context?.toggleDrawer ?? (() => {});
  const [state, setState] = useState<StateResponse | null>(null);
  const [movements, setMovements] = useState<StockMovementItem[]>([]);
  const [discrepancies, setDiscrepancies] = useState<StockDiscrepancyItem[]>(
    [],
  );
  const [inventory, setInventory] = useState<InventoryRow[]>([]);
  const [filter, setFilter] = useState<string>("");
  const [pendingTotal, setPendingTotal] = useState<number | null>(null);
  const [discLimit, setDiscLimit] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [detail, setDetail] = useState<DiscrepancyDetailResponse | null>(null);
  const [detailMode, setDetailMode] = useState<DetailMode>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [approveReason, setApproveReason] = useState("");
  const [rejectReason, setRejectReason] = useState("");
  const [recountQty, setRecountQty] = useState(0);
  const [recountNote, setRecountNote] = useState("");
  type InventoryTab = "saldo" | "selisih" | "mutasi";
  const [tab, setTab] = useState<InventoryTab>("saldo");
  const [initialBalance, setInitialBalance] =
    useState<InitialInventoryStatus | null>(null);
  const [showInitialModal, setShowInitialModal] = useState(false);
  const [movementOffset, setMovementOffset] = useState(0);
  const [movementLoading, setMovementLoading] = useState(false);
  const [movementError, setMovementError] = useState<string | null>(null);
  const [movementHasMore, setMovementHasMore] = useState(true);
  const movementRequestRef = useRef(0);

  const load = useCallback(async () => {
    const requestId = ++movementRequestRef.current;
    setLoading(true);
    setMovementLoading(false);
    setMovementError(null);
    try {
      const [dash, mov, disc, inv] = await Promise.all([
        getState(),
        listStockMovements(MOVEMENT_PAGE_SIZE, 0),
        listStockDiscrepancies(filter || undefined),
        listInventory(),
      ]);
      if (requestId !== movementRequestRef.current) return;
      setState(dash);
      const loadedMovements = mov?.stock_movement ?? [];
      setMovements(loadedMovements);
      setMovementOffset(loadedMovements.length);
      setMovementHasMore(loadedMovements.length === MOVEMENT_PAGE_SIZE);
      setDiscrepancies(disc?.discrepancies ?? []);
      setInventory(inv?.inventory ?? []);
      setInitialBalance(inv?.initial_balance ?? null);
      setPendingTotal(
        typeof disc?.pending_count === "number" ? disc.pending_count : null,
      );
      setDiscLimit(typeof disc?.limit === "number" ? disc.limit : null);
      setError(null);
    } catch {
      if (requestId !== movementRequestRef.current) return;
      setError("Gagal memuat inventori.");
    } finally {
      if (requestId === movementRequestRef.current) setLoading(false);
    }
  }, [filter]);

  const loadMoreMovements = useCallback(async () => {
    if (movementLoading || !movementHasMore) return;
    const requestId = ++movementRequestRef.current;
    setMovementLoading(true);
    setMovementError(null);
    try {
      const page = await listStockMovements(MOVEMENT_PAGE_SIZE, movementOffset);
      if (!page) throw new Error("Gagal memuat mutasi tambahan.");
      if (requestId !== movementRequestRef.current) return;
      const items = page.stock_movement ?? [];
      setMovements((prev) => {
        const seen = new Set(prev.map((movement) => movement.id));
        return [...prev, ...items.filter((movement) => !seen.has(movement.id))];
      });
      setMovementOffset((prev) => prev + items.length);
      setMovementHasMore(items.length === MOVEMENT_PAGE_SIZE);
    } catch {
      if (requestId !== movementRequestRef.current) return;
      setMovementError("Gagal memuat mutasi tambahan. Coba kembali.");
    } finally {
      if (requestId === movementRequestRef.current) setMovementLoading(false);
    }
  }, [movementHasMore, movementLoading, movementOffset]);

  useEffect(() => {
    void load();
  }, [load]);

  const openDetail = useCallback(async (caseId: number, mode: DetailMode) => {
    setDetailLoading(true);
    setDetailMode(mode);
    setActionError(null);
    setApproveReason("");
    setRejectReason("");
    try {
      const data = await getStockDiscrepancy(caseId);
      if (!data) throw new Error("Gagal memuat detail selisih.");
      setDetail(data);
    } catch {
      setActionError("Gagal memuat detail selisih.");
      setDetail(null);
    } finally {
      setDetailLoading(false);
    }
  }, []);

  const closeDetail = useCallback(() => {
    setDetail(null);
    setDetailMode(null);
    setActionError(null);
    setApproveReason("");
    setRejectReason("");
    setRecountQty(0);
    setRecountNote("");
  }, []);

  const changeTab = (next: InventoryTab) => {
    setTab(next);
    closeDetail();
    movementRequestRef.current += 1;
    setMovementLoading(false);
    if (next === "mutasi") {
      setMovements([]);
      setMovementOffset(0);
      setMovementHasMore(true);
      setMovementError(null);
      void load();
    } else {
      setMovementOffset(0);
      setMovementHasMore(true);
      setMovementError(null);
    }
  };

  const sectionClass = (active: boolean): string =>
    `flex flex-col gap-gutter-sm ${active ? "" : "hidden"}`;

  const inventoryTabs: Array<{ id: InventoryTab; label: string }> = [
    { id: "saldo", label: "Saldo Stok" },
    { id: "selisih", label: "Selisih Stok" },
    { id: "mutasi", label: "Riwayat Mutasi" },
  ];

  const afterAction = useCallback(
    async (message: string) => {
      setNotice(message);
      closeDetail();
      await load();
    },
    [closeDetail, load],
  );

  const afterInitialSuccess = useCallback(
    async (result: InitialInventoryResponse) => {
      setInitialBalance(result.initial_balance);
      setShowInitialModal(false);
      setNotice("Saldo awal berhasil dicatat.");
      await load();
    },
    [load],
  );

  const submitApprove = async () => {
    if (!detail) return;
    if (!approveReason.trim()) {
      setActionError("Alasan persetujuan wajib diisi.");
      return;
    }
    setSubmitting(true);
    setActionError(null);
    try {
      const result = await approveStockDiscrepancy(
        detail.discrepancy.id,
        detail.discrepancy.case_version,
        detail.discrepancy.anchor_physical,
        detail.discrepancy.anchor_book_stock,
        approveReason.trim(),
      );
      if (!result) throw new Error("Permintaan gagal.");
      await afterAction(
        "Selisih disetujui; satu penyesuaian stok dibuat sesuai pending_delta efektif.",
      );
    } catch (caught) {
      setActionError(errorMessage(caught));
      if (isStaleError(caught)) {
        closeDetail();
        void load();
      }
    } finally {
      setSubmitting(false);
    }
  };

  const submitReject = async () => {
    if (!detail) return;
    if (!rejectReason.trim()) {
      setActionError("Alasan penolakan wajib diisi.");
      return;
    }
    setSubmitting(true);
    setActionError(null);
    try {
      const result = await rejectStockDiscrepancy(
        detail.discrepancy.id,
        detail.discrepancy.case_version,
        rejectReason.trim(),
      );
      if (!result) throw new Error("Permintaan gagal.");
      await afterAction(
        "Selisih ditolak; status berubah menjadi Perlu hitung ulang dan tanpa mutasi stok.",
      );
    } catch (caught) {
      setActionError(errorMessage(caught));
      if (isStaleError(caught)) {
        closeDetail();
        void load();
      }
    } finally {
      setSubmitting(false);
    }
  };

  const submitRecount = async () => {
    if (!detail) return;
    if (recountQty < 0) {
      setActionError("Quantity fisik tidak boleh negatif.");
      return;
    }
    setSubmitting(true);
    setActionError(null);
    try {
      const result = await recountStockDiscrepancy(
        detail.discrepancy.id,
        recountQty,
        recountNote.trim() || undefined,
      );
      if (!result) throw new Error("Permintaan gagal.");
      if (result.discrepancy.check_status === "pending") {
        await afterAction(
          "Recount disimpan; anchor fisik diperbarui dan kasus kembali Menunggu dengan versi baru.",
        );
      } else {
        await afterAction(
          "Hitung ulang disimpan; stok diselaraskan tanpa penyesuaian otomatis.",
        );
      }
    } catch (caught) {
      setActionError(errorMessage(caught));
      if (isStaleError(caught)) {
        closeDetail();
        void load();
      }
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) return <LoadingSkeleton rows={8} />;

  const selected = detail?.discrepancy ?? null;
  const detailActions =
    selected && detailMode
      ? selected.check_status === "pending" && detailMode === "approve"
        ? "approve"
        : selected.check_status === "pending" && detailMode === "reject"
          ? "reject"
          : selected.check_status === "recount_required" &&
              detailMode === "recount"
            ? "recount"
            : null
      : null;

  return (
    <div>
      <Header title="Inventori & Mutasi Stok" onMenuToggle={toggleDrawer} />
      <main className="p-gutter-lg flex flex-col gap-gutter-md max-w-6xl">
        {error && (
          <Alert
            title="Gagal memuat"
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

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-gutter-sm">
          <SummaryCard
            label="Stok sistem"
            value={state ? `${state.stock} pcs` : "—"}
            icon="inventory_2"
            variant="info"
          />
          <SummaryCard
            label="Mutasi terbaru"
            value={`${movements.length}`}
            icon="receipt_long"
          />
          <SummaryCard
            label="Selisih aktif"
            value={pendingTotal === null ? "Tidak tersedia" : `${pendingTotal}`}
            icon="warning"
            variant={
              pendingTotal !== null && pendingTotal > 0 ? "warning" : "default"
            }
          />
        </div>

        <div
          role="tablist"
          aria-label="Bagian inventori"
          className="flex flex-wrap gap-gutter-xs border-b border-border-outline-variant"
        >
          {inventoryTabs.map((item) => {
            const active = tab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                role="tab"
                id={`inventory-tab-${item.id}`}
                aria-selected={active}
                aria-controls={`inventory-panel-${item.id}`}
                onClick={() => changeTab(item.id)}
                className={`min-h-[44px] rounded-t-md border-b-2 px-gutter-md text-left font-label text-label-md transition-colors ${
                  active
                    ? "border-primary text-primary"
                    : "border-transparent text-on-surface-variant hover:text-on-surface"
                }`}
              >
                {item.label}
              </button>
            );
          })}
        </div>

        <section
          id="inventory-panel-saldo"
          role="tabpanel"
          aria-labelledby="inventory-tab-saldo"
          className={sectionClass(tab === "saldo")}
        >
          <div className="flex flex-wrap items-center gap-gutter-sm">
            <h2 className="font-title text-title-lg">
              Saldo & Ketersediaan Stok
            </h2>
            <span className="min-w-0 flex-1 font-body text-body-sm text-on-surface-variant">
              Saldo sistem; saldo awal hanya dapat dicatat satu kali
            </span>
            {initialBalance?.eligible && (
              <Button
                type="button"
                size="sm"
                onClick={() => setShowInitialModal(true)}
                data-testid="open-initial-inventory"
              >
                Catat Saldo Awal
              </Button>
            )}
          </div>
          {initialBalance?.recorded && (
            <Alert
              title="Saldo awal telah dicatat"
              variant="info"
              message={`Dicatat oleh ${initialBalance.recorded_by ?? "—"} pada ${formatWib(initialBalance.recorded_at ?? undefined)} · ${initialBalance.item_count} produk · total ${initialBalance.total_quantity} unit.`}
            />
          )}
          {initialBalance &&
            !initialBalance.recorded &&
            !initialBalance.eligible && (
              <p className="font-body text-body-sm text-on-surface-variant">
                {initialBalance.unavailable_reason ??
                  "Saldo awal tidak tersedia karena aktivitas operasional sudah dimulai."}
              </p>
            )}
          {inventory.length === 0 ? (
            <EmptyState
              icon="inventory_2"
              title="Belum ada data inventori"
              description="Saldo dan ketersediaan stok akan muncul di sini."
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-body-sm">
                <thead>
                  <tr className="text-left font-label text-label-md text-on-surface-variant">
                    <th className="py-gutter-xs">Produk</th>
                    <th className="py-gutter-xs">Mode</th>
                    <th className="py-gutter-xs">Saldo sistem</th>
                    <th className="py-gutter-xs">Ketersediaan aman</th>
                    <th className="py-gutter-xs">Dapat dijual</th>
                    <th className="py-gutter-xs">Dapat diterima</th>
                    <th className="py-gutter-xs">Catatan selisih</th>
                  </tr>
                </thead>
                <tbody>
                  {inventory.map((row) => (
                    <tr
                      key={row.catalog_id}
                      className="border-t border-border-outline-variant"
                    >
                      <td className="py-gutter-sm">
                        {row.name}
                        <span className="text-on-surface-variant">
                          {" "}
                          · #{row.catalog_id}
                        </span>
                      </td>
                      <td className="py-gutter-sm">
                        {stockModeLabel(row.stock_mode)}
                      </td>
                      <td className="py-gutter-sm tabular-nums">
                        {formatQty(row.system_quantity)}
                      </td>
                      <td className="py-gutter-sm tabular-nums">
                        {formatQty(row.available_quantity)}
                      </td>
                      <td className="py-gutter-sm">
                        {row.can_sell ? "Ya" : "Tidak"}
                      </td>
                      <td className="py-gutter-sm">
                        {row.can_receive ? "Ya" : "Tidak"}
                      </td>
                      <td className="py-gutter-sm">
                        {row.case_status
                          ? `Pending (${row.case_status}${row.case_version ? ` v${row.case_version}` : ""})`
                          : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <p className="font-body text-body-sm text-on-surface-variant">
            Stok Mandiri memakai saldo ledger; Stok Gabungan memakai komposisi
            dan aturan availability; Stok Tidak Dikelola tanpa saldo stok.
            Selisih pending memakai angka aman. Data ini tidak dapat mengubah
            stok.
          </p>
        </section>

        <section
          id="inventory-panel-selisih"
          role="tabpanel"
          aria-labelledby="inventory-tab-selisih"
          className={sectionClass(tab === "selisih")}
        >
          <div className="flex flex-wrap items-center gap-gutter-sm">
            <h2 className="font-title text-title-lg">
              Temuan Selisih Stok (F5)
            </h2>
            <select
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              className="input-field min-h-[40px] w-auto"
              aria-label="Filter status selisih"
            >
              <option value="">Semua status</option>
              <option value="pending">Menunggu</option>
              <option value="recount_required">Perlu hitung ulang</option>
              <option value="approved">Disetujui</option>
              <option value="rejected">Ditolak</option>
              <option value="reconciled_without_adjustment">
                Reconciled tanpa penyesuaian
              </option>
              <option value="superseded">Ditimpa</option>
            </select>
            <Button
              variant="outline"
              size="sm"
              onClick={() => void load()}
              disabled={loading}
            >
              Terapkan filter
            </Button>
          </div>
          {discrepancies.length === 0 ? (
            <EmptyState
              icon="check_circle"
              title="Belum ada temuan"
              description="Temuan selisih akan muncul setelah penutupan shift dengan selisih."
            />
          ) : (
            <div className="overflow-x-auto">
              <table
                data-testid="discrepancy-table"
                className="w-full min-w-[720px] text-body-sm"
              >
                <caption className="sr-only">
                  Daftar temuan selisih stok dan aksi owner
                </caption>
                <thead>
                  <tr className="text-left font-label text-label-md text-on-surface-variant">
                    <th scope="col" className="py-gutter-xs">
                      ID
                    </th>
                    <th scope="col" className="py-gutter-xs">
                      Produk
                    </th>
                    <th scope="col" className="py-gutter-xs">
                      Holder (duty)
                    </th>
                    <th scope="col" className="py-gutter-xs">
                      Book stock
                    </th>
                    <th scope="col" className="py-gutter-xs">
                      Fisik anchor
                    </th>
                    <th scope="col" className="py-gutter-xs">
                      Pending delta
                    </th>
                    <th scope="col" className="py-gutter-xs">
                      Projected physical
                    </th>
                    <th scope="col" className="py-gutter-xs">
                      Safe available
                    </th>
                    <th scope="col" className="py-gutter-xs">
                      Operator &amp; shift
                    </th>
                    <th scope="col" className="py-gutter-xs">
                      Waktu pemeriksaan
                    </th>
                    <th scope="col" className="py-gutter-xs">
                      Status
                    </th>
                    <th scope="col" className="py-gutter-xs">
                      Aksi
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {discrepancies.map((d) => (
                    <tr
                      key={d.id}
                      className="border-t border-border-outline-variant align-top"
                    >
                      <td className="py-gutter-sm tabular-nums whitespace-nowrap">
                        {d.id}
                      </td>
                      <td className="py-gutter-sm">
                        {d.catalog_name ?? `Produk #${d.catalog_id ?? "—"}`}
                        <span className="block text-on-surface-variant">
                          #{d.catalog_id ?? "—"} · {d.catalog_unit ?? "—"}
                        </span>
                      </td>
                      <td className="py-gutter-sm">
                        {d.duty_user ?? "—"}
                        <span className="block text-on-surface-variant">
                          Slot {d.duty_slot ?? "—"} · duty #{d.duty_id}
                        </span>
                      </td>
                      <td className="py-gutter-sm tabular-nums whitespace-nowrap">
                        {formatQty(d.book_stock)}
                      </td>
                      <td className="py-gutter-sm tabular-nums whitespace-nowrap">
                        {formatQty(d.anchor_physical)}
                      </td>
                      <td
                        className={`py-gutter-sm tabular-nums whitespace-nowrap ${d.pending_delta < 0 ? "text-error" : d.pending_delta > 0 ? "text-primary" : ""}`}
                      >
                        {formatQty(d.pending_delta)}
                      </td>
                      <td className="py-gutter-sm tabular-nums whitespace-nowrap">
                        {formatQty(d.projected_physical)}
                      </td>
                      <td className="py-gutter-sm tabular-nums whitespace-nowrap">
                        {formatQty(d.safe_available)}
                      </td>
                      <td className="py-gutter-sm">
                        {d.reporter}
                        <span className="block text-on-surface-variant">
                          {d.resolved_by
                            ? `Resolved: ${d.resolved_by}`
                            : `Shift #${d.duty_id}`}
                        </span>
                      </td>
                      <td className="py-gutter-sm tabular-nums whitespace-nowrap">
                        {formatWib(d.reported_at)}
                      </td>
                      <td className="py-gutter-sm whitespace-nowrap">
                        <StatusBadge
                          variant={STATUS_VARIANT[d.check_status] ?? "neutral"}
                        >
                          {STATUS_LABEL[d.check_status] ?? "Status tidak dikenali"}
                        </StatusBadge>
                      </td>
                      <td className="py-gutter-sm">
                        <div className="flex flex-wrap gap-gutter-xs">
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() =>
                              void openDetail(
                                d.id,
                                d.check_status === "recount_required"
                                  ? "recount"
                                  : "approve",
                              )
                            }
                          >
                            Detail
                          </Button>
                          {d.check_status === "pending" && (
                            <>
                              <Button
                                variant="primary"
                                size="sm"
                                onClick={() => void openDetail(d.id, "approve")}
                              >
                                Setujui
                              </Button>
                              <Button
                                variant="danger"
                                size="sm"
                                onClick={() => void openDetail(d.id, "reject")}
                              >
                                Tolak
                              </Button>
                            </>
                          )}
                          {d.check_status === "recount_required" && (
                            <Button
                              variant="primary"
                              size="sm"
                              onClick={() => void openDetail(d.id, "recount")}
                            >
                              Hitung ulang
                            </Button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <p className="font-body text-body-sm text-on-surface-variant">
            Menampilkan hingga {discLimit ?? 200} temuan terbaru. Book stock,
            projected physical, pending delta, dan safe available dihitung dari
            kondisi saat ini; persetujuan memakai case_version dan anchor agar
            tidak berlaku pada data yang sudah berubah. Halaman ini owner-only;
            kasir tidak memiliki kewenangan approve/reject/recount.
          </p>
        </section>

        <section
          id="inventory-panel-mutasi"
          role="tabpanel"
          aria-labelledby="inventory-tab-mutasi"
          className={sectionClass(tab === "mutasi")}
        >
          <div className="flex flex-wrap items-center gap-gutter-sm">
            <h2 className="font-title text-title-lg">Riwayat Mutasi Stok</h2>
            <span className="font-body text-body-sm text-on-surface-variant">
              Menampilkan {movements.length} mutasi
            </span>
            {movementHasMore || movementLoading ? (
              <Button
                variant="outline"
                size="sm"
                onClick={() => void loadMoreMovements()}
                disabled={movementLoading || !movementHasMore}
                loading={movementLoading}
                data-testid="load-more-movements"
              >
                {movementLoading ? "Memuat..." : "Muat Lebih Banyak"}
              </Button>
            ) : null}
            <Button
              variant="outline"
              size="sm"
              onClick={() => void load()}
              disabled={loading || movementLoading}
            >
              Perbarui
            </Button>
          </div>
          {movementError && (
            <div className="flex flex-wrap items-center justify-between gap-gutter-sm rounded-md border border-error bg-error-container p-gutter-md text-on-error-container">
              <p className="font-body text-body-sm">{movementError}</p>
              <Button
                variant="outline"
                size="sm"
                onClick={() => void loadMoreMovements()}
                disabled={movementLoading}
              >
                Coba lagi
              </Button>
            </div>
          )}
          {movements.length === 0 ? (
            <EmptyState
              icon="inventory_2"
              title="Belum ada mutasi"
              description="Mutasi akan muncul di sini."
            />
          ) : (
            <>
              <div className="overflow-x-auto">
                <table
                  data-testid="mutation-table"
                  className="w-full min-w-[720px] text-body-sm"
                >
                  <caption className="sr-only">
                    Riwayat mutasi stok, terbaru pertama
                  </caption>
                  <thead>
                    <tr className="text-left font-label text-label-md text-on-surface-variant">
                      <th scope="col" className="py-gutter-xs">
                        ID
                      </th>
                      <th scope="col" className="py-gutter-xs">
                        Tipe
                      </th>
                      <th scope="col" className="py-gutter-xs">
                        Qty
                      </th>
                      <th scope="col" className="py-gutter-xs">
                        Produk
                      </th>
                      <th scope="col" className="py-gutter-xs">
                        Aktor
                      </th>
                      <th scope="col" className="py-gutter-xs">
                        Referensi
                      </th>
                      <th scope="col" className="py-gutter-xs">
                        Alasan
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {movements.map((m) => (
                      <tr
                        key={m.id}
                        className="border-t border-border-outline-variant"
                      >
                        <td className="py-gutter-sm tabular-nums whitespace-nowrap">
                          {m.id}
                        </td>
                        <td className="py-gutter-sm">
                          <StatusBadge variant={stockMovementVariant(m.type)}>
                            {stockMovementLabel(m.type)}
                          </StatusBadge>
                        </td>
                        <td className="py-gutter-sm tabular-nums whitespace-nowrap">
                          {m.quantity}
                        </td>
                        <td className="py-gutter-sm whitespace-nowrap">
                          #{m.catalog_id}
                        </td>
                        <td className="py-gutter-sm">{m.actor}</td>
                        <td className="py-gutter-sm">
                          {m.reference_id ?? "—"}
                        </td>
                        <td className="py-gutter-sm">{m.reason ?? "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div
                className="flex flex-wrap items-center justify-between gap-gutter-sm"
                aria-live="polite"
              >
                <p className="font-body text-body-sm text-on-surface-variant">
                  {movementLoading
                    ? "Memuat mutasi tambahan..."
                    : movementHasMore
                      ? "Menampilkan halaman pertama; klik Muat Lebih Banyak untuk data berikutnya."
                      : "Tidak ada mutasi tambahan."}
                </p>
              </div>
            </>
          )}
        </section>
      </main>

      {detail && (
        <div
          className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-surface/80 p-gutter-lg"
          role="dialog"
          aria-modal="true"
          aria-label="Detail selisih stok"
        >
          <div className="w-full max-w-3xl rounded-xl border border-border-outline-variant bg-surface-container-lowest p-gutter-lg shadow-xl">
            <div className="flex flex-wrap items-start justify-between gap-gutter-sm">
              <div>
                <h2 className="font-title text-title-lg">
                  Detail Selisih #{selected?.id}
                </h2>
                <p className="font-body text-body-sm text-on-surface-variant">
                  {selected?.catalog_name ??
                    `Produk #${selected?.catalog_id ?? "—"}`}{" "}
                  · {selected?.duty_user ?? "—"} · Slot{" "}
                  {selected?.duty_slot ?? "—"}
                </p>
              </div>
              <Button variant="ghost" size="sm" onClick={closeDetail}>
                Tutup
              </Button>
            </div>

            {actionError && (
              <Alert
                title="Tindakan gagal"
                variant="error"
                message={actionError}
              />
            )}
            {detailLoading && <LoadingSkeleton rows={4} />}

            {selected && (
              <div className="mt-gutter-md flex flex-col gap-gutter-md">
                <div className="grid grid-cols-2 gap-gutter-sm sm:grid-cols-4">
                  <div className="rounded-lg border border-border-outline-variant p-gutter-sm">
                    <div className="font-label text-label-md text-on-surface-variant">
                      Book stock
                    </div>
                    <div className="font-title text-title-lg tabular-nums">
                      {formatQty(selected.book_stock)}
                    </div>
                  </div>
                  <div className="rounded-lg border border-border-outline-variant p-gutter-sm">
                    <div className="font-label text-label-md text-on-surface-variant">
                      Anchor fisik
                    </div>
                    <div className="font-title text-title-lg tabular-nums">
                      {formatQty(selected.anchor_physical)}
                    </div>
                  </div>
                  <div className="rounded-lg border border-border-outline-variant p-gutter-sm">
                    <div className="font-label text-label-md text-on-surface-variant">
                      Pending delta
                    </div>
                    <div
                      className={`font-title text-title-lg tabular-nums ${selected.pending_delta < 0 ? "text-error" : "text-primary"}`}
                    >
                      {formatQty(selected.pending_delta)}
                    </div>
                  </div>
                  <div className="rounded-lg border border-border-outline-variant p-gutter-sm">
                    <div className="font-label text-label-md text-on-surface-variant">
                      Safe available
                    </div>
                    <div className="font-title text-title-lg tabular-nums">
                      {formatQty(selected.safe_available)}
                    </div>
                  </div>
                  <div className="rounded-lg border border-border-outline-variant p-gutter-sm">
                    <div className="font-label text-label-md text-on-surface-variant">
                      Projected physical
                    </div>
                    <div className="font-title text-title-lg tabular-nums">
                      {formatQty(selected.projected_physical)}
                    </div>
                  </div>
                  <div className="rounded-lg border border-border-outline-variant p-gutter-sm">
                    <div className="font-label text-label-md text-on-surface-variant">
                      Case version
                    </div>
                    <div className="font-title text-title-lg tabular-nums">
                      v{selected.case_version}
                    </div>
                  </div>
                  <div className="rounded-lg border border-border-outline-variant p-gutter-sm">
                    <div className="font-label text-label-md text-on-surface-variant">
                      Status
                    </div>
                    <StatusBadge
                      variant={
                        STATUS_VARIANT[selected.check_status] ?? "neutral"
                      }
                    >
                      {STATUS_LABEL[selected.check_status] ?? "Status tidak dikenali"}
                    </StatusBadge>
                  </div>
                  <div className="rounded-lg border border-border-outline-variant p-gutter-sm">
                    <div className="font-label text-label-md text-on-surface-variant">
                      Operator / shift
                    </div>
                    <div className="font-body text-body-sm">
                      {selected.reporter}
                    </div>
                    <div className="text-on-surface-variant">
                      Duty #{selected.duty_id}
                    </div>
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-gutter-sm sm:grid-cols-2">
                  <div className="rounded-lg border border-border-outline-variant p-gutter-sm">
                    <div className="font-label text-label-md text-on-surface-variant">
                      Catalog
                    </div>
                    <div className="font-body text-body-sm">
                      {detail?.catalog
                        ? `${detail.catalog.name} (${stockModeLabel(detail.catalog.stock_mode)})`
                        : `Produk #${selected.catalog_id ?? "—"}`}
                    </div>
                  </div>
                  <div className="rounded-lg border border-border-outline-variant p-gutter-sm">
                    <div className="font-label text-label-md text-on-surface-variant">
                      Duty / count
                    </div>
                    <div className="font-body text-body-sm">
                      {detail?.duty
                        ? `${detail.duty.user} · slot ${detail.duty.slot}`
                        : "Duty tidak tersedia"}
                      {detail?.inventory_count
                        ? ` · count #${Number(detail.inventory_count.id)}`
                        : ""}
                    </div>
                  </div>
                </div>

                <div className="rounded-lg border border-border-outline-variant p-gutter-sm">
                  <div className="font-label text-label-md text-on-surface-variant">
                    Alasan / pelaporan
                  </div>
                  <div className="font-body text-body-sm">
                    {selected.reason ?? "—"}
                  </div>
                  <div className="text-on-surface-variant">
                    Dilaporkan oleh {selected.reporter} pada{" "}
                    {formatWibLong(selected.reported_at)} · sistem{" "}
                    {selected.sys_stock_at_audit} · fisik{" "}
                    {selected.phys_stock_at_audit} · selisih {selected.diff}
                  </div>
                  {selected.resolved_by && (
                    <div className="text-on-surface-variant">
                      Diselesaikan oleh {selected.resolved_by} pada{" "}
                      {formatWibLong(selected.resolved_at ?? undefined)} ·{" "}
                      {selected.resolution_reason ?? "—"}
                    </div>
                  )}
                </div>

                <div>
                  <h3 className="font-title text-title-md">Riwayat event</h3>
                  <div className="mt-gutter-xs flex flex-col gap-gutter-xs">
                    {(detail?.events ?? []).length === 0 ? (
                      <p className="font-body text-body-sm text-on-surface-variant">
                        Belum ada event.
                      </p>
                    ) : (
                      (detail?.events ?? []).map((event) => (
                        <div
                          key={event.id}
                          className="rounded border border-border-outline-variant p-gutter-sm"
                        >
                          <div className="flex flex-wrap items-center gap-gutter-sm">
                            <StatusBadge variant="neutral">
                              {event.event}
                            </StatusBadge>
                            <span className="font-body text-body-sm">
                              {event.actor}
                            </span>
                            <span className="text-on-surface-variant">
                              v{event.case_version} ·{" "}
                              {formatWib(event.event_at)}
                            </span>
                          </div>
                          <div className="text-on-surface-variant">
                            book {event.book_snapshot} · projected{" "}
                            {event.projected_snapshot} · pending{" "}
                            {event.pending_delta} · fisik{" "}
                            {formatQty(event.physical_snapshot)}
                          </div>
                          {event.note && (
                            <div className="font-body text-body-sm">
                              {event.note}
                            </div>
                          )}
                          {event.correction_ref_id && (
                            <div className="text-on-surface-variant">
                              Correction ref: {event.correction_ref_id}
                            </div>
                          )}
                        </div>
                      ))
                    )}
                  </div>
                </div>

                {detailActions && selected.check_status === "pending" && (
                  <div className="rounded-lg border border-border-outline-variant bg-surface-container-low p-gutter-md">
                    <h3 className="font-title text-title-md">
                      {detailActions === "approve"
                        ? "Setujui selisih"
                        : "Tolak selisih"}
                    </h3>
                    <p className="font-body text-body-sm text-on-surface-variant">
                      Aksi ini memakai case_version v{selected.case_version},
                      anchor fisik {formatQty(selected.anchor_physical)}, dan
                      anchor book {formatQty(selected.anchor_book_stock)}. Jika
                      data berubah, server akan menolak dengan 409 dan tidak
                      memutasi stok.
                    </p>
                    <label className="mt-gutter-sm flex flex-col gap-gutter-xs font-body text-body-sm">
                      Alasan{" "}
                      {detailActions === "approve"
                        ? "persetujuan"
                        : "penolakan"}{" "}
                      (wajib)
                      <textarea
                        value={
                          detailActions === "approve"
                            ? approveReason
                            : rejectReason
                        }
                        onChange={(e) =>
                          detailActions === "approve"
                            ? setApproveReason(e.target.value)
                            : setRejectReason(e.target.value)
                        }
                        className="input-field min-h-[96px] w-full"
                        required
                      />
                    </label>
                    <div className="mt-gutter-sm flex flex-wrap gap-gutter-sm">
                      <Button
                        variant={
                          detailActions === "approve" ? "primary" : "danger"
                        }
                        loading={submitting}
                        disabled={submitting}
                        onClick={() =>
                          void (detailActions === "approve"
                            ? submitApprove()
                            : submitReject())
                        }
                      >
                        {detailActions === "approve"
                          ? "Setujui & sesuaikan stok"
                          : "Tolak & minta recount"}
                      </Button>
                      <Button
                        variant="outline"
                        onClick={closeDetail}
                        disabled={submitting}
                      >
                        Batal
                      </Button>
                    </div>
                  </div>
                )}

                {detailActions === "recount" &&
                  selected.check_status === "recount_required" && (
                    <div className="rounded-lg border border-border-outline-variant bg-surface-container-low p-gutter-md">
                      <h3 className="font-title text-title-md">
                        Hitung ulang fisik
                      </h3>
                      <p className="font-body text-body-sm text-on-surface-variant">
                        Hasil hitung ulang mengganti anchor fisik dan membuat
                        versi baru. Tidak ada penyesuaian otomatis. Jika hasil
                        sama dengan book, status menjadi
                        reconciled_without_adjustment.
                      </p>
                      <div className="mt-gutter-sm grid grid-cols-1 gap-gutter-sm sm:grid-cols-2">
                        <label className="flex flex-col gap-gutter-xs font-body text-body-sm">
                          Quantity fisik baru
                          <input
                            type="number"
                            min={0}
                            value={recountQty}
                            onChange={(e) =>
                              setRecountQty(Number(e.target.value))
                            }
                            className="input-field min-h-[44px] w-full"
                          />
                        </label>
                        <label className="flex flex-col gap-gutter-xs font-body text-body-sm">
                          Catatan (opsional)
                          <input
                            value={recountNote}
                            onChange={(e) => setRecountNote(e.target.value)}
                            className="input-field min-h-[44px] w-full"
                          />
                        </label>
                      </div>
                      <div className="mt-gutter-sm flex flex-wrap gap-gutter-sm">
                        <Button
                          variant="primary"
                          loading={submitting}
                          disabled={submitting}
                          onClick={() => void submitRecount()}
                        >
                          Simpan hitung ulang
                        </Button>
                        <Button
                          variant="outline"
                          onClick={closeDetail}
                          disabled={submitting}
                        >
                          Batal
                        </Button>
                      </div>
                    </div>
                  )}

                {!detailActions &&
                  selected.check_status !== "recount_required" && (
                    <p className="font-body text-body-sm text-on-surface-variant">
                      Kasus ini tidak memiliki tindakan yang tersedia untuk
                      statusnya. Gunakan tombol Perbarui agar data terbaru.
                    </p>
                  )}
              </div>
            )}
          </div>
        </div>
      )}
      {showInitialModal && initialBalance?.eligible && (
        <InitialInventoryModal
          initial={initialBalance}
          onClose={() => setShowInitialModal(false)}
          onSuccess={(result) => void afterInitialSuccess(result)}
        />
      )}
    </div>
  );
}
