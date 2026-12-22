// F-01: daftar & detail riwayat kiriman (KRM) read-only. Owner melihat
// seluruh cabang PLAJU; kasir hanya riwayat shift miliknya (server).
import { useCallback, useEffect, useRef, useState } from 'react'
import { useOutletContext, useSearchParams } from 'react-router-dom'
import {
  listDeliveryHistory,
  getDeliveryDetail,
  type DeliveryHistoryItem,
  type DeliveryHistoryDetail,
} from '@/features/f3/api'
import { Button, Alert, LoadingSkeleton, EmptyState, StatusBadge, Modal } from '@/components/ui'
import { Header } from '@/components/layout/Header'

const LIMIT = 20

function formatWib(value?: string): string {
  if (!value) return '—'
  const date = new Date(value.includes('T') ? value : value.replace(' ', 'T') + 'Z')
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('id-ID', {
    timeZone: 'Asia/Jakarta',
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date)
}

function formatQty(value: number | null | undefined): string {
  return value === null || value === undefined ? '—' : String(value)
}

export function parsePageParam(raw: string | null): number {
  const text = (raw ?? '').trim()
  if (!/^\d+$/.test(text)) return 1
  const parsed = Number(text)
  return Number.isSafeInteger(parsed) && parsed >= 1 ? parsed : 1
}

export function DeliveryHistoryPage() {
  const context = useOutletContext<{ toggleDrawer: () => void }>()
  const toggleDrawer = context?.toggleDrawer ?? (() => {})
  const [searchParams, setSearchParams] = useSearchParams()
  const setSearchParamsRef = useRef(setSearchParams)
  setSearchParamsRef.current = setSearchParams
  const page = parsePageParam(searchParams.get('page'))
  const [items, setItems] = useState<DeliveryHistoryItem[]>([])
  const [total, setTotal] = useState(0)
  const [detail, setDetail] = useState<DeliveryHistoryDetail | null>(null)
  const [detailTarget, setDetailTarget] = useState<DeliveryHistoryItem | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const detailRequest = useRef(0)

  const load = useCallback(async (targetPage: number) => {
    setLoading(true)
    try {
      const res = await listDeliveryHistory(LIMIT, (targetPage - 1) * LIMIT)
      if (!res || res.ok !== true || !Array.isArray(res.items)) throw new Error('Respons riwayat tidak lengkap.')
      const lastPage = Math.max(1, Math.ceil(res.total / LIMIT))
      setTotal(res.total)
      if (targetPage > lastPage) {
        // Data menyusut atau URL meminta halaman di luar jangkauan: arahkan
        // URL ke halaman valid terakhir tanpa menyimpan state offset lokal.
        setLoading(false)
        setSearchParamsRef.current({ page: String(lastPage) }, { replace: true })
        return
      }
      setItems(res.items)
      setError(null)
    } catch {
      setError('Gagal memuat riwayat kiriman.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { void load(page) }, [load, page])

  useEffect(() => {
    const raw = searchParams.get('page')
    if (raw !== String(page)) {
      const next = new URLSearchParams(searchParams)
      next.set('page', String(page))
      setSearchParams(next, { replace: true })
    }
  }, [page, searchParams, setSearchParams])

  const openDetail = async (item: DeliveryHistoryItem) => {
    const requestId = ++detailRequest.current
    setDetailTarget(item)
    setDetail(null)
    setDetailError(null)
    setDetailLoading(true)
    try {
      const res = await getDeliveryDetail(item.shift_id, item.ref)
      if (requestId !== detailRequest.current) return
      if (!res || !Array.isArray(res.items)) throw new Error('Respons detail tidak lengkap.')
      setDetail(res)
    } catch {
      if (requestId !== detailRequest.current) return
      setDetailError('Detail kiriman tidak dapat dimuat. Periksa koneksi lalu coba lagi.')
    } finally {
      if (requestId === detailRequest.current) setDetailLoading(false)
    }
  }

  const closeDetail = () => {
    detailRequest.current += 1
    setDetail(null)
    setDetailTarget(null)
    setDetailError(null)
    setDetailLoading(false)
  }

  const pages = Math.max(1, Math.ceil(total / LIMIT))
  const goToPage = (targetPage: number) => {
    const nextPage = Math.min(Math.max(1, targetPage), pages)
    if (nextPage === page) return
    setSearchParams({ page: String(nextPage) })
  }

  return (
    <div>
      <Header title="Riwayat Kiriman" onMenuToggle={toggleDrawer} />
      <main className="p-gutter-lg flex flex-col gap-gutter-md max-w-6xl">
        {error && <Alert title="Riwayat kiriman" variant="error" message={error} dismissible onDismiss={() => setError(null)} />}

        <section className="flex flex-col gap-gutter-sm">
          <div className="flex flex-wrap items-center gap-gutter-sm">
            <h2 className="font-title text-title-lg">Daftar Kiriman</h2>
            <span className="font-body text-body-sm text-on-surface-variant">{total} kiriman</span>
            <div className="flex gap-gutter-sm ml-auto">
              <Button variant="outline" size="sm" onClick={() => void load(page)} disabled={loading}>Perbarui</Button>
            </div>
          </div>

          {loading ? (
            <LoadingSkeleton rows={6} />
          ) : items.length === 0 ? (
            <EmptyState icon="history" title="Belum ada riwayat kiriman" description="Riwayat penerimaan KRM akan muncul di sini." />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-body-sm">
                <thead>
                  <tr className="text-left font-label text-label-md text-on-surface-variant">
                    <th className="py-gutter-xs">Nomor KRM</th>
                    <th className="py-gutter-xs">Tanggal</th>
                    <th className="py-gutter-xs">Penerima</th>
                    <th className="py-gutter-xs">Item</th>
                    <th className="py-gutter-xs">Total qty</th>
                    <th className="py-gutter-xs">Sumber</th>
                    <th className="py-gutter-xs">Aksi</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((item) => (
                    <tr key={`${item.shift_id}:${item.ref}`} className="border-t border-border-outline-variant">
                      <td className="py-gutter-sm font-medium">{item.ref}</td>
                      <td className="py-gutter-sm tabular-nums">{formatWib(item.received_at)}</td>
                      <td className="py-gutter-sm">{item.receiver}</td>
                      <td className="py-gutter-sm tabular-nums">{item.item_count}</td>
                      <td className="py-gutter-sm tabular-nums">{item.total_quantity}</td>
                      <td className="py-gutter-sm">{item.source ?? '—'}</td>
                      <td className="py-gutter-sm">
                        <Button variant="secondary" size="sm" onClick={() => void openDetail(item)}>Detail</Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <div className="flex items-center gap-gutter-sm">
            <Button variant="outline" size="sm" disabled={page <= 1 || loading} onClick={() => goToPage(page - 1)}>Sebelumnya</Button>
            <span className="font-body text-body-sm">Halaman {page} dari {pages}</span>
            <Button variant="outline" size="sm" disabled={page >= pages || loading} onClick={() => goToPage(page + 1)}>Berikutnya</Button>
          </div>
        </section>
      </main>

      <Modal
        isOpen={detailTarget !== null}
        onClose={closeDetail}
        title="Detail Kiriman"
        showCloseButton
        className="max-w-3xl"
        data-testid="delivery-detail-modal"
      >
        <div className="flex min-w-0 flex-col gap-gutter-md">
          <div className="flex flex-wrap items-center gap-gutter-sm">
            <span className="font-title text-title-md text-on-surface" data-testid="delivery-detail-ref">{detailTarget?.ref}</span>
            {detail && <StatusBadge variant={detail.legacy ? 'warning' : 'success'}>{detail.legacy ? 'Format lama' : 'Multi-item'}</StatusBadge>}
          </div>

          {detailLoading && (
            <div className="flex flex-col gap-gutter-sm">
              <p role="status" className="font-body text-body-sm text-on-surface-variant">Memuat detail kiriman…</p>
              <LoadingSkeleton rows={4} />
            </div>
          )}

          {detailError && (
            <div className="flex flex-col gap-gutter-sm">
              <Alert title="Detail kiriman" variant="error" message={detailError} dismissible onDismiss={() => setDetailError(null)} />
              {detailTarget && (
                <Button variant="outline" size="sm" onClick={() => void openDetail(detailTarget)}>Coba lagi</Button>
              )}
            </div>
          )}

          {detail && !detailLoading && (
            <>
              <div className="grid grid-cols-1 gap-gutter-sm font-body text-body-sm sm:grid-cols-2">
                <span><strong>Shift:</strong> #{detail.header.shift_id}</span>
                <span><strong>Penerima:</strong> {detail.header.receiver}</span>
                <span><strong>Tanggal:</strong> {formatWib(detail.header.received_at)}</span>
                <span><strong>Sumber:</strong> {detail.header.source ?? '—'}</span>
                <span className="break-words sm:col-span-2"><strong>Catatan:</strong> {detail.header.note ?? '—'}</span>
                <span className="break-all sm:col-span-2"><strong>Operasi:</strong> {detail.header.operation_id ?? '—'}</span>
              </div>
              <div className="min-w-0 overflow-x-auto">
                <table className="w-full min-w-[420px] text-body-sm">
                  <thead>
                    <tr className="text-left font-label text-label-md text-on-surface-variant">
                      <th className="py-gutter-xs">Produk</th><th className="py-gutter-xs">Qty</th>
                      <th className="py-gutter-xs">Unit</th><th className="py-gutter-xs">ID pergerakan</th>
                    </tr>
                  </thead>
                  <tbody>
                    {detail.items.map((item, idx) => (
                      <tr key={`${item.catalog_id}-${idx}`} className="border-t border-border-outline-variant">
                        <td className="py-gutter-sm">#{item.catalog_id} — {item.historical_name ?? '—'}</td>
                        <td className="py-gutter-sm tabular-nums">{formatQty(item.quantity)}</td>
                        <td className="py-gutter-sm">{item.unit_snapshot ?? '—'}</td>
                        <td className="py-gutter-sm tabular-nums">{formatQty(item.stock_movement_id)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}

          <div className="flex justify-end">
            <Button variant="secondary" size="sm" onClick={closeDetail}>Tutup</Button>
          </div>
        </div>
      </Modal>
    </div>
  )
}