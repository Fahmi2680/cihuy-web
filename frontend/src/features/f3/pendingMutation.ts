// R03: kunci hasil mutasi yang belum pasti, terikat pemilik dan payload asli.
// Penyimpanan hanya di sessionStorage tab ini. Tidak ada cookie/token/CSRF yang disimpan.
import { isApiError } from '@/api/client'
import { getAuthState } from '@/auth/store'

export type PendingMutationKind = 'open-shift' | 'delivery' | 'close-shift' | 'catalog'

export interface PendingMutation<T = Record<string, unknown>> {
  kind: PendingMutationKind
  owner: string
  payload: Readonly<T>
  createdAt: number
  storageFailed?: boolean
}

const STORAGE_PREFIX = 'cihuy.f3.pending-mutation.v1'

export function getPendingStorageKey(owner: string, kind: PendingMutationKind): string {
  return `${STORAGE_PREFIX}:${encodeURIComponent(owner)}:${kind}`
}

/** Identitas pemilik berasal dari sesi terverifikasi di memori; nilainya bukan kredensial. */
export function currentPendingOwner(): string | null {
  const user = getAuthState().user.trim()
  return user ? user : null
}

function deepFreeze<T>(value: T): T {
  if (value && typeof value === 'object') {
    for (const child of Object.values(value)) deepFreeze(child)
    Object.freeze(value)
  }
  return value
}

/** Salin lalu bekukan payload secara mendalam agar isian berikutnya tidak mengubah operasi asli. */
export function freezeExactPayload<T>(payload: T): Readonly<T> {
  return deepFreeze(JSON.parse(JSON.stringify(payload)) as T)
}

function storage(): Storage | null {
  try {
    return window.sessionStorage
  } catch {
    return null
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

export function readPendingMutation<T = Record<string, unknown>>(
  owner: string,
  kind: PendingMutationKind,
): PendingMutation<T> | null {
  const store = storage()
  if (!store || !owner) return null
  try {
    const raw = store.getItem(getPendingStorageKey(owner, kind))
    if (!raw) return null
    const parsed: unknown = JSON.parse(raw)
    if (!isRecord(parsed) || parsed.kind !== kind || parsed.owner !== owner || !isRecord(parsed.payload) || typeof parsed.createdAt !== 'number') {
      return null
    }
    return {
      kind,
      owner,
      payload: freezeExactPayload(parsed.payload as T),
      createdAt: parsed.createdAt,
    }
  } catch {
    return null
  }
}

export function writePendingMutation<T>(owner: string, mutation: Omit<PendingMutation<T>, 'createdAt'> & { createdAt?: number }): PendingMutation<T> {
  const record: PendingMutation<T> = {
    kind: mutation.kind,
    owner,
    payload: freezeExactPayload(mutation.payload),
    createdAt: mutation.createdAt ?? Date.now(),
  }
  const store = storage()
  if (!store) {
    record.storageFailed = true
    return record
  }
  try {
    store.setItem(getPendingStorageKey(owner, record.kind), JSON.stringify(record))
  } catch {
    record.storageFailed = true
  }
  return record
}

export function clearPendingMutation(owner: string, kind: PendingMutationKind): void {
  const store = storage()
  if (!store || !owner) return
  try { store.removeItem(getPendingStorageKey(owner, kind)) } catch { /* abaikan storage yang tidak tersedia */ }
}

export function isSafeIntegerValue(value: unknown): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value)
}

/**
 * HTTP 4xx definitif (kecuali 429) membuktikan mutasi tidak diterapkan.
 * Jaringan, 5xx, 429, dan respons sukses malformed tetap tidak pasti: jangan kirim ulang.
 */
export function classifyMutationOutcome(error: unknown): 'definitive' | 'uncertain' {
  if (isApiError(error) && error.status >= 400 && error.status < 500 && error.status !== 429) {
    return 'definitive'
  }
  return 'uncertain'
}

export function mutationErrorMessage(error: unknown, fallback: string): string {
  if (isApiError(error)) return error.message || fallback
  return error instanceof Error && error.message ? error.message : fallback
}

export type DeliveryMutationOutcome = 'definitive' | 'conflict' | 'uncertain'

/**
 * Klasifikasi khusus delivery. 409 adalah konflik, bukan bukti tidak ada
 * side effect: pemilik dapat menentukan hasil lewat status operasi asli.
 * Hanya 400/422 definitif yang boleh dibaca sebagai penolakan tanpa aplikasi.
 */
export function classifyDeliveryMutationOutcome(error: unknown): DeliveryMutationOutcome {
  if (!isApiError(error)) return 'uncertain'
  if (error.status === 409) return 'conflict'
  if (error.status === 401 || error.status === 403 || error.status === 429 || error.status >= 500) {
    return 'uncertain'
  }
  if (error.status >= 400 && error.status < 500) return 'definitive'
  return 'uncertain'
}
