/**
 * Peta label manusiawi untuk enum `stock_mode` di backend.
 *
 * Nilai enum TIDAK BERUBAH: form dan API tetap mengirim `independent`,
 * `shared_pool`, atau `untracked` apa adanya. Label ini hanya untuk tampilan.
 */
export const STOCK_MODE_LABELS: Record<string, string> = {
  independent: "Stok Mandiri",
  shared_pool: "Stok Gabungan",
  untracked: "Stok Tidak Dikelola",
};

export function stockModeLabel(mode: string | null | undefined): string {
  if (!mode) return "—";
  return STOCK_MODE_LABELS[mode] ?? "Stok Tidak Dikenal";
}
