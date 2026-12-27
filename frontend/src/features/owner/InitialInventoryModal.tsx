import { useMemo, useState } from 'react'
import { isApiError } from '@/api/client'
import {
  recordInitialInventory,
  type InitialInventoryResponse,
  type InitialInventoryStatus,
} from '@/features/f3/api'
import { Button, Modal } from '@/components/ui'

interface Props {
  initial: InitialInventoryStatus
  onClose: () => void
  onSuccess: (result: InitialInventoryResponse) => void
}

function newOperationId(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }
  const bytes = new Uint8Array(16)
  crypto.getRandomValues(bytes)
  bytes[6] = (bytes[6] & 0x0f) | 0x40
  bytes[8] = (bytes[8] & 0x3f) | 0x80
  const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('')
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`
}

export function InitialInventoryModal({ initial, onClose, onSuccess }: Props) {
  const [operationId] = useState(newOperationId)
  const [quantities, setQuantities] = useState<Record<number, string>>(() =>
    Object.fromEntries(initial.products.map((product) => [product.catalog_id, '0'])),
  )
  const [confirming, setConfirming] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [reason, setReason] = useState('')

  const parsedItems = useMemo(
    () => initial.products.map((product) => {
      const raw = (quantities[product.catalog_id] ?? '').trim()
      const valid = /^\d+$/.test(raw) && Number(raw) <= 1_000_000
      return { product, raw, quantity: valid ? Number(raw) : null }
    }),
    [initial.products, quantities],
  )

  const summary = parsedItems.filter(
    (item): item is typeof item & { quantity: number } => item.quantity !== null,
  )
  const totalQuantity = summary.reduce((sum, item) => sum + item.quantity, 0)

  function validate(): boolean {
    if (initial.products.length === 0) {
      setError('Tidak ada produk Stok Mandiri aktif untuk dicatat.')
      return false
    }
    if (reason.trim().length > 200) {
      setError('Alasan saldo awal maksimal 200 karakter.')
      return false
    }
    for (const item of parsedItems) {
      if (item.raw === '') {
        setError(`Jumlah saldo awal ${item.product.name} wajib diisi.`)
        return false
      }
      if (item.quantity === null) {
        setError(`Jumlah ${item.product.name} harus bilangan bulat 0–1000000.`)
        return false
      }
    }
    setError('')
    return true
  }

  function review(event: React.FormEvent) {
    event.preventDefault()
    if (saving) return
    if (validate()) setConfirming(true)
  }

  async function save() {
    if (saving || !validate()) return
    setSaving(true)
    setError('')
    try {
      const result = await recordInitialInventory({
        operation_id: operationId,
        reason: reason.trim() || 'Saldo awal inventori',
        items: parsedItems.map((item) => ({
          catalog_id: item.product.catalog_id,
          quantity: item.quantity as number,
        })),
      })
      if (!result || result.ok !== true) {
        setError('Saldo awal belum dapat disimpan. Coba kembali.')
        return
      }
      onSuccess(result)
    } catch (cause) {
      const status = isApiError(cause) ? cause.status : 0
      const code = isApiError(cause) ? cause.code : undefined
      if (status === 409 && code === 'ALREADY_RECORDED') {
        setError('Saldo awal sudah dicatat. Muat ulang halaman untuk melihat status terbaru.')
      } else if (status === 409) {
        setError('Saldo awal tidak tersedia karena aktivitas operasional sudah dimulai.')
      } else if (status === 403) {
        setError('Hanya Owner yang dapat mencatat saldo awal.')
      } else if (status === 400) {
        setError('Data saldo awal tidak valid. Periksa produk dan jumlahnya.')
      } else {
        setError('Saldo awal belum dapat disimpan. Periksa koneksi Anda.')
      }
    } finally {
      setSaving(false)
    }
  }

  const cancel = () => {
    if (!saving) onClose()
  }
  const back = () => {
    if (!saving) {
      setConfirming(false)
      setError('')
    }
  }

  return (
    <Modal
      isOpen
      title={confirming ? 'Konfirmasi Saldo Awal' : 'Catat Saldo Awal'}
      onClose={cancel}
      className="max-w-lg"
      data-testid="initial-inventory-modal"
    >
      {confirming ? (
        <div className="flex flex-col gap-gutter-md min-w-0">
          <p className="text-body-md text-on-surface-variant">
            Periksa kembali jumlah stok fisik sebelum disimpan. Setelah dicatat,
            saldo awal tidak dapat diubah melalui fitur ini.
          </p>
          <ul className="flex flex-col gap-gutter-xs rounded-md border border-border-outline-variant p-gutter-md text-body-sm">
            {summary.map((item) => (
              <li key={item.product.catalog_id} className="flex flex-wrap justify-between gap-gutter-sm">
                <span className="min-w-0 break-words">{item.product.name}</span>
                <span className="shrink-0 font-label tabular-nums">
                  {item.quantity} {item.product.unit}
                </span>
              </li>
            ))}
            <li className="mt-gutter-xs flex flex-wrap justify-between gap-gutter-sm border-t border-border-outline-variant pt-gutter-xs font-label">
              <span>Total jumlah</span>
              <span className="tabular-nums" data-testid="initial-total">{totalQuantity}</span>
            </li>
          </ul>
          <p className="break-words text-body-sm text-on-surface-variant">
            Alasan: {reason.trim() || 'Saldo awal inventori'}
          </p>
          {error && <p role="alert" className="text-body-sm text-error">{error}</p>}
          <div className="flex flex-col-reverse gap-gutter-sm sm:flex-row sm:justify-end">
            <Button type="button" variant="outline" onClick={cancel} disabled={saving}>Batal</Button>
            <Button type="button" variant="outline" onClick={back} disabled={saving}>Kembali</Button>
            <Button type="button" loading={saving} onClick={() => void save()}>Simpan Saldo Awal</Button>
          </div>
        </div>
      ) : (
        <form onSubmit={review} className="flex flex-col gap-gutter-md min-w-0">
          <p className="text-body-sm text-on-surface-variant">
            Catat jumlah stok fisik yang sudah tersedia sebelum operasional
            pertama. Saldo awal dicatat satu kali sebagai mutasi stok awal dan
            tidak membuat kiriman atau penjualan.
          </p>
          {initial.products.length === 0 ? (
            <p className="text-body-sm text-error">Tidak ada produk Stok Mandiri aktif untuk dicatat.</p>
          ) : (
            <div className="flex flex-col gap-gutter-sm">
              {initial.products.map((product) => {
                const inputId = `initial-inventory-${product.catalog_id}`
                return (
                  <div key={product.catalog_id} className="flex flex-col gap-gutter-xs">
                    <label htmlFor={inputId} className="font-body text-body-sm">
                      <span className="break-words">{product.name}</span>
                      <span className="text-on-surface-variant"> ({product.unit})</span>
                    </label>
                    <input
                      id={inputId}
                      data-testid={`initial-qty-${product.catalog_id}`}
                      className="input-field min-h-[44px] w-full tabular-nums"
                      type="text"
                      inputMode="numeric"
                      autoComplete="off"
                      value={quantities[product.catalog_id] ?? ''}
                      onChange={(event) => {
                        setQuantities((current) => ({
                          ...current,
                          [product.catalog_id]: event.target.value,
                        }))
                        setError('')
                      }}
                      placeholder="0"
                    />
                  </div>
                )
              })}
              <div className="flex flex-col gap-gutter-xs">
                <label htmlFor="initial-inventory-reason" className="font-body text-body-sm">
                  Alasan (opsional)
                </label>
                <input
                  id="initial-inventory-reason"
                  data-testid="initial-reason"
                  className="input-field min-h-[44px] w-full"
                  type="text"
                  autoComplete="off"
                  maxLength={200}
                  value={reason}
                  onChange={(event) => {
                    setReason(event.target.value)
                    setError('')
                  }}
                  placeholder="Saldo awal inventori"
                />
              </div>
            </div>
          )}
          {error && <p role="alert" className="text-body-sm text-error">{error}</p>}
          <div className="flex flex-col-reverse gap-gutter-sm sm:flex-row sm:justify-end">
            <Button type="button" variant="outline" onClick={cancel} disabled={saving}>Batal</Button>
            <Button type="submit" disabled={saving || initial.products.length === 0}>Simpan Saldo Awal</Button>
          </div>
        </form>
      )}
    </Modal>
  )
}
