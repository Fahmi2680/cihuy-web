/** Bahasa Indonesia yang akurat untuk tipe mutasi stok yang didukung skema. */
export const STOCK_MOVEMENT_LABELS: Record<string, string> = {
  awal: 'Stok awal',
  masuk: 'Masuk',
  keluar: 'Keluar',
  penyesuaian: 'Penyesuaian',
}

export function stockMovementLabel(type: string | null | undefined): string {
  if (!type) return 'Tidak diketahui'
  return STOCK_MOVEMENT_LABELS[type] ?? 'Tidak diketahui'
}

export function stockMovementVariant(type: string | null | undefined): 'success' | 'warning' | 'neutral' {
  if (type === 'masuk') return 'success'
  if (type === 'awal' || type === 'penyesuaian') return 'warning'
  return 'neutral'
}
