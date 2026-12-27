// F5-04: owner correction, return/refund, and stock adjustment (list + create).
import { useCallback, useEffect, useMemo, useState } from 'react'
import { useOutletContext } from 'react-router-dom'
import {
  listCorrections,
  createCorrection,
  type Correction,
  type CorrectionRequest,
} from '@/features/f3/api'
import {
  getTransactionDetail,
  type TransactionDetailResponse,
} from '@/api/client'
import {
  Button,
  Alert,
  LoadingSkeleton,
  EmptyState,
  StatusBadge,
  TextInput,
  Modal,
} from '@/components/ui'
import { Header } from '@/components/layout/Header'
import { formatCurrency } from '@/types'

const errorMessage = (error: unknown): string => {
  if (error && typeof error === 'object' && 'message' in error) {
    const message = (error as { message?: unknown }).message
    if (typeof message === 'string' && message) return message
  }
  return 'Permintaan gagal. Coba kembali.'
}

// catalog_id 0 is a valid legacy product ID. Reject empty/whitespace,
// negative, fractional, nonnumeric, and unsafe values without coercing empty
// input to 0 via Number('').
const parseCatalogId = (value: string): number | null => {
  const text = value.trim()
  if (!/^\d+$/.test(text)) return null
  const parsed = Number(text)
  return Number.isSafeInteger(parsed) ? parsed : null
}

type DraftItem = {
  catalog_id: string
  qty: string
  refund_method: 'Tunai' | 'Penyesuaian stok'
  refund_amount: string
}

const newItem = (): DraftItem => ({
  catalog_id: '',
  qty: '',
  refund_method: 'Tunai',
  refund_amount: '',
})

const newOperationId = (): string => {
  const random =
    typeof crypto !== 'undefined' && 'randomUUID' in crypto
      ? crypto.randomUUID()
      : `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`
  return `op-${random}`
}

const ACTION_LABELS: Record<string, string> = {
  batal: 'Batal transaksi',
  retur: 'Retur parsial',
  penyesuaian: 'Penyesuaian stok',
}

const shortenId = (value: string, head = 8, tail = 4): string => {
  if (!value || value.length <= 12) return value
  return `${value.slice(0, head)}…${value.slice(-tail)}`
}

const formatWib = (value: string | null | undefined): string => {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  const parts = new Intl.DateTimeFormat('id-ID', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    timeZone: 'Asia/Jakarta',
    hourCycle: 'h23',
  }).formatToParts(date)
  const part = (type: string) => parts.find((entry) => entry.type === type)?.value ?? ''
  return `${part('day')} ${part('month').replace(/\.$/, '')} ${part('year')}, ${part('hour')}.${part('minute')}`
}

const itemName = (item: { catalog_id: number; catalog_name?: string | null }): string =>
  item.catalog_name || `Produk #${item.catalog_id}`

const splitItems = (items: Correction['items']) => ({
  refund: items.filter((item) => item.refund_method !== 'Penyesuaian stok'),
  adjustment: items.filter((item) => item.refund_method === 'Penyesuaian stok'),
})

type ReferenceType = 'sale' | 'stock_movement'
type CorrectionAction = 'batal' | 'retur' | 'penyesuaian'

type RemainingSaleItem = {
  catalog_id: number
  name: string
  quantity: number
  returned_qty: number
  remaining_qty: number
  historical_price: number
  subtotal: number
}

