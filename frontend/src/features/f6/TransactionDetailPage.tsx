import { useCallback, useEffect, useState } from 'react'
import {
  useNavigate,
  useParams,
  useOutletContext,
  useSearchParams,
} from 'react-router-dom'
import {
  getTransactionDetail,
  uploadPhoto,
  type CorrectionDetail,
  type TransactionDetailResponse,
} from '@/api/client'
import {
  Button,
  Alert,
  LoadingSkeleton,
  EmptyState,
  StatusBadge,
} from '@/components/ui'
import { Header } from '@/components/layout/Header'

function formatRupiah(value: number): string {
  return `${value < 0 ? '-' : ''}Rp${Math.abs(value).toLocaleString('id-ID')}`
}

function formatWib(value?: string | null): string {
  if (!value) return '—'
  const date = new Date(
    value.includes('T') ? value : value.replace(' ', 'T') + 'Z',
  )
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

function text(value: unknown): string {
  return value === null || value === undefined ? '—' : String(value)
}

function safeReturnTo(value: string | null): string {
  if (!value) return '/history'
  try {
    const url = new URL(value, window.location.origin)
    if (url.origin !== window.location.origin || url.pathname !== '/history')
      return '/history'
    return `${url.pathname}${url.search}${url.hash}`
  } catch {
    return '/history'
  }
}

export function TransactionDetailPage() {
  const { saleKey } = useParams()
  const context = useOutletContext<{ toggleDrawer: () => void }>()
  const toggleDrawer = context?.toggleDrawer ?? (() => {})
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const returnTo = safeReturnTo(searchParams.get('returnTo'))
  const handleBack = () => navigate(returnTo)
  const [data, setData] = useState<TransactionDetailResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [file, setFile] = useState<File | null>(null)
  const [uploading, setUploading] = useState(false)
  const [uploadMessage, setUploadMessage] = useState<string | null>(null)

  const load = useCallback(async () => {
    if (!saleKey) return
    setLoading(true)
    try {
      const res = await getTransactionDetail(decodeURIComponent(saleKey))
      if (!res || res.ok !== true)
        throw new Error('Respons detail tidak lengkap.')
      setData(res)
      setError(null)
    } catch {
      setError(
        'Gagal memuat detail transaksi. Kasir hanya dapat melihat transaksi yang menjadi kewenangannya.',
      )
    } finally {
      setLoading(false)
    }
  }, [saleKey])

  useEffect(() => {
    void load()
  }, [load])

  const submitUpload = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!file) return
    setUploading(true)
    setUploadMessage(null)
    try {
      const res = await uploadPhoto(decodeURIComponent(saleKey ?? ''), file)
      if (!res) throw new Error('upload gagal')
      setUploadMessage(
        `Bukti tersimpan: ${res.photo_ref} (${res.original_name}).`,
      )
      setFile(null)
      await load()
    } catch {
      setUploadMessage(
        'Upload gagal. Transaksi tidak dicatat ulang; coba file lain.',
      )
    } finally {
      setUploading(false)
    }
  }

  if (loading)
    return (
      <div className="p-gutter-lg">
        <LoadingSkeleton rows={8} />
      </div>
    )

  const sale = data?.sale ?? {}
  const items = data?.items ?? []
  const corrections = data?.corrections ?? []
  const evidence = data?.evidence
  const evidenceRecord = evidence as Record<string, unknown> | null | undefined
  const evidencePhotoRef =
    typeof evidenceRecord?.photo_ref === 'string'
      ? evidenceRecord.photo_ref.trim()
      : ''
  const salePhotoRef =
    typeof sale.qr_photo_ref === 'string' ? sale.qr_photo_ref.trim() : ''
  const storedQrisPhotoRef = evidencePhotoRef || salePhotoRef
  const hasStoredQrisEvidence = Boolean(evidence) || Boolean(salePhotoRef)
  const saleTotal = Number(data?.totals?.gross ?? sale.total ?? 0)
  // Use the actual QRIS nominal from the detail response, not the payment label.
  // Legacy rows without qr_amount fall back to 0 (schema/API contract default),
  // which safely hides the upload card and matches backend validation.
  const rawQrAmount = sale.qr_amount
  const parsedQrAmount =
    typeof rawQrAmount === 'number' ? rawQrAmount : Number(rawQrAmount ?? 0)
  const qrCollected =
    Number.isFinite(parsedQrAmount) && parsedQrAmount > 0 ? parsedQrAmount : 0
  const cashCollected = saleTotal - qrCollected
  const showQrisUpload = qrCollected > 0 && !hasStoredQrisEvidence

  return (
    <div>
      <Header title="Detail Transaksi" onMenuToggle={toggleDrawer} />
      <main className="p-gutter-lg flex flex-col gap-gutter-md max-w-6xl">
        <div className="flex items-center justify-between">
          <Button variant="ghost" size="sm" onClick={handleBack}>
            Kembali
          </Button>
        </div>
        {error && (
          <Alert
            title="Detail transaksi"
            variant="error"
            message={error}
            dismissible
            onDismiss={() => setError(null)}
          />
        )}
        {!data && (
          <EmptyState
            icon="receipt_long"
            title="Transaksi tidak ditemukan"
            description="Periksa link atau kewenangan aksi."
          />
        )}

        {data && (
          <>
            <section className="rounded border border-border-outline-variant bg-surface-low p-gutter-md flex flex-col gap-gutter-sm">
              <div className="flex flex-wrap items-center gap-gutter-sm">
                <h2 className="font-title text-title-lg">
                  #{text(sale.id ?? sale.sale_id ?? sale.sale_key)}
                </h2>
                <StatusBadge
                  variant={sale.status === 'batal' ? 'warning' : 'success'}
                >
                  {text(sale.status)}
                </StatusBadge>
                <span className="font-body text-body-sm">
                  {formatWib(String(sale.created_at ?? sale.created))}
                </span>
                <span className="font-body text-body-sm">
                  {text(sale.seller ?? sale.operator)} •{' '}
                  {text(sale.payment_method)} • tunai{' '}
                  {formatRupiah(cashCollected)} • QRIS{' '}
                  {formatRupiah(qrCollected)}
                </span>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-gutter-sm font-body text-body-sm">
                <div>
                  <span className="text-on-surface-variant">Bruto:</span>{' '}
                  {formatRupiah(Number(data.totals.gross ?? sale.total ?? 0))}
                </div>
                <div>
                  <span className="text-on-surface-variant">Refund:</span>{' '}
                  {formatRupiah(data.totals.refund_total)}
                </div>
                <div>
                  <span className="text-on-surface-variant">Net:</span>{' '}
                  {formatRupiah(data.totals.net)}
                </div>
                <div>
                  <span className="text-on-surface-variant">Koreksi:</span>{' '}
                  {data.totals.correction_count}
                </div>
              </div>
            </section>

            <section className="rounded border border-border-outline-variant p-gutter-md flex flex-col gap-gutter-sm">
              <h2 className="font-title text-title-lg">
                Item &amp; harga historis
              </h2>
              {items.length === 0 ? (
                <EmptyState
                  icon="inventory_2"
                  title="Tidak ada item"
                  description="Transaksi tanpa item."
                />
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-body-sm">
                    <thead>
                      <tr className="text-left font-label text-label-md text-on-surface-variant">
                        <th className="p-gutter-sm text-left">Produk</th>
                        <th className="p-gutter-sm text-right">Qty</th>
                        <th className="p-gutter-sm text-right">Harga</th>
                        <th className="p-gutter-sm text-right">Subtotal</th>
                      </tr>
                    </thead>
                    <tbody>
                      {items.map((item) => (
                        <tr
                          key={`${item.catalog_id}-${item.historical_name}`}
                          className="border-t border-border-outline-variant"
                        >
                          <td className="p-gutter-sm">
                            {item.historical_name}
                          </td>
                          <td className="p-gutter-sm text-right tabular-nums">
                            {item.quantity}
                          </td>
                          <td className="p-gutter-sm text-right tabular-nums">
                            {formatRupiah(item.historical_price)}
                          </td>
                          <td className="p-gutter-sm text-right tabular-nums">
                            {formatRupiah(item.subtotal)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            <section className="rounded border border-border-outline-variant p-gutter-md flex flex-col gap-gutter-sm">
              <h2 className="font-title text-title-lg">
                Koreksi, retur &amp; refund
              </h2>
              {corrections.length === 0 ? (
                <EmptyState
                  icon="tune"
                  title="Tidak ada koreksi"
                  description="Transaksi tidak punya koreksi/refund."
                />
              ) : (
                <ul className="flex flex-col gap-gutter-sm font-body text-body-sm">
                  {corrections.map((correction: CorrectionDetail) => (
                    <li
                      key={correction.correction_id}
                      className="border-t border-border-outline-variant pt-gutter-sm first:border-0 first:pt-0"
                    >
                      <div className="flex flex-wrap gap-gutter-sm">
                        <strong>#{correction.correction_id}</strong> —{' '}
                        {formatWib(correction.time)} • {correction.reason} •{' '}
                        {correction.refund_method} •{' '}
                        {formatRupiah(correction.refund_amount)}
                      </div>
                      <ul className="ml-gutter-sm mt-gutter-xs">
                        {correction.items.map((item) => (
                          <li key={item.item_id}>
                            {item.catalog_name ?? `#${item.catalog_id}`} ×{' '}
                            {item.qty} — {formatRupiah(item.refund_amount)}
                          </li>
                        ))}
                      </ul>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            {hasStoredQrisEvidence && (
              <section
                className="rounded border border-border-outline-variant p-gutter-md flex flex-col gap-gutter-sm"
                data-testid="qris-evidence-card"
              >
                <h2 className="font-title text-title-lg">Bukti QRIS</h2>
                <div className="flex flex-wrap gap-gutter-sm">
                  <StatusBadge variant="success">
                    {text(evidenceRecord?.review_status ?? 'Tersimpan')}
                  </StatusBadge>
                  {storedQrisPhotoRef && (
                    <a
                      href={`/api/photo/${storedQrisPhotoRef}`}
                      target="_blank"
                      rel="noreferrer"
                      className="font-body text-body-sm underline"
                    >
                      Lihat bukti
                    </a>
                  )}
                </div>
                <p className="font-body text-body-sm text-on-surface-variant">
                  Bukti pembayaran sudah diunggah.
                </p>
                <p className="font-body text-body-sm text-on-surface-variant">
                  Bukti memerlukan autentikasi dan kewenangan; tautan hanya
                  valid untuk pengguna yang login.
                </p>
              </section>
            )}

            {showQrisUpload && (
              <section className="rounded border border-border-outline-variant p-gutter-md flex flex-col gap-gutter-sm">
                <h2 className="font-title text-title-lg">Upload bukti QRIS</h2>
                <form
                  onSubmit={submitUpload}
                  className="flex flex-wrap items-end gap-gutter-sm"
                >
                  <label className="flex flex-col gap-gutter-xs font-body text-body-sm">
                    File JPG/PNG/PDF maks 5 MB
                    <input
                      type="file"
                      accept="image/jpeg,image/png,application/pdf"
                      onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                    />
                  </label>
                  <Button
                    type="submit"
                    variant="primary"
                    size="sm"
                    disabled={!file || uploading}
                  >
                    Upload
                  </Button>
                  {uploadMessage && (
                    <span className="font-body text-body-sm">
                      {uploadMessage}
                    </span>
                  )}
                </form>
              </section>
            )}
          </>
        )}
      </main>
    </div>
  )
}
