// F4-P1/P2/P3/P4: POS katalog, keranjang, pembayaran OD-EXT-1, idempotency,
// IndexedDB pending journal, recovery, dan struk digital dari server.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useOutletContext } from "react-router-dom";
import {
  listCatalog,
  submitSale,
  getSaleStatus,
  type CatalogItem,
} from "@/api/client";
import { isApiError } from "@/api/client";
import { fetchShiftState, type ActiveShift } from "@/features/f3/activeShift";
import { computeSaleFingerprint } from "@/features/f4/saleFingerprint";
import {
  matchingRejection,
  validStatusRejection,
} from "@/features/f4/pendingRecovery";
import {
  deletePendingSale,
  listPendingSales,
  savePendingSale,
  type PendingSaleRecord,
  type PendingSaleSummary,
} from "@/features/f4/pendingSale";
import { getAuthState } from "@/auth/store";
import {
  Button,
  Alert,
  LoadingSkeleton,
  StatusBadge,
  Modal,
} from "@/components/ui";
import { NumericField } from "@/components/ui/NumericField";
import { Header } from "@/components/layout/Header";
import { ProductImage } from "@/features/f8/ProductImage";
import { formatCurrency, parseCurrency } from "@/types/index";
import { stockModeLabel } from "@/utils/stockMode";
import type {
  SaleItemInput,
  SalePaymentMethod,
  SaleRequest,
  SaleResult,
  SaleStatusResponse,
} from "@/types/index";

type ShiftKind = "loading" | "own" | "none" | "other" | "unavailable";

