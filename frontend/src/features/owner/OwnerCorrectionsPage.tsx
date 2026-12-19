// F5-04: owner correction, return/refund, and stock adjustment (list + create).
import { useCallback, useEffect, useState } from 'react'
import { useOutletContext } from 'react-router-dom'
import {
  listCorrections,
  createCorrection,
  type Correction,
  type CorrectionRequest,
} from '@/features/f3/api'
import {
  Button,
  Alert,
  LoadingSkeleton,
  EmptyState,
  StatusBadge,
} from '@/components/ui'
import { Header } from '@/components/layout/Header'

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

type ReferenceType = 'sale' | 'stock_movement'
type CorrectionAction = 'batal' | 'retur' | 'penyesuaian'

export function OwnerCorrectionsPage() {
  const context = useOutletContext<{ toggleDrawer: () => void }>()
  const toggleDrawer = context?.toggleDrawer ?? (() => {})
  const [corrections, setCorrections] = useState<Correction[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [actionError, setActionError] = useState<string | null>(null)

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

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const data = await listCorrections()
      if (!data) throw new Error('Gagal memuat daftar koreksi.')
      setCorrections(data.corrections)
      setError(null)
    } catch {
      setError('Gagal memuat daftar koreksi.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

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
      if (items.length === 0) {
        setActionError('Tambahkan minimal satu item.')
        return
      }
      const catalogIds = items.map((row) => parseCatalogId(row.catalog_id))
      if (catalogIds.some((id) => id === null)) {
        setActionError('ID produk harus bilangan bulat tidak negatif.')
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
      if (
        act === 'batal' &&
        parsed.some((row) => row.refund_method !== refundMethod)
      ) {
        setActionError(
          'Untuk batal, gunakan metode refund yang sama pada semua item.',
        )
        return
      }
      const body: CorrectionRequest = {
        action: 'add',
        operation_id: operationId.trim(),
        reference_type: 'sale',
        reference_id: saleId.trim(),
        reason: reason.trim(),
        act_koreksi: act,
        items: parsed,
      }
      if (act === 'retur') {
        body.refund_method = refundMethod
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
                      ? 'Batal wajib memuat seluruh sisa produk transaksi.'
                      : 'Retur parsial boleh memuat sebagian produk yang belum dikembalikan.'}
                  </p>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-body-sm">
                    <thead>
                      <tr className="text-left font-label text-label-md text-on-surface-variant">
                        <th className="py-gutter-xs">ID produk</th>
                        <th className="py-gutter-xs">Qty</th>
                        <th className="py-gutter-xs">Metode</th>
                        <th className="py-gutter-xs">Nominal (opsional)</th>
                        <th aria-label="Hapus" />
                      </tr>
                    </thead>
                    <tbody>
                      {items.map((row, index) => (
                        <tr
                          key={index}
                          className="border-t border-border-outline-variant"
                        >
                          <td className="py-gutter-sm">
                            <input
                              value={row.catalog_id}
                              onChange={(e) =>
                                updateItem(index, {
                                  catalog_id: e.target.value,
                                })
                              }
                              className="input-field min-h-[40px] w-full"
                              inputMode="numeric"
                              required
                            />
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
                      ))}
                    </tbody>
                  </table>
                </div>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setItems((current) => [...current, newItem()])}
                >
                  Tambah item
                </Button>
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
          <div className="flex items-center gap-gutter-sm">
            <h2 className="font-title text-title-lg">Riwayat koreksi</h2>
            <Button
              variant="outline"
              size="sm"
              onClick={() => void load()}
              disabled={loading}
            >
              Perbarui
            </Button>
          </div>
          {corrections.length === 0 ? (
            <EmptyState
              icon="tune"
              title="Belum ada koreksi"
              description="Koreksi, retur, refund, dan penyesuaian stok akan muncul di sini."
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-body-sm">
                <thead>
                  <tr className="text-left font-label text-label-md text-on-surface-variant">
                    <th className="py-gutter-xs">ID</th>
                    <th className="py-gutter-xs">Referensi</th>
                    <th className="py-gutter-xs">Aksi</th>
                    <th className="py-gutter-xs">Alasan</th>
                    <th className="py-gutter-xs">Aktor</th>
                    <th className="py-gutter-xs">Waktu</th>
                    <th className="py-gutter-xs">Refund</th>
                    <th className="py-gutter-xs">Item</th>
                  </tr>
                </thead>
                <tbody>
                  {corrections.map((row) => (
                    <tr
                      key={row.id}
                      className="border-t border-border-outline-variant align-top"
                    >
                      <td className="py-gutter-sm tabular-nums">{row.id}</td>
                      <td className="py-gutter-sm">
                        {row.reference_type === 'sale'
                          ? `Sale #${row.reference_id}`
                          : `Movement #${row.reference_id}`}
                        <span className="block text-on-surface-variant">
                          {row.operation_id ?? '—'}
                        </span>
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
                          {row.act_koreksi}
                        </StatusBadge>
                      </td>
                      <td className="py-gutter-sm">{row.reason}</td>
                      <td className="py-gutter-sm">{row.actor}</td>
                      <td className="py-gutter-sm tabular-nums">{row.time}</td>
                      <td className="py-gutter-sm">
                        {row.refund_method} · {row.refund_amount}
                      </td>
                      <td className="py-gutter-sm">
                        {row.items.map((item) => (
                          <div key={item.id}>
                            #{item.catalog_id} · {item.qty} ·{' '}
                            {item.refund_method}
                            {item.stock_movement_id
                              ? ` · movement #${item.stock_movement_id}`
                              : ''}
                            {item.direction ? ` · ${item.direction}` : ''}
                          </div>
                        ))}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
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
