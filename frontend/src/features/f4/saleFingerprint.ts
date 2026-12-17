// Server-side sale fingerprint for POS recovery.
// The key is intentionally excluded; the fingerprint covers shift, operator,
// aggregated items, payment method/amounts, confirmation and QRIS proof ref.
export interface SaleFingerprintInput {
  key: string
  shift: number
  items: Array<{ catalog_id: number; qty: number }>
  payment_method: 'Tunai' | 'QRIS' | 'Kombinasi'
  cash_amount: number
  qr_amount: number
  received: number
  confirmed: boolean
  qr_photo_ref?: string | null
}

function canonical(value: unknown): string {
  if (Array.isArray(value)) return `[${value.map(canonical).join(',')}]`
  if (value && typeof value === 'object') {
    const entries = Object.entries(value as Record<string, unknown>)
      .filter(([, child]) => child !== undefined)
      .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))
    return `{${entries.map(([key, child]) => `${JSON.stringify(key)}:${canonical(child)}`).join(',')}}`
  }
  return JSON.stringify(value)
}

export async function computeSaleFingerprint(
  payload: SaleFingerprintInput,
  seller: string,
): Promise<string> {
  const subtle = globalThis.crypto?.subtle
  if (!subtle) throw new Error('Web Crypto SHA-256 tidak tersedia.')
  const items = [...payload.items]
    .map((item) => ({ catalog_id: item.catalog_id, qty: item.qty }))
    .sort((a, b) => a.catalog_id - b.catalog_id)
  const data = {
    v: 'f4sale-v1',
    branch_id: 'PLAJU',
    shift: payload.shift,
    seller,
    items,
    payment_method: payload.payment_method,
    cash_amount: payload.cash_amount,
    qr_amount: payload.qr_amount,
    received: payload.received,
    confirmed: payload.confirmed,
    qr_photo_ref: payload.qr_photo_ref || null,
  }
  const digest = await subtle.digest('SHA-256', new TextEncoder().encode(canonical(data)))
  return Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, '0')).join('')
}