function newKey(): string {
  if (typeof crypto.randomUUID === "function") return crypto.randomUUID();
  // Fallback v4 UUID; server tetap memvalidasi bentuk UUID.
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join(
    "",
  );
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

function isSellableCatalogItem(item: CatalogItem): boolean {
  if (item.is_active !== 1 || item.is_internal) return false;
  if (item.can_sell === false) return false;
  // Defense-in-depth for legacy rows: shared_pool is a package mode and
  // requires a canonical composition; an eceran/shared_pool row is never sellable.
  if (item.stock_mode === "shared_pool" && item.type !== "paket") return false;
  return true;
}

function paymentLabel(method: SalePaymentMethod): string {
  return method;
}

export function PosPage() {
  const context = useOutletContext<{ toggleDrawer: () => void }>();
  const toggleDrawer = context?.toggleDrawer ?? (() => {});
  const owner = getAuthState().user;
  const [kind, setKind] = useState<ShiftKind>("loading");
  const [shift, setShift] = useState<ActiveShift | null>(null);
  const [catalog, setCatalog] = useState<CatalogItem[]>([]);
  const [cart, setCart] = useState<Record<number, number>>({});
  const [method, setMethod] = useState<SalePaymentMethod>("Tunai");
  const [cash, setCash] = useState<number | null>(0);
  const [qris, setQris] = useState<number | null>(0);
  const [confirmed, setConfirmed] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [pendingList, setPendingList] = useState<PendingSaleRecord[]>([]);
  const [statusState, setStatusState] = useState<Record<string, string>>({});
  const [statusMessage, setStatusMessage] = useState<Record<string, string>>(
    {},
  );
  const [checkingKey, setCheckingKey] = useState<string | null>(null);
  const [receipt, setReceipt] = useState<SaleResult | null>(null);
  const submitLockRef = useRef(false);
  const catalogHeadingRef = useRef<HTMLHeadingElement>(null);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  const cartItems = useMemo<SaleItemInput[]>(() => {
    const byId = new Map(catalog.map((item) => [item.id, item]));
    return Object.entries(cart)
      .map(([id, quantity]) => ({ catalog_id: Number(id), qty: quantity }))
      .filter((item) => item.qty > 0 && byId.has(item.catalog_id))
      .sort((a, b) => a.catalog_id - b.catalog_id);
  }, [cart, catalog]);

  const catalogById = useMemo(
    () => new Map(catalog.map((item) => [item.id, item])),
    [catalog],
  );
  const subtotal = useMemo(
    () =>
      cartItems.reduce(
        (sum, item) =>
          sum + (catalogById.get(item.catalog_id)?.price ?? 0) * item.qty,
        0,
      ),
    [cartItems, catalogById],
  );
  const total = subtotal;

  const cashAmount =
    method === "Tunai" ? (cash ?? 0) : method === "QRIS" ? 0 : (cash ?? 0);
  const qrisAmount =
    method === "QRIS" ? total : method === "Kombinasi" ? (qris ?? 0) : 0;
  const received =
    method === "Tunai"
      ? (cash ?? 0)
      : method === "QRIS"
        ? total
        : (cash ?? 0) + (qris ?? 0);
  const changeDue = received - total;

  const canPay = useMemo(
    () =>
      canPayDepends(
        kind,
        shift,
        cartItems.length,
        total,
        method,
        cash,
        qris,
        confirmed,
        qrisAmount,
      ),
    [
      kind,
      shift,
      cartItems.length,
      total,
      method,
      cash,
      qris,
      confirmed,
      qrisAmount,
    ],
  );

  const hasPending = pendingList.some(
    (record) => statusState[record.key] !== "recorded",
  );

  const closeReceipt = () => {
    setReceipt(null);
    window.setTimeout(() => catalogHeadingRef.current?.focus(), 0);
  };

  const refreshPending = useCallback(async () => {
    if (!owner) return;
    try {
      setPendingList(await listPendingSales(owner));
    } catch {
      setError("Jurnal pending IndexedDB tidak dapat dibaca. Muat ulang tab.");
    }
  }, [owner]);

  const refreshCatalogForCheckout = useCallback(async () => {
    const response = await listCatalog();
    if (!response || !Array.isArray(response.catalog))
      throw new Error("Respons katalog tidak lengkap.");
    const fresh = response.catalog.filter(isSellableCatalogItem);
    const freshById = new Map(fresh.map((item) => [item.id, item]));
    const changed = cartItems.filter((item) => {
      const current = catalogById.get(item.catalog_id);
      const latest = freshById.get(item.catalog_id);
      return !current || !latest || current.price !== latest.price;
    });
    setCatalog(fresh);
    return { changed };
  }, [cartItems, catalogById]);

  const checkStatus = useCallback(
    async (record: PendingSaleRecord) => {
      setCheckingKey(record.key);
      setError(null);
      try {
        const result: SaleStatusResponse = await getSaleStatus({
          key: record.key,
          fingerprint: record.fingerprint,
        });
        const rejection = validStatusRejection(result, record);
        if (result.state === "recorded" && result.sale) {
          await deletePendingSale(record.key);
          setReceipt(result.sale);
          setNotice(
            "Transaksi asli sudah tercatat di server. Pending dikeluarkan dari jurnal.",
          );
        } else if (rejection) {
          await deletePendingSale(record.key);
          setError(
            `Transaksi ditolak definitif: ${rejection.error_code}. Pending dikeluarkan setelah metadata diverifikasi.`,
          );
        } else if (result.state === "not_recorded") {
          setStatusState((previous) => ({
            ...previous,
            [record.key]: "not_recorded",
          }));
          setStatusMessage((previous) => ({
            ...previous,
            [record.key]:
              "Belum tercatat. Kirim ulang dengan key asli hanya bila kamu yakin tidak ada risiko ganda.",
          }));
        } else {
          setStatusState((previous) => ({
            ...previous,
            [record.key]: "conflict",
          }));
          setStatusMessage((previous) => ({
            ...previous,
            [record.key]:
              "Status/rejeksi tidak cocok dengan pending ini. Jangan kirim ulang; eskalasi ke Owner.",
          }));
        }
        await refreshPending();
      } catch {
        setStatusMessage((previous) => ({
          ...previous,
          [record.key]:
            "Status tidak dapat diperiksa. Periksa lagi nanti; jangan kirim ulang.",
        }));
      } finally {
        setCheckingKey(null);
      }
    },
    [refreshPending],
  );

  const retryPending = useCallback(
    async (record: PendingSaleRecord) => {
      if (statusState[record.key] !== "not_recorded") {
        setError(
          "Kirim ulang hanya boleh setelah status not_recorded terverifikasi.",
        );
        return;
      }
      if (submitLockRef.current) return;
      submitLockRef.current = true;
      setSubmitting(true);
      setError(null);
      try {
        const result = await submitSale(record.payload);
        await deletePendingSale(record.key);
        setReceipt(result.sale);
        setNotice(
          result.duplicate ? "Transaksi sudah tercatat di server." : null,
        );
        await refreshPending();
      } catch (err) {
        const rejection = matchingRejection(
          err,
          record.key,
          record.fingerprint,
          owner,
        );
        if (rejection) {
          await deletePendingSale(record.key);
          setError(
            `Transaksi ditolak definitif: ${rejection.error_code}. Pending dikeluarkan setelah metadata diverifikasi.`,
          );
        } else if (
          isApiError(err) &&
          err.status >= 400 &&
          err.status < 500 &&
          err.status !== 429
        ) {
          if (err.status === 409 && err.code === "IDEMPOTENCY_CONFLICT") {
            setError(
              "Konflik idempotency: key sama dengan payload berbeda. Jangan ulang; eskalasi ke Owner. Pending dipertahankan.",
            );
          } else {
            setError(
              "Transaksi belum pasti. Pending dipertahankan; periksa status tanpa mengubah key. Jangan kirim ulang berdasarkan status HTTP saja.",
            );
          }
        } else {
          setError(
            "Transaksi belum pasti. Pending dipertahankan; periksa status tanpa mengubah key.",
          );
        }
      } finally {
        submitLockRef.current = false;
        setSubmitting(false);
        await refreshPending();
      }
    },
    [owner, refreshPending, statusState],
  );

  const submitNew = async () => {
    if (submitLockRef.current) return;
    if (!canPay || !shift) {
      setError(
        "Isi keranjang dan pembayaran yang valid, dan pastikan shift aktif milik Anda.",
      );
      return;
    }
    submitLockRef.current = true;
    setSubmitting(true);
    setError(null);
    try {
      let refresh: { changed: typeof cartItems };
      try {
        refresh = await refreshCatalogForCheckout();
      } catch {
        setError(
          "Katalog tidak dapat dimuat; transaksi tidak dikirim. Muat ulang lalu coba lagi.",
        );
        return;
      }
      if (refresh.changed.length > 0) {
        const names = refresh.changed
          .map(
            (item) =>
              catalogById.get(item.catalog_id)?.name ??
              `Produk #${item.catalog_id}`,
          )
          .join(", ");
        setError(
          `Harga katalog berubah untuk: ${names}. Perbarui keranjang dan konfirmasi ulang sebelum membayar.`,
        );
        return;
      }
      const key = newKey();
      const payload: SaleRequest = {
        key,
        shift: shift.id,
        items: cartItems,
        payment_method: method,
        cash_amount: cashAmount,
        qr_amount: qrisAmount,
        received,
        confirmed: method === "Tunai" ? true : confirmed,
        expected_total: total,
      };
      const summary: PendingSaleSummary = {
        items: cartItems.map((item) => {
          const product = catalogById.get(item.catalog_id)!;
          return {
            catalog_id: product.id,
            name: product.name,
            unit: product.unit,
            unit_price: product.price,
            quantity: item.qty,
            subtotal: product.price * item.qty,
          };
        }),
        subtotal,
        total,
        payment_method: method,
        cash_amount: cashAmount,
        qr_amount: qrisAmount,
        received,
        change_due: changeDue,
        shift: shift.id,
        seller: owner,
      };
      let pendingRecord: PendingSaleRecord | null = null;
      try {
        const fingerprint = await computeSaleFingerprint(payload, owner);
        pendingRecord = {
          key,
          fingerprint,
          owner,
          payload,
          createdAt: Date.now(),
          summary,
        };
        await savePendingSale(pendingRecord);
      } catch {
        setError(
          "Penyimpanan jurnal pending gagal. Transaksi tidak dikirim; muat ulang tab lalu coba lagi.",
        );
        return;
      }
      try {
        const result = await submitSale(payload);
        await deletePendingSale(key);
        setReceipt(result.sale);
        setCart({});
        setCash(0);
        setQris(0);
        setConfirmed(false);
        setNotice(
          result.duplicate
            ? "Transaksi sudah ada di server; hasil yang sama ditampilkan."
            : null,
        );
      } catch (err) {
        const rejection = pendingRecord
          ? matchingRejection(
              err,
              pendingRecord.key,
              pendingRecord.fingerprint,
              owner,
            )
          : null;
        if (rejection) {
          await deletePendingSale(key);
          setError(
            `Transaksi ditolak definitif: ${rejection.error_code}. Keranjang tetap; konfirmasi ulang dengan pembayaran baru.`,
          );
        } else if (
          isApiError(err) &&
          err.status >= 400 &&
          err.status < 500 &&
          err.status !== 429
        ) {
          if (err.status === 409 && err.code === "IDEMPOTENCY_CONFLICT") {
            setError(
              "Konflik idempotency: key sama dengan payload berbeda. Jangan ulang; eskalasi ke Owner. Pending dipertahankan.",
            );
          } else {
            setError(
              "Transaksi belum pasti. Pending dipertahankan; periksa status tanpa mengubah key. Jangan kirim ulang berdasarkan status HTTP saja.",
            );
          }
        } else {
          setError(
            "Transaksi belum pasti. Pending dipertahankan; periksa status tanpa mengubah key.",
          );
        }
      }
    } finally {
      submitLockRef.current = false;
      setSubmitting(false);
      await refreshPending();
    }
  };

  useEffect(() => {
    let mounted = true;
    const load = async () => {
      setKind("loading");
      const state = await fetchShiftState();
      if (!mounted) return;
      setKind(state.kind);
      if (state.kind === "own" && state.active) {
        setShift(state.active);
        try {
          const response = await listCatalog();
          if (!response || !Array.isArray(response.catalog))
            throw new Error("Respons katalog tidak lengkap.");
          setCatalog(response.catalog.filter(isSellableCatalogItem));
        } catch {
          setCatalog([]);
          setError(
            "Katalog produk tidak dapat dimuat. POS diblokir sampai katalog tersedia.",
          );
        }
      } else {
        setShift(null);
        setCatalog([]);
      }
      if (mounted) {
        let pending: PendingSaleRecord[] = [];
        try {
          pending = await listPendingSales(owner);
          setPendingList(pending);
        } catch {
          setError(
            "Jurnal pending IndexedDB tidak dapat dibaca. Muat ulang tab.",
          );
        }
        for (const record of pending) await checkStatus(record);
      }
    };
    void load();
    return () => {
      mounted = false;
    };
  }, [checkStatus, owner, refreshPending]);

  const addItem = (product: CatalogItem) => {
    setCart((previous) => ({
      ...previous,
      [product.id]: (previous[product.id] ?? 0) + 1,
    }));
    setError(null);
  };
  const decreaseItem = (productId: number) => {
    setCart((previous) => {
      const next = { ...previous };
      const quantity = (previous[productId] ?? 0) - 1;
      if (quantity > 0) next[productId] = quantity;
      else delete next[productId];
      return next;
    });
  };
  const removeItem = (productId: number) => {
    setCart((previous) => {
      const next = { ...previous };
      delete next[productId];
      return next;
    });
  };

  if (kind === "loading") {
    return (
      <div className="w-full max-w-full min-w-0 basis-0 flex-none bg-surface text-on-surface">
        <Header title="POS • Memuat..." onMenuToggle={toggleDrawer} />
        <main className="flex-1 p-gutter-md lg:p-gutter-xl flex flex-col gap-gutter-lg max-w-7xl w-full mx-auto">
          <LoadingSkeleton rows={8} />
        </main>
      </div>
    );
  }

  if (kind === "other") {
    return (
      <div className="w-full max-w-full min-w-0 basis-0 flex-none bg-surface text-on-surface">
        <Header title="POS" onMenuToggle={toggleDrawer} />
        <main className="flex-1 p-gutter-md lg:p-gutter-xl max-w-4xl w-full mx-auto">
          <Alert
            variant="error"
            title="Shift aktif milik operator lain"
            message="Anda tidak dapat mencatat penjualan pada shift milik kasir lain."
          />
        </main>
      </div>
    );
  }

  if (kind === "unavailable") {
    return (
      <div className="w-full max-w-full min-w-0 basis-0 flex-none bg-surface text-on-surface">
        <Header title="POS" onMenuToggle={toggleDrawer} />
        <main className="flex-1 p-gutter-md lg:p-gutter-xl max-w-4xl w-full mx-auto">
          <Alert
            variant="error"
            title="Server tidak dapat dijangkau"
            message="Periksa jaringan lalu muat ulang halaman. Shift tidak disimpan secara lokal."
          />
        </main>
      </div>
    );
  }

  if (kind === "none") {
    return (
      <div className="w-full max-w-full min-w-0 basis-0 flex-none bg-surface text-on-surface">
        <Header title="POS" onMenuToggle={toggleDrawer} />
        <main className="flex-1 p-gutter-md lg:p-gutter-xl max-w-3xl w-full mx-auto">
          <Alert
            variant="warning"
            title="Belum ada shift aktif"
            message="Buka shift terlebih dahulu sebelum mencatat penjualan."
          />
        </main>
      </div>
    );
  }

  return (
    <div className="w-full max-w-full min-w-0 basis-0 flex-none bg-surface text-on-surface">
      <Header
        title={`POS • Shift ${shift?.slot ?? ""}`}
        onMenuToggle={toggleDrawer}
      />
      <main className="flex-1 p-gutter-md sm:p-gutter-lg lg:p-gutter-xl flex flex-col gap-gutter-lg max-w-7xl w-full mx-auto pb-28 lg:pb-8">
        {pendingList.length > 0 && (
          <section
            className="bg-warning-container border border-warning rounded-md p-gutter-lg flex flex-col gap-gutter-sm"
            aria-label="Pending transaksi"
          >
            <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
              <h2 className="font-title text-title-lg text-on-surface">
                Transaksi belum pasti
              </h2>
              <StatusBadge variant="warning">{`${pendingList.length} pending`}</StatusBadge>
            </div>
            <p className="font-body text-body-md text-on-surface-variant">
              Jurnal IndexedDB mempertahankan request dan pembayaran asli
              setelah reload/restart. Jangan kirim ulang yang
              conflict/unverifiable.
            </p>
            {pendingList.map((record) => {
              const state = statusState[record.key];
              const message = statusMessage[record.key];
              const summary = record.summary;
              const items = summary?.items ?? [];
              const totalLabel = summary
                ? formatCurrency(summary.total)
                : "Tidak tersedia (snapshot belum tersedia)";
              const badgeVariant =
                state === "recorded" || state === "not_recorded"
                  ? state === "recorded"
                    ? "success"
                    : "warning"
                  : state === "conflict" ||
                      state === "unverifiable" ||
                      state === "definitive_rejection"
                    ? "error"
                    : "warning";
              const canRetry = state === "not_recorded";
              const escalation =
                state === "conflict" || state === "unverifiable";
              const copyText = JSON.stringify(
                {
                  key: record.key,
                  fingerprint: record.fingerprint,
                  owner: record.owner,
                  status: state ?? "belum diperiksa",
                  message: message ?? null,
                  createdAt: new Date(record.createdAt).toISOString(),
                },
                null,
                2,
              );
              const copyEscalation = async () => {
                try {
                  await navigator.clipboard.writeText(copyText);
                  setCopiedKey(record.key);
                } catch {
                  setError(
                    "Gagal menyalin detail eskalasi. Salin manual key dan fingerprint.",
                  );
                }
              };
              return (
                <div
                  key={record.key}
                  className="bg-surface-lowest border border-border-outline-variant rounded p-gutter-md flex flex-col gap-gutter-sm"
                >
                  <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
                    <div className="flex flex-col">
                      <span className="font-label text-label-md text-on-surface">
                        {paymentLabel(record.payload.payment_method)} • shift #
                        {record.payload.shift} • {record.owner}
                      </span>
                      <span className="font-body text-body-sm text-on-surface-variant">
                        Waktu transaksi:{" "}
                        {new Date(record.createdAt).toLocaleString("id-ID")}
                      </span>
                      <span className="font-body text-body-sm text-on-surface-variant break-all">
                        Idempotency key: <code>{record.key}</code>
                      </span>
                    </div>
                    <StatusBadge variant={badgeVariant}>
                      {state ?? "belum diperiksa"}
                    </StatusBadge>
                  </div>
                  <ul className="font-body text-body-sm text-on-surface flex flex-col gap-gutter-xs">
                    {items.length > 0
                      ? items.map((item) => (
                          <li
                            key={item.catalog_id}
                            className="flex items-center justify-between gap-gutter-sm"
                          >
                            <span>
                              {item.name} × {item.quantity}
                            </span>
                            <span className="tabular-nums">
                              {formatCurrency(item.subtotal)}
                            </span>
                          </li>
                        ))
                      : record.payload.items.map((item) => (
                          <li
                            key={item.catalog_id}
                            className="flex items-center justify-between gap-gutter-sm"
                          >
                            <span>
                              Produk #{item.catalog_id} × {item.qty} (nama tidak
                              ada dalam snapshot)
                            </span>
                            <span className="tabular-nums">—</span>
                          </li>
                        ))}
                  </ul>
                  <div className="grid grid-cols-1 gap-gutter-xs font-body text-body-sm text-on-surface-variant">
                    <div>Total: {totalLabel}</div>
                    <div>
                      Pembayaran: {paymentLabel(record.payload.payment_method)}{" "}
                      • Tunai {formatCurrency(record.payload.cash_amount)} •
                      QRIS {formatCurrency(record.payload.qr_amount)} • Diterima{" "}
                      {formatCurrency(record.payload.received)} • Kembalian{" "}
                      {summary
                        ? formatCurrency(summary.change_due)
                        : "Tidak tersedia"}
                    </div>
                    <div>
                      Status pemulihan:{" "}
                      {message ??
                        "Klik periksa status untuk mencari tahu apakah transaksi tersimpan."}
                    </div>
                  </div>
                  {escalation && (
                    <div className="rounded border border-error bg-error-container/60 p-gutter-sm flex flex-col gap-gutter-xs">
                      <p className="font-body text-body-sm text-on-surface">
                        <strong>Eskalasi ke Owner:</strong> jangan kirim ulang.
                        Simpan key, fingerprint, waktu, tangkapan layar, dan
                        status; Owner memeriksa rejected_uuid/replay dan
                        menyelesaikan manual. Jangan force delete/retry tanpa
                        bukti transaksi.
                      </p>
                      <Button
                        type="button"
                        variant="outline"
                        onClick={() => void copyEscalation()}
                      >
                        {copiedKey === record.key
                          ? "Detail disalin"
                          : "Salin detail eskalasi"}
                      </Button>
                    </div>
                  )}
                  <div className="flex flex-wrap gap-gutter-sm">
                    <Button
                      type="button"
                      variant="outline"
                      disabled={checkingKey === record.key}
                      onClick={() => void checkStatus(record)}
                    >
                      {checkingKey === record.key
                        ? "Memeriksa..."
                        : "Periksa status"}
                    </Button>
                    <Button
                      type="button"
                      variant="primary"
                      disabled={
                        !canRetry || checkingKey === record.key || submitting
                      }
                      onClick={() => void retryPending(record)}
                    >
                      Kirim ulang (bila not_recorded)
                    </Button>
                  </div>
                </div>
              );
            })}
          </section>
        )}

        {error && (
          <Alert
            variant="error"
            title="Transaksi tidak selesai"
            message={error}
          />
        )}
        {notice && <Alert variant="success" title="Info" message={notice} />}

        <div className="grid grid-cols-1 lg:grid-cols-[1fr_380px] gap-gutter-lg items-start">
          <section
            className="bg-surface-lowest border border-border-outline-variant rounded-md shadow-sm flex flex-col"
            aria-label="Katalog produk"
          >
            <header className="p-gutter-lg border-b border-border-outline-variant flex flex-wrap items-center justify-between gap-gutter-sm">
              <div>
                <h2
                  ref={catalogHeadingRef}
                  tabIndex={-1}
                  className="font-title text-title-lg text-on-surface"
                >
                  Katalog produk
                </h2>
                <p className="font-body text-body-sm text-on-surface-variant">
                  Produk aktif dan non-internal; harga ditampilkan sebagai
                  estimasi.
                </p>
              </div>
              <StatusBadge variant="success">{`${catalog.length} produk`}</StatusBadge>
            </header>
            <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-gutter-md p-gutter-md">
              {catalog.map((product) => (
                <button
                  key={product.id}
                  type="button"
                  onClick={() => addItem(product)}
                  className="text-left bg-surface border border-border-outline-variant rounded-md p-gutter-md hover:border-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary min-h-[44px]"
                >
                  <div className="mb-2 aspect-[4/3] overflow-hidden rounded border border-border-outline-variant bg-surface-low">
                    <ProductImage
                      product={product}
                      className="h-full w-full"
                      alt={`Foto ${product.name}`}
                      fit="contain"
                    />
                  </div>
                  <span className="font-label text-label-md text-on-surface">
                    {product.name}
                  </span>
                  <span className="block font-body text-body-sm text-on-surface-variant mt-1">
                    {formatCurrency(product.price)} / {product.unit}
                  </span>
                  <span className="block font-body text-body-sm text-on-surface-variant">
                    {stockModeLabel(product.stock_mode)}
                  </span>
                </button>
              ))}
            </div>
          </section>

          <aside
            className="bg-surface-lowest border border-border-outline-variant rounded-md shadow-sm flex flex-col"
            aria-label="Keranjang dan pembayaran"
          >
            <header className="p-gutter-lg border-b border-border-outline-variant">
              <h2 className="font-title text-title-lg text-on-surface">
                Keranjang
              </h2>
            </header>
            <div className="p-gutter-md flex flex-col gap-gutter-sm max-h-[360px] overflow-y-auto">
              {cartItems.length === 0 ? (
                <p className="font-body text-body-sm text-on-surface-variant">
                  Keranjang kosong. Pilih produk dari katalog.
                </p>
              ) : (
                cartItems.map((item) => {
                  const product = catalogById.get(item.catalog_id)!;
                  return (
                    <div
                      key={item.catalog_id}
                      className="flex items-start justify-between gap-gutter-sm"
                    >
                      <div className="flex flex-col min-w-0">
                        <span className="font-label text-label-md text-on-surface">
                          {product.name}
                        </span>
                        <span className="font-body text-body-sm text-on-surface-variant">
                          {formatCurrency(product.price)} × {item.qty}
                        </span>
                      </div>
                      <div className="flex items-center gap-gutter-xs">
                        <Button
                          type="button"
                          variant="outline"
                          onClick={() => decreaseItem(item.catalog_id)}
                          aria-label={`Kurangi ${product.name}`}
                        >
                          −
                        </Button>
                        <span className="font-label text-label-lg text-on-surface tabular-nums min-w-[2rem] text-center">
                          {item.qty}
                        </span>
                        <Button
                          type="button"
                          variant="outline"
                          onClick={() => addItem(product)}
                          aria-label={`Tambah ${product.name}`}
                        >
                          +
                        </Button>
                        <Button
                          type="button"
                          variant="ghost"
                          onClick={() => removeItem(item.catalog_id)}
                          aria-label={`Hapus ${product.name}`}
                        >
                          Hapus
                        </Button>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
            <div className="border-t border-border-outline-variant p-gutter-md flex flex-col gap-gutter-sm">
              <div className="flex items-center justify-between">
                <span className="font-body text-body-md text-on-surface-variant">
                  Subtotal (estimasi)
                </span>
                <span className="font-label text-label-lg text-on-surface tabular-nums">
                  {formatCurrency(subtotal)}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="font-label text-label-lg text-on-surface">
                  Total server nanti
                </span>
                <span className="font-label text-title-md text-on-surface tabular-nums">
                  {formatCurrency(total)}
                </span>
              </div>

              <fieldset className="flex flex-col gap-gutter-xs">
                <legend className="font-label text-label-md text-on-surface">
                  Metode pembayaran
                </legend>
                <div className="flex flex-wrap gap-gutter-sm">
                  {(["Tunai", "QRIS", "Kombinasi"] as const).map((option) => (
                    <Button
                      key={option}
                      type="button"
                      variant={method === option ? "primary" : "outline"}
                      onClick={() => {
                        setMethod(option);
                        setConfirmed(false);
                      }}
                    >
                      {option}
                    </Button>
                  ))}
                </div>
              </fieldset>

              {method === "Tunai" && (
                <label className="flex flex-col gap-gutter-xs">
                  <span className="font-label text-label-md text-on-surface">
                    Uang diterima
                  </span>
                  <NumericField
                    label=""
                    value={cash}
                    onChange={setCash}
                    currency
                    min={0}
                    parse={parseCurrency}
                    format={formatCurrency}
                    placeholder="0"
                    aria-label="Uang diterima"
                  />
                </label>
              )}
              {method === "QRIS" && (
                <div className="rounded border border-border-outline-variant bg-surface p-gutter-md flex flex-col gap-gutter-xs">
                  <span className="font-label text-label-md text-on-surface-variant">
                    QRIS otomatis
                  </span>
                  <span className="font-label text-title-md text-on-surface tabular-nums">
                    {formatCurrency(total)}
                  </span>
                  <span className="font-body text-body-sm text-on-surface-variant">
                    Tidak ada input nominal manual; konfirmasi melalui merchant
                    wajib.
                  </span>
                </div>
              )}
              {method === "Kombinasi" && (
                <div className="grid grid-cols-1 gap-gutter-sm">
                  <label className="flex flex-col gap-gutter-xs">
                    <span className="font-label text-label-md text-on-surface">
                      Nominal QRIS (0 &lt; total)
                    </span>
                    <NumericField
                      label=""
                      value={qris}
                      onChange={setQris}
                      currency
                      min={0}
                      parse={parseCurrency}
                      format={formatCurrency}
                      placeholder="0"
                      aria-label="Nominal QRIS kombinasi"
                    />
                  </label>
                  <label className="flex flex-col gap-gutter-xs">
                    <span className="font-label text-label-md text-on-surface">
                      Uang tunai (0 &lt; total)
                    </span>
                    <NumericField
                      label=""
                      value={cash}
                      onChange={setCash}
                      currency
                      min={0}
                      parse={parseCurrency}
                      format={formatCurrency}
                      placeholder="0"
                      aria-label="Uang tunai kombinasi"
                    />
                  </label>
                </div>
              )}

              <label className="flex items-center gap-gutter-sm">
                <input
                  type="checkbox"
                  checked={confirmed}
                  onChange={(event) => setConfirmed(event.target.checked)}
                  className="h-5 w-5"
                />
                <span className="font-body text-body-sm text-on-surface">
                  {method === "Tunai"
                    ? "Pembayaran tunai sudah diterima"
                    : "Konfirmasi QRIS melalui merchant"}
                </span>
              </label>

              <div className="flex items-center justify-between border-t border-border-outline-variant pt-gutter-md">
                <span className="font-label text-label-md text-on-surface-variant">
                  Kembalian
                </span>
                <span className="font-label text-label-lg text-on-surface tabular-nums">
                  {changeDue >= 0 ? formatCurrency(changeDue) : "Kurang"}
                </span>
              </div>
              {method === "Tunai" && cash !== null && cash < total && (
                <p className="font-body text-body-sm text-error">
                  Uang diterima kurang dari total.
                </p>
              )}
              {method === "Kombinasi" && qris !== null && qris >= total && (
                <p className="font-body text-body-sm text-error">
                  QRIS harus kurang dari total.
                </p>
              )}
              {method === "Kombinasi" &&
                cash !== null &&
                qris !== null &&
                cash + qris < total && (
                  <p className="font-body text-body-sm text-error">
                    Total pembayaran kurang dari total tagihan.
                  </p>
                )}

              <Button
                type="button"
                variant="primary"
                disabled={!canPay || submitting || hasPending}
                onClick={() => void submitNew()}
                className="w-full"
              >
                {submitting
                  ? "Mengirim..."
                  : hasPending
                    ? "Selesaikan pending dulu"
                    : "Bayar & simpan"}
              </Button>
            </div>
          </aside>
        </div>
      </main>

      <Modal
        isOpen={receipt !== null}
        onClose={closeReceipt}
        title="Struk Digital"
      >
        {receipt && (
          <div className="flex flex-col gap-gutter-md">
            <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
              <span className="font-label text-label-md text-on-surface">
                Transaksi {receipt.id}
              </span>
              <StatusBadge variant="success">{receipt.status}</StatusBadge>
            </div>
            <div className="flex flex-col gap-gutter-xs">
              {receipt.items.map((item) => (
                <div
                  key={item.catalog_id}
                  className="flex items-center justify-between gap-gutter-sm"
                >
                  <span className="font-body text-body-md text-on-surface">
                    {item.name} × {item.quantity}
                  </span>
                  <span className="font-label text-label-md text-on-surface tabular-nums">
                    {formatCurrency(item.subtotal)}
                  </span>
                </div>
              ))}
            </div>
            <div className="border-t border-border-outline-variant pt-gutter-md flex flex-col gap-gutter-xs">
              <div className="flex items-center justify-between">
                <span className="font-body text-body-md text-on-surface-variant">
                  Subtotal
                </span>
                <span className="font-label text-label-md text-on-surface tabular-nums">
                  {formatCurrency(receipt.subtotal)}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="font-body text-body-md text-on-surface-variant">
                  Total
                </span>
                <span className="font-label text-title-md text-on-surface tabular-nums">
                  {formatCurrency(receipt.total)}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="font-body text-body-md text-on-surface-variant">
                  Tunai
                </span>
                <span className="font-label text-label-md text-on-surface tabular-nums">
                  {formatCurrency(receipt.cash_amount)}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="font-body text-body-md text-on-surface-variant">
                  QRIS
                </span>
                <span className="font-label text-label-md text-on-surface tabular-nums">
                  {formatCurrency(receipt.qr_amount)}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="font-body text-body-md text-on-surface-variant">
                  Kembalian
                </span>
                <span className="font-label text-label-md text-on-surface tabular-nums">
                  {formatCurrency(receipt.change_due)}
                </span>
              </div>
            </div>
            <p className="font-body text-body-sm text-on-surface-variant">
              Struk digital dari server. Tidak ada printer fisik dalam cakupan
              F4.
            </p>
          </div>
        )}
      </Modal>
    </div>
  );
}

function canPayDepends(
  kind: ShiftKind,
  shift: ActiveShift | null,
  itemCount: number,
  total: number,
  method: SalePaymentMethod,
  cash: number | null,
  qris: number | null,
  confirmed: boolean,
  qrisAmount: number,
): boolean {
  if (kind !== "own" || !shift || itemCount === 0 || total <= 0) return false;
  if (method === "Tunai") return cash !== null && (cash ?? 0) >= total;
  if (method === "QRIS") return confirmed && qrisAmount === total;
  return (
    cash !== null &&
    qris !== null &&
    (cash ?? 0) > 0 &&
    (qris ?? 0) > 0 &&
    (qris ?? 0) < total &&
    (cash ?? 0) + (qris ?? 0) >= total &&
    confirmed
  );
}