export function OwnerCorrectionsPage() {
  const context = useOutletContext<{ toggleDrawer: () => void }>()
  const toggleDrawer = context?.toggleDrawer ?? (() => {})
  const [corrections, setCorrections] = useState<Correction[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [actionError, setActionError] = useState<string | null>(null)
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(20)
  const [total, setTotal] = useState(0)
  const [search, setSearch] = useState('')
  const [actionFilter, setActionFilter] = useState('')
  const [saleDetail, setSaleDetail] = useState<TransactionDetailResponse | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState<string | null>(null)
  const [detailRow, setDetailRow] = useState<Correction | null>(null)

  const [referenceType, setReferenceType] = useState<ReferenceType>('sale')
  const [operationId, setOperationId] = useState<string>(newOperationId)
  const [reason, setReason] = useState('')
  const [act, setAct] = useState<CorrectionAction>('retur')
  const [saleId, setSaleId] = useState('')
  const [refundMethod, setRefundMethod] = useState<
    'Tunai' | 'Penyesuaian stok'
  >('Tunai')
  const [items, setItems] = useState<
    Array<{
      catalog_id: string
      qty: string
      refund_method: 'Tunai' | 'Penyesuaian stok'
      refund_amount: string
    }>
  >([newItem()])
  const [direction, setDirection] = useState<'masuk' | 'keluar'>('masuk')
  const [qtyKembali, setQtyKembali] = useState('1')

  const totalPages = Math.max(1, Math.ceil(total / pageSize))
  const currentPage = Math.min(page, totalPages)
  const detailRefundItems = detailRow ? splitItems(detailRow.items).refund : []
  const detailAdjustmentItems = detailRow ? splitItems(detailRow.items).adjustment : []
  const detailMovementIds = Array.from(
    new Set(
      (detailRow?.items ?? [])
        .map((item) => item.stock_movement_id)
        .filter((id): id is number => id !== null),
    ),
  )

  const load = useCallback(async (targetPage = page, targetSize = pageSize, query = search, filter = actionFilter) => {
    setLoading(true)
    try {
      const data = await listCorrections({
        limit: targetSize,
        offset: (targetPage - 1) * targetSize,
        q: query || undefined,
        act: filter || undefined,
      })
      if (!data) throw new Error('Gagal memuat daftar koreksi.')
      setCorrections(data.corrections)
      setTotal(typeof data.total === 'number' ? data.total : data.corrections.length)
      const lastPage = Math.max(1, Math.ceil((typeof data.total === 'number' ? data.total : data.corrections.length) / targetSize))
      if (targetPage > lastPage) setPage(lastPage)
      setError(null)
    } catch {
      setError('Gagal memuat daftar koreksi.')
    } finally {
      setLoading(false)
    }
  }, [page, pageSize, search, actionFilter])

  useEffect(() => {
    void load()
  }, [load])

  const remainingItems = useMemo<RemainingSaleItem[]>(() => {
    if (!saleDetail) return []
    const returned = new Map<number, number>()
    for (const correction of saleDetail.corrections ?? []) {
      for (const item of correction.items ?? []) {
        returned.set(
          item.catalog_id,
          (returned.get(item.catalog_id) ?? 0) + item.qty,
        )
      }
    }
    return (saleDetail.items ?? []).map((item) => {
      const returnedQty = returned.get(item.catalog_id) ?? 0
      return {
        catalog_id: item.catalog_id,
        name: item.historical_name || `Produk #${item.catalog_id}`,
        quantity: item.quantity,
        returned_qty: returnedQty,
        remaining_qty: Math.max(0, item.quantity - returnedQty),
        historical_price: item.historical_price,
        subtotal: item.subtotal,
      }
    })
  }, [saleDetail])

  useEffect(() => {
    if (referenceType !== 'sale') {
      setSaleDetail(null)
      setDetailLoading(false)
      setDetailError(null)
      return
    }
    const id = saleId.trim()
    if (!id) {
      setSaleDetail(null)
      setDetailLoading(false)
      setDetailError(null)
      return
    }
    let cancelled = false
    setDetailLoading(true)
    setDetailError(null)
    const timer = window.setTimeout(() => {
      void (async () => {
        try {
          const data = await getTransactionDetail(id)
          if (cancelled) return
          if (!data || data.ok !== true) throw new Error('Detail transaksi tidak lengkap.')
          setSaleDetail(data)
        } catch {
          if (!cancelled) {
            setSaleDetail(null)
            setDetailError('Transaksi tidak ditemukan atau gagal dimuat.')
          }
        } finally {
          if (!cancelled) setDetailLoading(false)
        }
      })()
    }, 250)
    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [saleId, referenceType])

  useEffect(() => {
    if (referenceType !== 'sale' || act !== 'retur' || !saleDetail) return
    const available = remainingItems.filter((item) => item.remaining_qty > 0)
    setItems((current) => {
      if (available.length === 0) return current
      if (current.length === 1 && !current[0].catalog_id) {
        const first = available[0]
        return [{ ...current[0], catalog_id: String(first.catalog_id), qty: '1' }]
      }
      return current.map((row) => {
        const selected = available.find(
          (item) => String(item.catalog_id) === row.catalog_id,
        )
        if (!selected) {
          if (!row.catalog_id) return row
          return { ...row, catalog_id: '', qty: '' }
        }
        const qty = Number(row.qty)
        if (!Number.isInteger(qty) || qty < 1 || qty > selected.remaining_qty) {
          return {
            ...row,
            qty: String(
              Math.min(
                Math.max(1, Number.isFinite(qty) ? qty : 1),
                selected.remaining_qty,
              ),
            ),
          }
        }
        return row
      })
    })
  }, [saleDetail, remainingItems, act, referenceType])

  const cancelRemaining = useMemo(
    () => remainingItems.filter((item) => item.remaining_qty > 0),
    [remainingItems],
  )
  const cancelEstimatedRefund = useMemo(
    () =>
      refundMethod === 'Tunai'
        ? cancelRemaining.reduce(
            (sum, item) => sum + item.historical_price * item.remaining_qty,
            0,
          )
        : 0,
    [cancelRemaining, refundMethod],
  )
  const selectedReturRefund = useMemo(
    () =>
      items.reduce((sum, row) => {
        if (!row.catalog_id) return sum
        const item = remainingItems.find(
          (candidate) => String(candidate.catalog_id) === row.catalog_id,
        )
        const qty = Number(row.qty)
        if (!item || !Number.isInteger(qty) || qty <= 0) return sum
        if (row.refund_method !== 'Tunai') return sum
        if (row.refund_amount !== '') {
          const amount = Number(row.refund_amount)
          return sum + (Number.isInteger(amount) && amount > 0 ? amount : 0)
        }
        return sum + item.historical_price * qty
      }, 0),
    [items, remainingItems],
  )

  const updateItem = (
    index: number,
    patch: Partial<(typeof items)[number]>,
  ) => {
    setItems((current) =>
      current.map((row, i) => (i === index ? { ...row, ...patch } : row)),
    )
  }

  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setActionError(null)
    if (!reason.trim()) {
      setActionError('Alasan koreksi wajib diisi.')
      return
    }
    if (!operationId.trim()) {
      setActionError('operation_id wajib diisi.')
      return
    }
    if (referenceType === 'sale') {
      if (!saleId.trim()) {
        setActionError('ID transaksi penjualan wajib diisi.')
        return
      }
      if (act === 'penyesuaian') {
        setActionError(
          'Untuk transaksi penjualan, act_koreksi harus batal atau retur.',
        )
        return
      }
      if (act === 'batal') {
        if (detailLoading) {
          setActionError('Detail transaksi masih dimuat. Tunggu sebentar.')
          return
        }
        if (!saleDetail || String(saleDetail.sale?.id ?? '') !== saleId.trim()) {
          setActionError('Detail transaksi belum tersedia. Periksa ID transaksi.')
          return
        }
        if (String(saleDetail.sale?.status ?? '') === 'batal') {
          setActionError('Transaksi sudah batal; tidak dapat dibatalkan lagi.')
          return
        }
        if (cancelRemaining.length === 0) {
          setActionError(
            'Semua produk transaksi sudah diretur; tidak ada sisa untuk dibatalkan.',
          )
          return
        }
        const body: CorrectionRequest = {
          action: 'add',
          operation_id: operationId.trim(),
          reference_type: 'sale',
          reference_id: saleId.trim(),
          reason: reason.trim(),
          act_koreksi: 'batal',
          refund_method: refundMethod,
          refund_confirmed: true,
        }
        try {
          setSubmitting(true)
          const result = await createCorrection(body)
          if (!result) throw new Error('Permintaan gagal.')
          if (result.duplicate) {
            setNotice(
              'Koreksi dengan operation_id ini sudah ada; tidak ada mutasi baru.',
            )
          } else {
            setNotice(
              'Koreksi berhasil disimpan; stok/refund diperbarui sesuai aturan.',
            )
          }
          setReason('')
          setSaleId('')
          setSaleDetail(null)
          setItems([newItem()])
          setAct('retur')
          setOperationId(newOperationId())
          await load()
        } catch (caught) {
          setActionError(errorMessage(caught))
        } finally {
          setSubmitting(false)
        }
        return
      }
      if (items.length === 0) {
        setActionError('Tambahkan minimal satu item.')
        return
      }
      if (!saleDetail) {
        setActionError('Detail transaksi belum tersedia. Periksa ID transaksi.')
        return
      }
      const catalogIds = items.map((row) => parseCatalogId(row.catalog_id))
      if (catalogIds.some((id) => id === null)) {
        setActionError('Pilih produk dari daftar item transaksi.')
        return
      }
      const parsed = items.map((row, index) => ({
        catalog_id: catalogIds[index] as number,
        qty: Number(row.qty),
        refund_method: row.refund_method,
        refund_amount:
          row.refund_amount === '' ? undefined : Number(row.refund_amount),
      }))
      if (parsed.some((row) => !Number.isInteger(row.qty) || row.qty <= 0)) {
        setActionError('Quantity retur harus bilangan bulat positif.')
        return
      }
      for (const row of parsed) {
        const available = remainingItems.find(
          (item) => item.catalog_id === row.catalog_id,
        )
        if (!available || available.remaining_qty <= 0) {
          setActionError('Produk tidak memiliki sisa yang dapat diretur.')
          return
        }
        if (row.qty > available.remaining_qty) {
          setActionError(
            `Jumlah retur melebihi sisa produk ${available.name} (${available.remaining_qty}).`,
          )
          return
        }
      }
      if (
        parsed.some(
          (row) =>
            row.refund_amount !== undefined &&
            (!Number.isInteger(row.refund_amount) || row.refund_amount < 0),
        )
      ) {
        setActionError('Nominal refund harus bilangan bulat tidak negatif.')
        return
      }
      const body: CorrectionRequest = {
        action: 'add',
        operation_id: operationId.trim(),
        reference_type: 'sale',
        reference_id: saleId.trim(),
        reason: reason.trim(),
        act_koreksi: 'retur',
        refund_method: refundMethod,
        items: parsed,
      }
      try {
        setSubmitting(true)
        const result = await createCorrection(body)
        if (!result) throw new Error('Permintaan gagal.')
        if (result.duplicate) {
          setNotice(
            'Koreksi dengan operation_id ini sudah ada; tidak ada mutasi baru.',
          )
        } else {
          setNotice(
            'Koreksi berhasil disimpan; stok/refund diperbarui sesuai aturan.',
          )
        }
        setReason('')
        setSaleId('')
        setSaleDetail(null)
        setItems([newItem()])
        setAct('retur')
        setOperationId(newOperationId())
        await load()
      } catch (caught) {
        setActionError(errorMessage(caught))
      } finally {
        setSubmitting(false)
      }
      return
    }

    // stock_movement adjustment
    if (act !== 'penyesuaian') {
      setActionError('Untuk mutasi stok, act_koreksi harus penyesuaian.')
      return
    }
    if (!saleId.trim()) {
      setActionError('ID mutasi stok wajib diisi.')
      return
    }
    const qty = Number(qtyKembali)
    if (!Number.isInteger(qty) || qty <= 0) {
      setActionError('Quantity penyesuaian harus bilangan bulat positif.')
      return
    }
    try {
      setSubmitting(true)
      const result = await createCorrection({
        action: 'add',
        operation_id: operationId.trim(),
        reference_type: 'stock_movement',
        reference_id: saleId.trim(),
        reason: reason.trim(),
        act_koreksi: 'penyesuaian',
        direction,
        qty_kembali: qty,
      })
      if (!result) throw new Error('Permintaan gagal.')
      if (result.duplicate) {
        setNotice(
          'Koreksi dengan operation_id ini sudah ada; tidak ada mutasi baru.',
        )
      } else {
        setNotice('Penyesuaian stok berhasil disimpan.')
      }
      setReason('')
      setSaleId('')
      setQtyKembali('1')
      setOperationId(newOperationId())
      await load()
    } catch (caught) {
      setActionError(errorMessage(caught))
    } finally {
      setSubmitting(false)
    }
  }

  if (loading) return <LoadingSkeleton rows={8} />

  return (
    <div>
      <Header title="Koreksi, Retur & Refund" onMenuToggle={toggleDrawer} />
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
        {actionError && (
          <Alert title="Tindakan gagal" variant="error" message={actionError} />
        )}

        <section className="flex flex-col gap-gutter-sm">
          <div className="flex items-center gap-gutter-sm">
            <h2 className="font-title text-title-lg">Buat koreksi</h2>
            <span className="font-body text-body-sm text-on-surface-variant">
              Owner-only
            </span>
          </div>
          <form
            onSubmit={submit}
            className="flex flex-col gap-gutter-md rounded-lg border border-border-outline-variant bg-surface-container-low p-gutter-md"
          >
            <div className="grid grid-cols-1 gap-gutter-sm sm:grid-cols-2 lg:grid-cols-4">
              <label className="flex flex-col gap-gutter-xs font-body text-body-sm">
                Jenis referensi
                <select
                  value={referenceType}
                  onChange={(e) => {
                    const next = e.target.value as ReferenceType
                    setReferenceType(next)
                    if (next === 'stock_movement') {
                      setAct('penyesuaian')
                      setRefundMethod('Penyesuaian stok')
                    } else if (act === 'penyesuaian') {
                      setAct('retur')
                    }
                  }}
                  className="input-field min-h-[44px] w-full"
                >
                  <option value="sale">Transaksi penjualan</option>
                  <option value="stock_movement">Mutasi stok</option>
                </select>
              </label>
              <label className="flex flex-col gap-gutter-xs font-body text-body-sm">
                operation_id (idempotency)
                <input
                  value={operationId}
                  onChange={(e) => setOperationId(e.target.value)}
                  className="input-field min-h-[44px] w-full font-mono text-xs"
                  required
                />
              </label>
              <label className="flex flex-col gap-gutter-xs font-body text-body-sm">
                Alasan (wajib)
                <input
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  className="input-field min-h-[44px] w-full"
                  required
                />
              </label>
              <label className="flex flex-col gap-gutter-xs font-body text-body-sm">
                Aktor koreksi
                <select
                  value={act}
                  onChange={(e) => setAct(e.target.value as CorrectionAction)}
                  className="input-field min-h-[44px] w-full"
                  disabled={referenceType === 'stock_movement'}
                >
                  {referenceType === 'sale' ? (
                    <>
                      <option value="batal">Batal transaksi</option>
                      <option value="retur">Retur parsial</option>
                    </>
                  ) : (
                    <option value="penyesuaian">Penyesuaian stok</option>
                  )}
                </select>
              </label>
            </div>

            {referenceType === 'sale' ? (
              <div className="flex flex-col gap-gutter-sm">
                <div className="grid grid-cols-1 gap-gutter-sm sm:grid-cols-3">
                  <label className="flex flex-col gap-gutter-xs font-body text-body-sm">
                    ID transaksi penjualan
                    <input
                      value={saleId}
                      onChange={(e) => setSaleId(e.target.value)}
                      className="input-field min-h-[44px] w-full"
                      required
                    />
                  </label>
                  <label className="flex flex-col gap-gutter-xs font-body text-body-sm">
                    Metode refund
                    <select
                      value={refundMethod}
                      onChange={(e) =>
                        setRefundMethod(
                          e.target.value as 'Tunai' | 'Penyesuaian stok',
                        )
                      }
                      className="input-field min-h-[44px] w-full"
                    >
                      <option value="Tunai">Tunai</option>
                      <option value="Penyesuaian stok">Penyesuaian stok</option>
                    </select>
                  </label>
                  <p className="font-body text-body-sm text-on-surface-variant sm:pt-6">
                    {act === 'batal'
                      ? 'Batal transaksi otomatis memakai seluruh sisa produk transaksi.'
                      : 'Retur parsial: pilih produk dari item transaksi dan batasi qty sesuai sisa.'}
                  </p>
                </div>
                {detailLoading && (
                  <p className="font-body text-body-sm text-on-surface-variant">Memuat item transaksi...</p>
                )}
                {detailError && (
                  <Alert
                    title="Detail transaksi"
                    variant="error"
                    message={detailError}
                    dismissible
                    onDismiss={() => setDetailError(null)}
                  />
                )}
                {saleDetail && String(saleDetail.sale?.status ?? '') === 'batal' && (
                  <Alert
                    title="Transaksi sudah batal"
                    variant="warning"
                    message="Transaksi ini sudah dibatalkan dan tidak dapat dikoreksi lagi."
                  />
                )}
                {act === 'batal' ? (
                  <div className="flex flex-col gap-gutter-sm" data-testid="correction-cancel-summary">
                    {!saleDetail ? (
                      <p className="font-body text-body-sm text-on-surface-variant">
                        {detailLoading
                          ? 'Memuat item transaksi...'
                          : 'Masukkan ID transaksi untuk memuat seluruh item yang akan dibatalkan.'}
                      </p>
                    ) : cancelRemaining.length === 0 ? (
                      <p className="font-body text-body-sm text-on-surface-variant">
                        Semua produk transaksi sudah diretur; tidak ada sisa untuk dibatalkan.
                      </p>
                    ) : (
                      <>
                        <p className="font-body text-body-sm text-on-surface-variant">
                          Seluruh sisa produk berikut akan dibatalkan. Nominal refund dihitung dari harga historis dan divalidasi ulang oleh backend.
                        </p>
                        <div className="overflow-x-auto">
                          <table className="w-full text-body-sm">
                            <thead>
                              <tr className="text-left font-label text-label-md text-on-surface-variant">
                                <th className="py-gutter-xs">Produk</th>
                                <th className="py-gutter-xs">Qty sisa</th>
                                <th className="py-gutter-xs">Refund</th>
                              </tr>
                            </thead>
                            <tbody>
                              {cancelRemaining.map((item) => (
                                <tr key={item.catalog_id} className="border-t border-border-outline-variant">
                                  <td className="py-gutter-sm">{item.name}</td>
                                  <td className="py-gutter-sm tabular-nums">{item.remaining_qty}</td>
                                  <td className="py-gutter-sm tabular-nums">
                                    {formatCurrency(
                                      refundMethod === 'Tunai'
                                        ? item.historical_price * item.remaining_qty
                                        : 0,
                                    )}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                        <p className="font-label text-label-lg text-on-surface" data-testid="correction-cancel-total">
                          Total estimasi refund: <strong>{formatCurrency(cancelEstimatedRefund)}</strong>
                        </p>
                      </>
                    )}
                  </div>
                ) : (
                  <>
                <div className="overflow-x-auto">
                  <table
                    className="w-full min-w-[640px] text-body-sm"
                    data-testid="correction-items-table"
                  >
                    <thead>
                      <tr className="text-left font-label text-label-md text-on-surface-variant">
                        <th className="py-gutter-xs">Produk</th>
                        <th className="py-gutter-xs">Qty</th>
                        <th className="py-gutter-xs">Metode</th>
                        <th className="py-gutter-xs">Nominal (opsional)</th>
                        <th aria-label="Hapus" />
                      </tr>
                    </thead>
                    <tbody>
                      {items.map((row, index) => {
                        const selected = remainingItems.find(
                          (item) => String(item.catalog_id) === row.catalog_id,
                        );
                        return (
                        <tr
                          key={index}
                          className="border-t border-border-outline-variant"
                        >
                          <td className="py-gutter-sm">
                            <select
                              value={row.catalog_id}
                              onChange={(e) =>
                                updateItem(index, {
                                  catalog_id: e.target.value,
                                })
                              }
                              className="input-field min-h-[40px] w-full"
                              aria-label={`Produk item ${index + 1}`}
                              required
                              disabled={!saleDetail || remainingItems.length === 0}
                            >
                              <option value="">
                                {detailLoading ? 'Memuat...' : 'Pilih produk'}
                              </option>
                              {remainingItems.map((item) => (
                                <option
                                  key={item.catalog_id}
                                  value={String(item.catalog_id)}
                                  disabled={item.remaining_qty <= 0}
                                >
                                  {item.name} (sisa {item.remaining_qty})
                                </option>
                              ))}
                            </select>
                            {selected && (
                              <span className="mt-1 block font-body text-body-sm text-on-surface-variant">
                                Sisa: {selected.remaining_qty}
                              </span>
                            )}
                          </td>
                          <td className="py-gutter-sm">
                            <input
                              value={row.qty}
                              onChange={(e) =>
                                updateItem(index, { qty: e.target.value })
                              }
                              className="input-field min-h-[40px] w-full"
                              type="number"
                              min={1}
                              max={selected && selected.remaining_qty > 0 ? selected.remaining_qty : undefined}
                              inputMode="numeric"
                              required
                            />
                          </td>
                          <td className="py-gutter-sm">
                            <select
                              value={row.refund_method}
                              onChange={(e) =>
                                updateItem(index, {
                                  refund_method: e.target.value as
                                    'Tunai' | 'Penyesuaian stok',
                                })
                              }
                              className="input-field min-h-[40px] w-full"
                            >
                              <option value="Tunai">Tunai</option>
                              <option value="Penyesuaian stok">
                                Penyesuaian stok
                              </option>
                            </select>
                          </td>
                          <td className="py-gutter-sm">
                            <input
                              value={row.refund_amount}
                              onChange={(e) =>
                                updateItem(index, {
                                  refund_amount: e.target.value,
                                })
                              }
                              className="input-field min-h-[40px] w-full"
                              type="number"
                              min={0}
                              placeholder="Opsional"
                            />
                          </td>
                          <td className="py-gutter-sm">
                            <Button
                              type="button"
                              variant="ghost"
                              size="sm"
                              disabled={items.length === 1}
                              onClick={() =>
                                setItems((current) =>
                                  current.filter((_, i) => i !== index),
                                )
                              }
                            >
                              Hapus
                            </Button>
                          </td>
                        </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setItems((current) => [...current, newItem()])}
                  disabled={!saleDetail || !remainingItems.some((item) => item.remaining_qty > 0)}
                >
                  Tambah item
                </Button>
                <p className="font-label text-label-lg text-on-surface" data-testid="correction-retur-total">
                  Total estimasi refund: <strong>{formatCurrency(selectedReturRefund)}</strong>
                </p>
                  </>
                )}
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-gutter-sm sm:grid-cols-3">
                <label className="flex flex-col gap-gutter-xs font-body text-body-sm">
                  ID mutasi stok
                  <input
                    value={saleId}
                    onChange={(e) => setSaleId(e.target.value)}
                    className="input-field min-h-[44px] w-full"
                    required
                  />
                </label>
                <label className="flex flex-col gap-gutter-xs font-body text-body-sm">
                  Arah penyesuaian
                  <select
                    value={direction}
                    onChange={(e) =>
                      setDirection(e.target.value as 'masuk' | 'keluar')
                    }
                    className="input-field min-h-[44px] w-full"
                  >
                    <option value="masuk">Masuk</option>
                    <option value="keluar">Keluar</option>
                  </select>
                </label>
                <label className="flex flex-col gap-gutter-xs font-body text-body-sm">
                  Quantity
                  <input
                    value={qtyKembali}
                    onChange={(e) => setQtyKembali(e.target.value)}
                    type="number"
                    min={1}
                    className="input-field min-h-[44px] w-full"
                    required
                  />
                </label>
              </div>
            )}

            <div className="flex flex-wrap gap-gutter-sm">
              <Button
                type="submit"
                variant="primary"
                loading={submitting}
                disabled={submitting}
              >
                Simpan koreksi
              </Button>
              <Button
                type="button"
                variant="outline"
                onClick={() => {
                  setActionError(null)
                  setReason('')
                  setSaleId('')
                  setItems([newItem()])
                  setAct('retur')
                  setOperationId(newOperationId())
                }}
                disabled={submitting}
              >
                Reset
              </Button>
            </div>
          </form>
        </section>

        <section className="flex flex-col gap-gutter-sm">
          <div className="flex flex-col gap-gutter-sm sm:flex-row sm:items-center sm:justify-between">
            <div className="flex flex-col gap-gutter-xs">
              <h2 className="font-title text-title-lg">Riwayat koreksi</h2>
              <p className="font-body text-body-sm text-on-surface-variant">
                Total {total} data · Halaman {currentPage} dari {totalPages} · {pageSize} data per halaman
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-gutter-sm">
              <TextInput
                label="Cari koreksi"
                value={search}
                onChange={(e) => { setSearch(e.target.value); setPage(1) }}
                placeholder="Alasan, aktor, atau ID"
                aria-label="Cari koreksi"
                className="min-w-[16rem]"
              />
              <select
                value={actionFilter}
                onChange={(e) => { setActionFilter(e.target.value); setPage(1) }}
                className="input-field min-h-[44px]"
                aria-label="Filter aksi koreksi"
              >
                <option value="">Semua aksi</option>
                <option value="batal">Batal</option>
                <option value="retur">Retur</option>
                <option value="penyesuaian">Penyesuaian stok</option>
              </select>
              <Button
                variant="outline"
                size="sm"
                onClick={() => void load(page, pageSize, search, actionFilter)}
                disabled={loading}
              >
                Perbarui
              </Button>
            </div>
          </div>
          {corrections.length === 0 ? (
            <EmptyState
              icon="tune"
              title={total === 0 ? 'Belum ada koreksi' : 'Tidak ada koreksi pada halaman ini'}
              description={total === 0 ? 'Koreksi, retur, refund, dan penyesuaian stok akan muncul di sini.' : 'Coba kata kunci lain atau ubah filter aksi.'}
            />
          ) : (
            <div className="overflow-x-auto" data-testid="corrections-table-scroll">
              <table className="w-full min-w-[760px] text-body-sm" data-testid="corrections-table">
                <thead>
                  <tr className="text-left font-label text-label-md text-on-surface-variant">
                    <th className="py-gutter-xs">Waktu</th>
                    <th className="py-gutter-xs">Aksi</th>
                    <th className="py-gutter-xs">Transaksi</th>
                    <th className="py-gutter-xs">Alasan</th>
                    <th className="py-gutter-xs">Refund</th>
                    <th className="py-gutter-xs text-right">Detail</th>
                  </tr>
                </thead>
                <tbody>
                  {corrections.map((row) => (
                    <tr
                      key={row.id}
                      data-correction-id={row.id}
                      className="border-t border-border-outline-variant align-top"
                    >
                      <td className="py-gutter-sm whitespace-nowrap tabular-nums">
                        {formatWib(row.time)}
                      </td>
                      <td className="py-gutter-sm">
                        <StatusBadge
                          variant={
                            row.act_koreksi === 'batal'
                              ? 'error'
                              : row.act_koreksi === 'retur'
                                ? 'warning'
                                : 'neutral'
                          }
                        >
                          {ACTION_LABELS[row.act_koreksi] ?? row.act_koreksi}
                        </StatusBadge>
                      </td>
                      <td className="py-gutter-sm">
                        <span title={row.reference_id}>
                          {row.reference_type === 'sale' ? 'Sale #' : 'Movement #'}{' '}
                          {shortenId(row.reference_id)}
                        </span>
                      </td>
                      <td className="py-gutter-sm">
                        <p
                          className="line-clamp-2"
                          title={row.reason}
                        >
                          {row.reason}
                        </p>
                      </td>
                      <td className="py-gutter-sm">
                        {row.refund_method} · {formatCurrency(row.refund_amount)}
                      </td>
                      <td className="py-gutter-sm text-right">
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          onClick={() => setDetailRow(row)}
                        >
                          Detail
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {detailRow && (
            <Modal
              data-testid="correction-detail-modal"
              isOpen
              onClose={() => setDetailRow(null)}
              title={`Detail koreksi #${detailRow.id}`}
              className="max-w-3xl"
              showCloseButton
            >
              <div className="flex flex-col gap-gutter-md">
                <div className="grid grid-cols-1 gap-gutter-sm sm:grid-cols-2">
                  <div className="rounded-lg border border-border-outline-variant bg-surface-container-low p-gutter-sm">
                    <p className="font-label text-label-md text-on-surface-variant">Aksi</p>
                    <p className="font-body text-body-sm">
                      {ACTION_LABELS[detailRow.act_koreksi] ?? detailRow.act_koreksi}
                    </p>
                  </div>
                  <div className="rounded-lg border border-border-outline-variant bg-surface-container-low p-gutter-sm">
                    <p className="font-label text-label-md text-on-surface-variant">Transaksi</p>
                    <p className="font-body text-body-sm">
                      {detailRow.reference_type === 'sale'
                        ? `Sale #${detailRow.reference_id}`
                        : `Movement #${detailRow.reference_id}`}
                    </p>
                  </div>
                  <div className="rounded-lg border border-border-outline-variant bg-surface-container-low p-gutter-sm">
                    <p className="font-label text-label-md text-on-surface-variant">Waktu (WIB)</p>
                    <p className="font-body text-body-sm">{formatWib(detailRow.time)}</p>
                  </div>
                  <div className="rounded-lg border border-border-outline-variant bg-surface-container-low p-gutter-sm">
                    <p className="font-label text-label-md text-on-surface-variant">Aktor</p>
                    <p className="font-body text-body-sm">{detailRow.actor}</p>
                  </div>
                  <div className="rounded-lg border border-border-outline-variant bg-surface-container-low p-gutter-sm">
                    <p className="font-label text-label-md text-on-surface-variant">Nomor operasi</p>
                    <p className="font-body text-body-sm font-mono text-xs">
                      {detailRow.operation_id ?? '—'}
                    </p>
                  </div>
                  <div className="rounded-lg border border-border-outline-variant bg-surface-container-low p-gutter-sm">
                    <p className="font-label text-label-md text-on-surface-variant">Nomor mutasi</p>
                    <p className="font-body text-body-sm font-mono text-xs">
                      {detailMovementIds.length
                        ? detailMovementIds.map((id) => `#${id}`).join(', ')
                        : '—'}
                    </p>
                  </div>
                  <div className="rounded-lg border border-border-outline-variant bg-surface-container-low p-gutter-sm">
                    <p className="font-label text-label-md text-on-surface-variant">Refund</p>
                    <p className="font-body text-body-sm">
                      {detailRow.refund_method} · {formatCurrency(detailRow.refund_amount)}
                    </p>
                  </div>
                </div>

                <div className="rounded-lg border border-border-outline-variant bg-surface-container-low p-gutter-md">
                  <h3 className="font-title text-title-md">Alasan</h3>
                  <p className="mt-1 whitespace-pre-wrap font-body text-body-sm">
                    {detailRow.reason}
                  </p>
                </div>

                <section className="flex flex-col gap-gutter-sm">
                  <div className="flex items-center justify-between gap-gutter-sm">
                    <h3 className="font-title text-title-md">Item refund</h3>
                    <StatusBadge variant="neutral">
                      {`${detailRefundItems.length} item`}
                    </StatusBadge>
                  </div>
                  {detailRefundItems.length === 0 ? (
                    <p className="font-body text-body-sm text-on-surface-variant">
                      Tidak ada item refund.
                    </p>
                  ) : (
                    <div className="overflow-x-auto">
                      <table className="w-full min-w-[560px] text-body-sm" data-testid="correction-detail-refund">
                        <thead>
                          <tr className="text-left font-label text-label-md text-on-surface-variant">
                            <th className="py-gutter-xs">Produk</th>
                            <th className="py-gutter-xs">Qty</th>
                            <th className="py-gutter-xs">Metode</th>
                            <th className="py-gutter-xs text-right">Nominal</th>
                            <th className="py-gutter-xs">Nomor mutasi</th>
                          </tr>
                        </thead>
                        <tbody>
                          {detailRefundItems.map((item) => (
                            <tr key={item.id} className="border-t border-border-outline-variant">
                              <td className="py-gutter-sm">{itemName(item)}</td>
                              <td className="py-gutter-sm tabular-nums">{item.qty}</td>
                              <td className="py-gutter-sm">{item.refund_method}</td>
                              <td className="py-gutter-sm text-right tabular-nums">
                                {formatCurrency(item.refund_amount)}
                              </td>
                              <td className="py-gutter-sm tabular-nums">
                                {item.stock_movement_id ? `#${item.stock_movement_id}` : '—'}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </section>

                <section className="flex flex-col gap-gutter-sm">
                  <div className="flex items-center justify-between gap-gutter-sm">
                    <h3 className="font-title text-title-md">Penyesuaian stok</h3>
                    <StatusBadge variant="neutral">
                      {`${detailAdjustmentItems.length} item`}
                    </StatusBadge>
                  </div>
                  {detailAdjustmentItems.length === 0 ? (
                    <p className="font-body text-body-sm text-on-surface-variant">
                      Tidak ada penyesuaian stok.
                    </p>
                  ) : (
                    <div className="overflow-x-auto">
                      <table className="w-full min-w-[560px] text-body-sm" data-testid="correction-detail-adjustment">
                        <thead>
                          <tr className="text-left font-label text-label-md text-on-surface-variant">
                            <th className="py-gutter-xs">Produk</th>
                            <th className="py-gutter-xs">Qty</th>
                            <th className="py-gutter-xs">Arah</th>
                            <th className="py-gutter-xs text-right">Nominal</th>
                            <th className="py-gutter-xs">Nomor mutasi</th>
                          </tr>
                        </thead>
                        <tbody>
                          {detailAdjustmentItems.map((item) => (
                            <tr key={item.id} className="border-t border-border-outline-variant">
                              <td className="py-gutter-sm">{itemName(item)}</td>
                              <td className="py-gutter-sm tabular-nums">{item.qty}</td>
                              <td className="py-gutter-sm">{item.direction ?? '—'}</td>
                              <td className="py-gutter-sm text-right tabular-nums">
                                {formatCurrency(item.refund_amount)}
                              </td>
                              <td className="py-gutter-sm tabular-nums">
                                {item.stock_movement_id ? `#${item.stock_movement_id}` : '—'}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </section>

                <p className="font-body text-body-sm text-on-surface-variant">
                  Item refund menunjukkan nominal yang dikembalikan; penyesuaian stok
                  hanya memengaruhi stok dan tidak menambah nominal refund. Nomor
                  mutasi diambil dari stock_movement terkait.
                </p>
              </div>
            </Modal>
          )}
          <div className="flex flex-col gap-gutter-sm sm:flex-row sm:items-center sm:justify-between">
            <p className="font-body text-body-sm text-on-surface-variant">
              Menampilkan {corrections.length} dari {total} koreksi. Halaman {currentPage} dari {totalPages}.
            </p>
            <div className="flex flex-wrap items-center gap-gutter-sm">
              <label className="flex items-center gap-gutter-xs font-body text-body-sm">
                Jumlah per halaman
                <select
                  value={pageSize}
                  onChange={(e) => { setPageSize(Number(e.target.value)); setPage(1) }}
                  className="input-field min-h-[40px] w-auto"
                  aria-label="Jumlah koreksi per halaman"
                >
                  <option value={20}>20</option>
                  <option value={50}>50</option>
                  <option value={100}>100</option>
                </select>
              </label>
              <Button
                variant="outline"
                size="sm"
                onClick={() => setPage(Math.max(1, currentPage - 1))}
                disabled={currentPage === 1 || loading}
              >
                Sebelumnya
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={() => setPage(Math.min(totalPages, currentPage + 1))}
                disabled={currentPage >= totalPages || loading}
              >
                Berikutnya
              </Button>
            </div>
          </div>
          <p className="font-body text-body-sm text-on-surface-variant">
            Retur dan batal merujuk transaksi penjualan asli; penyesuaian
            merujuk mutasi stok. Operasi yang sama dengan operation_id yang sama
            tidak dibuat ulang. Refund tunai tidak melampaui sisa pembayaran;
            retur tidak melampaui produk yang masih terpakai. Produk untracked
            dan shared_pool tidak membuat mutasi stok tanpa keputusan kanonis.
          </p>
        </section>
      </main>
    </div>
  )
}
