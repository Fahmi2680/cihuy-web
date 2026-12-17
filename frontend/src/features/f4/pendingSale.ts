// IndexedDB pending sale journal (F4-P3). Survives reload/restart; stores only
// the original sale request + server fingerprint, never cookies/tokens/CSRF.
import type { SalePaymentMethod, SaleRequest } from '@/types/index'

export interface PendingSaleSummaryItem {
  catalog_id: number
  name: string
  unit: string
  unit_price: number
  quantity: number
  subtotal: number
}

export interface PendingSaleSummary {
  items: PendingSaleSummaryItem[]
  subtotal: number
  total: number
  payment_method: SalePaymentMethod
  cash_amount: number
  qr_amount: number
  received: number
  change_due: number
  shift: number
  seller: string
}

export interface PendingSaleRecord {
  key: string
  fingerprint: string
  owner: string
  payload: SaleRequest
  createdAt: number
  /** Display snapshot captured before the request; optional for legacy records. */
  summary?: PendingSaleSummary
}

const DB_NAME = 'cihuy-pos'
const DB_VERSION = 1
const STORE = 'pending-sales'

let dbPromise: Promise<IDBDatabase> | null = null

function openDatabase(): Promise<IDBDatabase> {
  if (dbPromise) return dbPromise
  dbPromise = new Promise((resolve, reject) => {
    if (typeof indexedDB === 'undefined') {
      reject(new Error('IndexedDB tidak tersedia.'))
      return
    }
    const request = indexedDB.open(DB_NAME, DB_VERSION)
    request.onupgradeneeded = () => {
      const db = request.result
      if (!db.objectStoreNames.contains(STORE)) {
        const store = db.createObjectStore(STORE, { keyPath: 'key' })
        store.createIndex('owner', 'owner', { unique: false })
        store.createIndex('createdAt', 'createdAt', { unique: false })
      }
    }
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error ?? new Error('Gagal membuka IndexedDB.'))
    request.onblocked = () => reject(new Error('IndexedDB diblokir tab lain.'))
  })
  return dbPromise
}

function done(request: IDBRequest<unknown>): Promise<unknown> {
  return new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error ?? new Error('Operasi IndexedDB gagal.'))
  })
}

function transactionDone(transaction: IDBTransaction): Promise<void> {
  return new Promise((resolve, reject) => {
    transaction.oncomplete = () => resolve()
    transaction.onerror = () => reject(transaction.error ?? new Error('Transaksi IndexedDB gagal.'))
    transaction.onabort = () => reject(transaction.error ?? new Error('Transaksi IndexedDB dibatalkan.'))
  })
}

export async function savePendingSale(record: PendingSaleRecord): Promise<void> {
  const db = await openDatabase()
  const transaction = db.transaction(STORE, 'readwrite')
  try {
    const store = transaction.objectStore(STORE)
    store.put({ ...record, payload: structuredClone(record.payload) })
    await transactionDone(transaction)
  } catch (error) {
    try { transaction.abort() } catch { /* already finished */ }
    throw error
  } finally {
    /* Koneksi dibawa aplikasi; membuka ulang pada setiap pemanggilan. */
  }
}

export async function listPendingSales(owner: string): Promise<PendingSaleRecord[]> {
  const db = await openDatabase()
  const transaction = db.transaction(STORE, 'readonly')
  try {
    const store = transaction.objectStore(STORE)
    const index = store.index('owner')
    const request = index.getAll(IDBKeyRange.only(owner))
    const rows = (await done(request)) as PendingSaleRecord[]
    await transactionDone(transaction)
    return rows.sort((a, b) => b.createdAt - a.createdAt)
  } finally {
    /* Koneksi dibawa aplikasi; membuka ulang pada setiap pemanggilan. */
  }
}

export async function getPendingSale(key: string): Promise<PendingSaleRecord | null> {
  const db = await openDatabase()
  const transaction = db.transaction(STORE, 'readonly')
  try {
    const request = transaction.objectStore(STORE).get(key)
    const row = (await done(request)) as PendingSaleRecord | undefined
    await transactionDone(transaction)
    return row ?? null
  } finally {
    /* Koneksi dibawa aplikasi; membuka ulang pada setiap pemanggilan. */
  }
}

export async function deletePendingSale(key: string): Promise<void> {
  const db = await openDatabase()
  const transaction = db.transaction(STORE, 'readwrite')
  try {
    transaction.objectStore(STORE).delete(key)
    await transactionDone(transaction)
  } finally {
    /* Koneksi dibawa aplikasi; membuka ulang pada setiap pemanggilan. */
  }
}