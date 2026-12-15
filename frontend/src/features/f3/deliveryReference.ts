// F3-ENH-01: draf alokasi nomor kiriman per operator + shift.
// Operation ID stabil disimpan sebelum meminta alokasi ke server, sehingga
// reload/render ulang meminta kembali referensi yang sama (server idempoten
// per operation_id) dan tidak mengonsumsi nomor baru. Bukan kredensial/token.
export interface DeliveryAllocationDraft {
  operationId: string
  ref?: string
  businessDate?: string
}

const PREFIX = 'cihuy.f3.delivery-allocation.v1'
const OPERATION_ID_RE = /^[A-Za-z0-9][A-Za-z0-9._-]{7,63}$/

export function getDeliveryAllocationKey(owner: string, shiftId: number): string {
  return `${PREFIX}:${encodeURIComponent(owner)}:${shiftId}`
}

function storage(): Storage | null {
  try {
    return window.sessionStorage
  } catch {
    return null
  }
}

function randomOperationId(): string {
  const cryptoObj = (globalThis as { crypto?: Crypto }).crypto
  if (cryptoObj && typeof cryptoObj.randomUUID === 'function') return cryptoObj.randomUUID()
  if (cryptoObj && typeof cryptoObj.getRandomValues === 'function') {
    const bytes = new Uint8Array(16)
    cryptoObj.getRandomValues(bytes)
    return `op-${[...bytes].map((b) => b.toString(16).padStart(2, '0')).join('')}`
  }
  return `op-${Math.random().toString(36).slice(2)}${Math.random().toString(36).slice(2)}`
}

export function readDeliveryAllocationDraft(owner: string, shiftId: number): DeliveryAllocationDraft | null {
  const store = storage()
  if (!store || !owner || !Number.isSafeInteger(shiftId)) return null
  try {
    const raw = store.getItem(getDeliveryAllocationKey(owner, shiftId))
    if (!raw) return null
    const parsed: unknown = JSON.parse(raw)
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return null
    const record = parsed as Record<string, unknown>
    if (typeof record.operationId !== 'string' || !OPERATION_ID_RE.test(record.operationId)) return null
    return {
      operationId: record.operationId,
      ref: typeof record.ref === 'string' ? record.ref : undefined,
      businessDate: typeof record.businessDate === 'string' ? record.businessDate : undefined,
    }
  } catch {
    return null
  }
}

/**
 * Kembalikan operation_id yang sudah tersimpan untuk owner+shift ini, atau buat
 * dan simpan yang baru. Bila penyimpanan gagal, operationId null dan pemanggil
 * wajib memblokir alokasi/pengiriman (fail-closed, sama seperti pending mutation).
 */
export function ensureDeliveryAllocationDraft(
  owner: string,
  shiftId: number,
  createId: () => string = randomOperationId,
): { operationId: string | null; storageFailed: boolean; existing: boolean } {
  const existing = readDeliveryAllocationDraft(owner, shiftId)
  if (existing) return { operationId: existing.operationId, storageFailed: false, existing: true }
  const store = storage()
  if (!store || !owner || !Number.isSafeInteger(shiftId)) return { operationId: null, storageFailed: true, existing: false }
  const operationId = createId()
  if (!OPERATION_ID_RE.test(operationId)) return { operationId: null, storageFailed: true, existing: false }
  try {
    store.setItem(getDeliveryAllocationKey(owner, shiftId), JSON.stringify({ operationId }))
  } catch {
    return { operationId: null, storageFailed: true, existing: false }
  }
  return { operationId, storageFailed: false, existing: false }
}

export function saveDeliveryAllocationRef(
  owner: string,
  shiftId: number,
  operationId: string,
  ref: string,
  businessDate: string,
): void {
  const store = storage()
  if (!store || !owner) return
  try {
    store.setItem(getDeliveryAllocationKey(owner, shiftId), JSON.stringify({ operationId, ref, businessDate }))
  } catch { /* cache tampilan saja; server tetap sumber kebenaran */ }
}

export function clearDeliveryAllocationDraft(owner: string, shiftId: number): void {
  const store = storage()
  if (!store || !owner) return
  try { store.removeItem(getDeliveryAllocationKey(owner, shiftId)) } catch { /* abaikan storage yang tidak tersedia */ }
}
